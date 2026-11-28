"""Watches `data/inbox/` and `data/rekening/` and imports every file that lands there.

The statements folder (`rekening`) is watched with its subfolders; a file in a
subfolder named like an account is imported into that account.

watchdog reports the file events; one worker thread waits until a file has stopped
growing and then runs the import pipeline. Both threads are daemons and stop within
a few seconds of `stop()`, so the watcher can never keep the process alive.
"""

import logging
import queue
import threading
import time
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.api import BaseObserver

from bububook.ai.base import AIProvider
from bububook.core.settings import Settings
from bububook.services.errors import NotFoundError
from bububook.services.imports import (
    ensure_statements_note,
    import_path,
    in_hidden_folder,
    is_ignored,
    statement_account_id,
    statement_files,
    watched_files,
)

logger = logging.getLogger(__name__)

SETTLE_SECONDS = 0.5
SETTLE_TIMEOUT_SECONDS = 30.0
# A file that is still being written after that goes back to the end of the queue,
# this many times at most (ten minutes of waiting in all with the values here).
MAX_SETTLE_TRIES = 20
STOP_TIMEOUT_SECONDS = 5.0


class _InboxEvents(FileSystemEventHandler):
    def __init__(self, watcher: "InboxWatcher") -> None:
        self._watcher = watcher

    def _offer(self, raw_path: str | bytes) -> None:
        path = Path(raw_path.decode() if isinstance(raw_path, bytes) else raw_path)
        self._watcher.enqueue(path)

    def _offer_folder(self, raw_path: str | bytes) -> None:
        # A folder moved in as a whole is one event on some systems: its files are
        # looked up here. Only folders under the statements folder are walked.
        path = Path(raw_path.decode() if isinstance(raw_path, bytes) else raw_path)
        self._watcher.enqueue_folder(path)

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            self._offer_folder(event.src_path)
        else:
            self._offer(event.src_path)

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._offer(event.src_path)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.dest_path:
            return
        if event.is_directory:
            self._offer_folder(event.dest_path)
        else:
            self._offer(event.dest_path)


class InboxWatcher:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker[Session],
        *,
        ai: AIProvider | None = None,
        settle_seconds: float = SETTLE_SECONDS,
        settle_timeout: float = SETTLE_TIMEOUT_SECONDS,
        max_settle_tries: int = MAX_SETTLE_TRIES,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._ai = ai
        self._settle_seconds = settle_seconds
        self._settle_timeout = settle_timeout
        self._max_settle_tries = max_settle_tries
        # How often each file was put back because it was not ready in time.
        self._tries: dict[Path, int] = {}
        self._queue: queue.Queue[Path | None] = queue.Queue()
        self._waiting: set[Path] = set()
        self._guard = threading.Lock()
        self._stop = threading.Event()
        self._observer: BaseObserver | None = None
        self._worker: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def start(self) -> None:
        """Start watching, and pick up the files that are already in the two folders."""
        if self.running:
            return
        self._settings.ensure_data_dirs()
        self._stop.clear()
        self._worker = threading.Thread(target=self._work, name="bububook-inbox", daemon=True)
        self._worker.start()
        observer = Observer()
        observer.daemon = True
        ensure_statements_note(self._settings)
        events = _InboxEvents(self)
        observer.schedule(events, str(self._settings.inbox_dir), recursive=False)
        observer.schedule(events, str(self._settings.statements_dir), recursive=True)
        observer.start()
        self._observer = observer
        for path in watched_files(self._settings):
            self.enqueue(path)

    def stop(self, timeout: float = STOP_TIMEOUT_SECONDS) -> None:
        self._stop.set()
        self._queue.put(None)
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout)
            self._observer = None
        if self._worker is not None:
            self._worker.join(timeout)
            self._worker = None

    def enqueue(self, path: Path) -> None:
        if self._stop.is_set() or is_ignored(path):
            return
        if in_hidden_folder(self._settings.statements_dir, path):
            return
        with self._guard:
            if path in self._waiting:
                return
            self._waiting.add(path)
        self._queue.put(path)

    def enqueue_folder(self, folder: Path) -> None:
        """Queue the files of a folder that appeared under the statements folder."""
        root = self._settings.statements_dir
        if folder != root and root not in folder.parents:
            return
        for path in statement_files(self._settings, folder):
            self.enqueue(path)

    def _work(self) -> None:
        while not self._stop.is_set():
            path = self._queue.get()
            if path is None:
                break
            again = False
            try:
                if self._wait_until_settled(path):
                    self._tries.pop(path, None)
                    self.process(path)
                else:
                    again = self._may_try_again(path)
            except NotFoundError:
                pass  # the file was taken away between the check and the import
            except Exception as exc:
                # Keep watching whatever happens. Never log the file name or its contents.
                logger.error("inbox: import stopped with %s", type(exc).__name__)
            finally:
                with self._guard:
                    self._waiting.discard(path)
            if again:
                # Behind the files that came in meanwhile, so one slow download never
                # holds the others up for longer than one wait.
                self.enqueue(path)

    def _may_try_again(self, path: Path) -> bool:
        """True when a file that was not ready in time should be waited for once more.

        It used to be dropped from the queue and then sat in the inbox until the app
        was started again. Only a file that is still there is put back, and only a
        bounded number of times: one that never stops growing is given up.
        """
        if self._stop.is_set() or not path.is_file():
            self._tries.pop(path, None)
            return False
        tries = self._tries.get(path, 0) + 1
        if tries >= self._max_settle_tries:
            self._tries.pop(path, None)
            logger.warning("inbox: a file was not ready after %d waits, left in the inbox", tries)
            return False
        self._tries[path] = tries
        return True

    def _wait_until_settled(self, path: Path) -> bool:
        """True once the file has kept its size for a moment and can be opened."""
        deadline = time.monotonic() + self._settle_timeout
        last_size = -1
        while not self._stop.is_set() and time.monotonic() < deadline:
            try:
                size = path.stat().st_size
            except OSError:
                return False  # gone: another event already handled it
            if size == last_size:
                try:
                    with path.open("rb"):
                        return True
                except OSError:
                    pass  # still held by the program that writes it
            last_size = size
            self._stop.wait(self._settle_seconds)
        return False

    def process(self, path: Path) -> None:
        """Import one watched file now. Does nothing when the file is no longer there."""
        if not path.is_file():
            return
        with self._session_factory() as session:
            account_id = statement_account_id(session, self._settings, path)
            import_path(session, self._settings, path, account_id=account_id, ai=self._ai)

"""Command line interface: `bububook start`, `import`, `categorize`, and `doctor`."""

import ipaddress
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from bububook import __version__
from bububook.core.logging import configure_logging
from bububook.core.settings import Settings, get_settings

if TYPE_CHECKING:
    from bububook.ai import AIProvider


def _ai_or_exit(settings: Settings) -> "AIProvider":
    """The configured AI provider. A setting that cannot work ends the command clearly."""
    from bububook.ai import AIConfigError, build_provider

    try:
        return build_provider(settings)
    except AIConfigError as exc:
        typer.echo(f"[!!] Pengaturan AI belum lengkap: {exc.message}")
        raise typer.Exit(code=1) from exc


def _is_loopback(host: str) -> bool:
    """True when only this machine can reach the address."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def _banner_url(host: str, port: int) -> str:
    """The address the server really listens on, as a URL."""
    bare = host.strip("[]")
    return f"http://[{bare}]:{port}" if ":" in bare else f"http://{bare}:{port}"


app = typer.Typer(
    help="BubuBook: catatan keuangan pribadi bersama Bubu.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def start(
    host: Annotated[str | None, typer.Option(help="Alamat host. Bawaan: 127.0.0.1.")] = None,
    port: Annotated[
        int | None,
        typer.Option(min=1, max=65535, help="Port, 1 sampai 65535. Bawaan: BUBU_PORT atau 8787."),
    ] = None,
    reload: Annotated[bool, typer.Option(help="Muat ulang otomatis (pengembangan).")] = False,
) -> None:
    """Jalankan BubuBook di komputer ini."""
    import uvicorn

    settings = get_settings()
    # Checked here too, so a missing model name is one clear line and not a traceback.
    _ai_or_exit(settings)
    settings.ensure_data_dirs()
    configure_logging()
    bind_host = host or settings.host
    bind_port = port or settings.port
    if host:
        # The app is built by uvicorn from the settings; it must learn the address given
        # here, because the Host check serves the address the app listens on.
        os.environ["BUBU_HOST"] = host
    if port:
        # The same for the port: Pengaturan shows the one in use, not the default.
        os.environ["BUBU_PORT"] = str(port)
    if host or port:
        get_settings.cache_clear()
    typer.echo(f"BubuBook berjalan di {_banner_url(bind_host, bind_port)}")
    if not _is_loopback(bind_host):
        typer.echo(
            "[!!] Alamat ini bisa dibuka dari perangkat lain, dan BubuBook tidak punya "
            "login. Pastikan hanya jaringan pribadimu (VPN, firewall, atau reverse proxy) "
            "yang bisa menjangkaunya."
        )
    typer.echo(f"Folder data: {settings.data_dir.resolve()}")
    uvicorn.run(
        "bububook.main:create_app",
        factory=True,
        host=bind_host,
        port=bind_port,
        reload=reload,
    )


@app.command("import")
def import_files(
    path: Annotated[
        Path | None,
        typer.Argument(
            help="Berkas atau folder yang diimpor. Kosong: isi folder inbox dan rekening."
        ),
    ] = None,
    account: Annotated[
        int | None, typer.Option(help="ID akun pemilik transaksi (lihat /api/accounts).")
    ] = None,
) -> None:
    """Impor mutasi dari berkas CSV, XLSX, atau PDF."""
    from bububook.core.db import make_engine, make_session_factory
    from bububook.core.migrations import upgrade_database
    from bububook.models.enums import ImportStatus
    from bububook.services import imports as service
    from bububook.services.errors import DomainError
    from bububook.services.seed import seed_database

    settings = get_settings()
    settings.ensure_data_dirs()
    if path is not None and not path.exists():
        typer.echo(f"Berkas atau folder tidak ditemukan: {path}")
        raise typer.Exit(code=1)
    ai = _ai_or_exit(settings)

    engine = make_engine(settings.database_url)
    failed = 0
    try:
        upgrade_database(engine)
        with make_session_factory(engine)() as session:
            seed_database(session)
            if path is None:
                # Inbox and statements files are moved by the pipeline, like the watcher does.
                sources = [(item, False) for item in service.watched_files(settings)]
            elif path.is_dir():
                sources = [
                    (item, True)
                    for item in sorted(path.iterdir())
                    if item.is_file() and not service.is_ignored(item)
                ]
            else:
                sources = [(path, True)]
            if not sources:
                typer.echo("Tidak ada berkas untuk diimpor.")
            for source, copy_first in sources:
                # A file outside the inbox stays where it is: a copy goes through the pipeline.
                target = service.stage_copy(settings, source) if copy_first else source
                try:
                    outcome = service.import_path(
                        session,
                        settings,
                        target,
                        original_name=source.name,
                        account_id=account
                        if account is not None
                        else service.statement_account_id(session, settings, source),
                        ai=ai,
                    )
                except DomainError as exc:
                    typer.echo(f"[!!] {source.name}: {exc.message}")
                    failed += 1
                    continue
                except OSError as exc:
                    # The running app can take an inbox file first, or hold it open: the
                    # two processes do not share the import lock. One line, no traceback.
                    session.rollback()
                    typer.echo(
                        f"[!!] {source.name}: berkas tidak bisa dibaca saat ini "
                        f"({type(exc).__name__}). Coba lagi sebentar lagi."
                    )
                    failed += 1
                    continue
                finally:
                    if copy_first:
                        target.unlink(missing_ok=True)
                ok = outcome.import_file.status != ImportStatus.FAILED
                failed += not ok
                typer.echo(f"[{'OK' if ok else '!!'}] {service.describe_outcome(outcome)}")
    finally:
        engine.dispose()
    if failed:
        raise typer.Exit(code=1)


@app.command()
def categorize(
    everything: Annotated[
        bool,
        typer.Option(
            "--all", help="Ulangi juga yang sudah dikategorikan aturan atau AI (bukan pilihanmu)."
        ),
    ] = False,
    no_ai: Annotated[
        bool, typer.Option("--no-ai", help="Hanya aturan dan kata kunci; tidak memanggil AI.")
    ] = False,
) -> None:
    """Kategorikan transaksi yang sudah ada (misalnya setelah AI diaktifkan)."""
    from bububook.core.db import make_engine, make_session_factory
    from bububook.core.migrations import upgrade_database
    from bububook.services.categorize import Mode, categorize_transactions
    from bububook.services.seed import seed_database

    settings = get_settings()
    settings.ensure_data_dirs()
    ai = None if no_ai else _ai_or_exit(settings)
    engine = make_engine(settings.database_url)
    try:
        upgrade_database(engine)
        with make_session_factory(engine)() as session:
            seed_database(session)
            summary = categorize_transactions(
                session, ai, mode=Mode.ALL if everything else Mode.PENDING
            )
    finally:
        engine.dispose()
    typer.echo(
        f"[OK] {summary.examined} transaksi diperiksa: {summary.by_rule} lewat aturan, "
        f"{summary.by_keyword} lewat kata kunci, {summary.by_ai} lewat AI, "
        f"{summary.fallback} masuk kategori lain-lain."
    )
    if summary.ai_error:
        typer.echo(f"[!!] AI berhenti di tengah jalan: {summary.ai_error}")
        raise typer.Exit(code=1)


@app.command()
def doctor() -> None:
    """Periksa apakah BubuBook siap dijalankan."""
    settings = get_settings()
    frontend_ok = (settings.frontend_dist / "index.html").is_file()
    python_ok = sys.version_info >= (3, 12)
    from bububook.ai import AIConfigError, build_provider

    try:
        build_provider(settings)
        ai_ok, ai_note = True, ""
    except AIConfigError as exc:
        ai_ok, ai_note = False, f": {exc.message}"
    checks = [
        (python_ok, f"Python {sys.version_info.major}.{sys.version_info.minor} (minimal 3.12)"),
        (True, f"BubuBook versi {__version__}"),
        (True, f"Folder data: {settings.data_dir.resolve()}"),
        (True, f"Basis data: {'sudah ada' if settings.db_path.is_file() else 'dibuat saat mulai'}"),
        # This command cannot see a running app: it names the port a plain
        # `bububook start` would use, and says so.
        (True, f"Port bawaan untuk `bububook start`: {settings.port} (BUBU_PORT atau --port)"),
        (ai_ok, f"Penyedia AI: {settings.ai_provider}{ai_note}"),
        (frontend_ok, "Tampilan sudah dibangun (frontend/dist)"),
    ]
    for ok, label in checks:
        typer.echo(f"[{'OK' if ok else '!!'}] {label}")
    if not frontend_ok:
        typer.echo("Jalankan `npm run build` di folder frontend untuk membangun tampilan.")
    if not python_ok or not ai_ok:
        raise typer.Exit(code=1)

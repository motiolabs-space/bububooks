"""Static checks of the Docker packaging. They need no Docker and no network.

They guard what a build would only show late: a COPY of a path that does not exist,
user data in the build context, a port published to the whole network.
"""

import json
import re
import tomllib
from pathlib import Path

import pytest

import bububook
from bububook.core.hosts import allowed_hosts
from bububook.core.migrations import ALEMBIC_DIR
from bububook.core.settings import REPO_ROOT, Settings

DOCKERFILE = REPO_ROOT / "Dockerfile"
COMPOSE = REPO_ROOT / "docker-compose.yml"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"


def _lines(path: Path) -> list[str]:
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]


def _ignored() -> set[str]:
    return {line for line in _lines(DOCKERIGNORE) if line and not line.startswith("#")}


def test_every_path_copied_from_the_build_context_exists() -> None:
    sources: list[str] = []
    for line in _lines(DOCKERFILE):
        if not line.startswith("COPY ") or "--from=" in line:
            continue
        *paths, _target = line.split()[1:]
        sources.extend(paths)
    assert {"pyproject.toml", "uv.lock", "content", "mascots", "frontend/"} <= set(sources)
    for source in sources:
        assert (REPO_ROOT / source).exists(), source
        # A path that .dockerignore removes would be missing in the build.
        assert source.rstrip("/") + "/" not in _ignored(), source
        assert source not in _ignored(), source


def test_the_image_runs_one_process_as_a_normal_user_with_a_healthcheck() -> None:
    lines = _lines(DOCKERFILE)
    users = [line for line in lines if line.startswith("USER ")]
    assert users and users[-1] not in {"USER root", "USER 0"}
    assert 'CMD ["bububook", "start"]' in lines
    assert any(line.startswith("HEALTHCHECK ") for line in lines)
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert "/api/health" in text
    assert "BUBU_HOST=0.0.0.0" in text
    assert "BUBU_DATA_DIR=/data" in text
    assert "EXPOSE 8787" in lines
    # Python as in the build spec; the lock file decides every dependency.
    assert sum(line.startswith("FROM python:3.12") for line in lines) == 2
    assert "uv sync --locked --no-dev" in text
    assert "LICENSE" not in text


def test_the_console_script_the_image_starts_is_declared() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["scripts"]["bububook"] == "bububook.cli:app"


def test_user_data_and_secrets_stay_out_of_the_build_context() -> None:
    ignored = _ignored()
    for entry in ("data/", "samples/", "logs/", ".venv/", ".git/", ".env", "**/node_modules/"):
        assert entry in ignored, entry
    # docs/ as a whole, which covers docs/design-reference/.
    assert "docs/" in ignored


def test_compose_publishes_only_on_this_machine_and_keeps_data_in_a_volume() -> None:
    text = COMPOSE.read_text(encoding="utf-8")
    ports = re.findall(r'^\s*- "([^"]*:8787)"\s*$', text, flags=re.MULTILINE)
    assert ports == ["127.0.0.1:${BUBU_PORT:-8787}:8787"]
    assert "0.0.0.0" not in text
    assert re.search(r"^\s*- bububook-data:/data\s*$", text, flags=re.MULTILINE)
    assert re.search(r"^volumes:\n  bububook-data:", text, flags=re.MULTILINE)
    # No key and no model name is written into the file.
    assert "ANTHROPIC_API_KEY: ${ANTHROPIC_API_KEY:-}" in text
    assert "BUBU_AI_MODEL: ${BUBU_AI_MODEL:-}" in text


def test_the_vpn_override_publishes_only_on_an_address_the_user_names() -> None:
    """Phase 7 M1: the README's VPN option needs a publish that is not 127.0.0.1."""
    text = (REPO_ROOT / "docker-compose.vpn.yml").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    code = "\n".join(lines)
    ports = re.findall(r'^\s*- "([^"]*:8787)"\s*$', code, flags=re.MULTILINE)
    # No default: compose stops with a message when the address is not set, so the port
    # can never fall back to every interface.
    assert len(ports) == 1
    assert re.fullmatch(r"\$\{BUBU_VPN_ADDR:\?[^}]+\}:\$\{BUBU_PORT:-8787\}:8787", ports[0])
    assert "0.0.0.0" not in code
    # The address is made known to the Host check, next to the names from .env.
    assert "BUBU_ALLOWED_HOSTS: ${BUBU_VPN_ADDR},${BUBU_ALLOWED_HOSTS:-}" in code
    assert allowed_hosts("10.8.0.1,") >= {"10.8.0.1", "127.0.0.1"}
    assert allowed_hosts("10.8.0.1,buku.example.com") >= {"10.8.0.1", "buku.example.com"}
    # The main file passes the setting through.
    assert "BUBU_ALLOWED_HOSTS: ${BUBU_ALLOWED_HOSTS:-}" in COMPOSE.read_text(encoding="utf-8")


def test_the_readme_names_a_working_step_for_every_way_in() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme[readme.index("### Membuka BubuBook dari perangkat lain") :]
    section = section[: section.index("### Menyesuaikan kontainer")]
    assert "ssh -L 8787:127.0.0.1:8787" in section
    assert "docker compose -f docker-compose.yml -f docker-compose.vpn.yml up -d --build" in section
    assert "BUBU_VPN_ADDR=" in section
    assert "BUBU_ALLOWED_HOSTS=" in section
    assert "belum punya login" in section


def _version(text: str) -> tuple[int, int, int]:
    parts = [int(part) for part in text.strip().lstrip("v").split(".")]
    major, minor, patch = [*parts, 0, 0][:3]
    return major, minor, patch


def _node_satisfies(version: tuple[int, int, int], node_range: str) -> bool:
    """A small reader of the npm ranges that the lock file uses: `^`, `>=`, bare, `||`."""
    for branch in node_range.split("||"):
        branch = branch.strip().replace(">= ", ">=")
        if branch.startswith(">="):
            ok = version >= _version(branch[2:])
        elif branch.startswith("^"):
            low = _version(branch[1:])
            ok = version[0] == low[0] and version >= low
        else:
            wanted = [int(part) for part in branch.lstrip("v").split(".")]
            ok = list(version[: len(wanted)]) == wanted
        if ok:
            return True
    return False


def test_the_stated_node_version_fits_every_locked_frontend_package() -> None:
    """Phase 7 M4: the documented minimum was below what the locked packages accept."""
    frontend = REPO_ROOT / "frontend"
    stated = json.loads((frontend / "package.json").read_text(encoding="utf-8"))["engines"]["node"]
    assert stated == "^22.22.2 || ^24.15.0 || >=26.0.0"
    packages = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    assert packages[""]["engines"]["node"] == stated
    ranges = {
        name: package["engines"]["node"]
        for name, package in packages.items()
        # A package for another platform or runtime is not installed where it does not fit.
        if name and "node" in package.get("engines", {}) and not package.get("optional")
    }
    assert len(ranges) > 100
    # The lowest version of every line that is stated, and a later one, fit everything.
    for version in ((22, 22, 2), (22, 30, 0), (24, 15, 0), (24, 99, 0), (26, 0, 0), (27, 1, 0)):
        assert _node_satisfies(version, stated), version
        unfit = [name for name, wanted in ranges.items() if not _node_satisfies(version, wanted)]
        assert unfit == [], (version, unfit)
    # The range is not wider than needed: just below each line something refuses.
    for version in ((22, 22, 1), (23, 9, 0), (24, 14, 9), (25, 9, 0), (20, 19, 0)):
        assert not _node_satisfies(version, stated), version
        assert any(not _node_satisfies(version, wanted) for wanted in ranges.values()), version


def test_docs_ci_and_image_agree_on_the_node_version() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    contributing = (REPO_ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "Node.js 22.22.2 atau lebih baru di seri 22, 24.15 atau lebih baru" in readme
    assert "Node.js 22.22.2+ (22 line), 24.15+ (24 line), or 26+" in contributing
    assert "22.13" not in readme and "22.13" not in contributing
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.findall(r'node-version: "(\d+)"', workflow) == ["24"]
    assert re.findall(
        r"^FROM node:(\S+) AS frontend$", DOCKERFILE.read_text(encoding="utf-8"), flags=re.MULTILINE
    ) == ["24-slim"]


def _requirements(entries: list[str]) -> set[tuple[str, str]]:
    found = set()
    for entry in entries:
        match = re.fullmatch(r"([A-Za-z0-9._-]+)\s*(.*)", entry.strip())
        assert match, entry
        found.add((match.group(1).lower().replace("_", "-"), match.group(2).replace(" ", "")))
    return found


def test_the_lock_file_matches_pyproject() -> None:
    """`uv sync --locked` (CI and the Docker build) refuses a lock file that is behind."""
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    (locked,) = [package for package in lock["package"] if package["name"] == "bububook"]
    metadata = locked["metadata"]

    def pairs(items: list[dict[str, str]]) -> set[tuple[str, str]]:
        return {(item["name"], item.get("specifier", "")) for item in items}

    assert pairs(metadata["requires-dist"]) == _requirements(project["project"]["dependencies"])
    assert pairs(metadata["requires-dev"]["dev"]) == _requirements(
        project["dependency-groups"]["dev"]
    )


# --- review fixes (Phase 7 M5) ----------------------------------------------------------------


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    """A .dockerignore pattern as a regular expression over a path from the context root.

    Docker's rules: `*` and `?` stay inside one path segment, `**` crosses segments, and
    a pattern has no leading or trailing slash. A pattern that matches a folder also
    covers everything in it.
    """
    parts: list[str] = []
    index = 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            parts.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            parts.append(".*")
            index += 2
        elif pattern[index] == "*":
            parts.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            parts.append("[^/]")
            index += 1
        elif pattern[index] == "[":
            end = pattern.index("]", index)
            parts.append(pattern[index : end + 1])
            index = end + 1
        else:
            parts.append(re.escape(pattern[index]))
            index += 1
    return re.compile("".join(parts) + "(?:/.*)?")


def _is_ignored(path: str, patterns: list[str] | None = None) -> bool:
    """Whether the build context leaves `path` out. The last matching line decides."""
    lines = patterns if patterns is not None else _lines(DOCKERIGNORE)
    ignored = False
    for line in lines:
        if not line or line.startswith("#"):
            continue
        keep = line.startswith("!")
        pattern = line.lstrip("!").strip("/")
        if _pattern_regex(pattern).fullmatch(path.strip("/")):
            ignored = not keep
    return ignored


def test_the_ignore_matcher_reads_patterns_the_way_docker_does() -> None:
    rules = ["*.md", "!README.md", "front*/", "**/*.pyc", "docs/", ".env.*", "!.env.example"]
    assert _is_ignored("CLAUDE.md", rules)
    assert not _is_ignored("README.md", rules)
    assert not _is_ignored("content/README.md", rules)  # `*` stays in one segment
    assert _is_ignored("frontend/src/main.tsx", rules)  # a folder takes its files along
    assert _is_ignored("backend/bububook/__pycache__/x.pyc", rules)
    assert _is_ignored("x.pyc", rules)
    assert _is_ignored("docs/reviews/phase-7.md", rules)
    assert _is_ignored(".env.local", rules) and not _is_ignored(".env.example", rules)
    assert not _is_ignored("backend/.env.local", rules)  # no `**/`: the root only


def _copied_from_the_context() -> list[str]:
    sources: list[str] = []
    for line in _lines(DOCKERFILE):
        if line.startswith("COPY ") and "--from=" not in line:
            sources.extend(line.split()[1:-1])
    return sources


def test_no_ignore_pattern_removes_something_the_build_copies() -> None:
    """A glob such as `front*/` or `*.md` would pass a literal comparison and break the build."""
    for source in _copied_from_the_context():
        assert not _is_ignored(source), source
    needed = [
        "frontend/index.html",
        "frontend/vite.config.ts",
        "frontend/tsconfig.json",
        "content/links.json",
        "mascots/bubu/manifest.json",
        "backend/alembic/env.py",
        "backend/alembic/script.py.mako",
    ]
    for folder, pattern in (
        ("backend/bububook", "*.py"),
        ("backend/bububook", "py.typed"),
        ("backend/alembic/versions", "*.py"),
        ("frontend/src", "*"),
        ("mascots", "*"),
        ("content", "*"),
    ):
        needed.extend(
            path.relative_to(REPO_ROOT).as_posix()
            for path in (REPO_ROOT / folder).rglob(pattern)
            if path.is_file() and "__pycache__" not in path.parts
        )
    assert len(needed) > 150
    for path in needed:
        assert (REPO_ROOT / path).is_file(), path
        assert not _is_ignored(path), path


@pytest.mark.parametrize(
    "path",
    [
        "data/bububook.db",
        "data/inbox/mutasi.csv",
        "data/pending/_staging_ab12.db",
        "data/processed/2026/11/laporan.pdf",
        "samples/bank/contoh.pdf",
        "samples/a/b/c/contoh.xlsx",
        "logs/app.log",
        "bububook.db",
        "backend/bububook.db",
        "frontend/public/cadangan.db",
        "backend/uvicorn.log",
        ".env",
        ".env.local",
        ".env.production",
        "backend/.env",
        "frontend/.env",
        "frontend/.env.local",
        "backend/bububook/core/.env.production",
        "mascots/bubu/.env",
        ".git/config",
        ".venv/pyvenv.cfg",
        "frontend/node_modules/react/index.js",
        "docs/design-reference/index.html",
        "backend/tests/test_backup.py",
    ],
)
def test_user_data_and_secrets_are_ignored_at_any_depth(path: str) -> None:
    assert _is_ignored(path), path


def test_the_example_env_file_is_the_only_env_file_that_may_be_sent() -> None:
    assert not _is_ignored(".env.example")
    assert not _is_ignored("frontend/.env.example")
    # It holds no secret: every key in it is empty or a default.
    example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^ANTHROPIC_API_KEY=$", example, flags=re.MULTILINE)


def test_every_folder_the_app_reads_at_runtime_is_in_the_image() -> None:
    """The app finds these relative to the repo root, so each needs its place under /app."""
    defaults = Settings(_env_file=None)
    read_at_runtime = {
        ALEMBIC_DIR,
        defaults.frontend_dist,
        defaults.content_dir,
        defaults.mascots_dir,
        Path(bububook.__file__).parent,
    }
    wanted = {path.relative_to(REPO_ROOT).as_posix() for path in read_at_runtime}
    assert wanted == {
        "backend/alembic",
        "frontend/dist",
        "content",
        "mascots",
        "backend/bububook",
    }
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(r"^WORKDIR /app$", text, flags=re.MULTILINE)
    copied_to = {
        line.split()[-1].rstrip("/")
        for line in _lines(DOCKERFILE)
        if line.startswith("COPY ") and not line.split()[-1].startswith(("/", "."))
    }
    assert wanted <= copied_to, wanted - copied_to
    # The package and the migrations reach the last stage through the backend stage.
    assert "COPY --from=backend /app /app" in text
    assert "COPY --from=frontend /build/frontend/dist frontend/dist" in text
    # The data folder is the volume, never a folder of the image.
    assert defaults.data_dir.relative_to(REPO_ROOT).as_posix() == "data"
    assert "COPY data" not in text and 'VOLUME ["/data"]' in text
    # The data folder inside the container is writable for the user the app runs as.
    assert "chown bubu:bubu /data" in text


# --- The release package for people who install without Git and Node.js ---------------

RELEASE_SCRIPT = REPO_ROOT / "scripts" / "make-release.sh"
INSTALLERS = (REPO_ROOT / "Pasang BubuBook.bat", REPO_ROOT / "pasang.sh")
NEVER_RELEASED = {"data", "samples", "docs", "tests", "logs", ".git", ".venv", "node_modules"}


def _release_paths() -> list[str]:
    text = RELEASE_SCRIPT.read_text(encoding="utf-8")
    block = re.search(r"RELEASE_PATHS=\((.*?)\n\)", text, re.DOTALL)
    assert block is not None, "make-release.sh has no RELEASE_PATHS list"
    return re.findall(r'"([^"]+)"', block.group(1))


def test_release_list_names_real_paths_and_no_user_data() -> None:
    paths = _release_paths()
    assert paths
    for entry in paths:
        assert (REPO_ROOT / entry).exists(), entry
        assert not NEVER_RELEASED & set(Path(entry).parts), entry


def test_release_holds_what_the_app_reads_at_runtime() -> None:
    paths = set(_release_paths())
    # The folders the app finds relative to the repo root, the lock file the
    # installer syncs from, and the three things a user double-clicks.
    for needed in (
        "backend/bububook",
        "backend/alembic",
        "content",
        "mascots",
        "pyproject.toml",
        "uv.lock",
        "Pasang BubuBook.bat",
        "Jalankan BubuBook.bat",
        "Hentikan BubuBook.bat",
        "README.txt",
    ):
        assert needed in paths, needed


def test_installers_pin_the_same_uv_as_the_image() -> None:
    wanted = re.search(r"ARG UV_VERSION=(\S+)", DOCKERFILE.read_text(encoding="utf-8"))
    assert wanted is not None
    for installer in INSTALLERS:
        found = re.search(r'UV_VERSION="?=?"?([0-9][0-9.]*)', installer.read_text(encoding="utf-8"))
        assert found is not None, installer.name
        assert found.group(1) == wanted.group(1), installer.name


def test_windows_installer_checks_the_uv_it_downloads() -> None:
    # With no Python on the computer the installer downloads uv itself: the download is
    # the pinned version, and its SHA-256 is compared before anything is unpacked.
    text = (REPO_ROOT / "Pasang BubuBook.bat").read_text(encoding="ascii")
    assert re.search(r'set "UV_SHA256=[0-9A-F]{64}"', text)
    assert "releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip" in text
    assert "Get-FileHash -Algorithm SHA256" in text and "$env:UV_SHA256" in text


def test_windows_scripts_are_ascii() -> None:
    # cmd.exe reads batch files in the console code page: one non-ASCII letter in a
    # message turns into noise on the user's screen.
    for script in REPO_ROOT.glob("*.bat"):
        script.read_bytes().decode("ascii")

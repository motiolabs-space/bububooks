"""Static checks of the Docker packaging. They need no Docker and no network.

They guard what a build would only show late: a COPY of a path that does not exist,
user data in the build context, a port published to the whole network.
"""

import re
import tomllib
from pathlib import Path

from bububook.core.hosts import allowed_hosts
from bububook.core.settings import REPO_ROOT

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

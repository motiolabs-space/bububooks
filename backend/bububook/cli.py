"""Command line interface: `bububook start`, `bububook doctor`.

`bububook import` arrives with the import pipeline (Phase 2).
"""

import sys
from typing import Annotated

import typer

from bububook import __version__
from bububook.core.logging import configure_logging
from bububook.core.settings import get_settings

app = typer.Typer(
    help="BubuBook: catatan keuangan pribadi bersama Bubu.",
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def start(
    host: Annotated[str | None, typer.Option(help="Alamat host. Bawaan: 127.0.0.1.")] = None,
    port: Annotated[int | None, typer.Option(help="Port. Bawaan: BUBU_PORT atau 8787.")] = None,
    reload: Annotated[bool, typer.Option(help="Muat ulang otomatis (pengembangan).")] = False,
) -> None:
    """Jalankan BubuBook di komputer ini."""
    import uvicorn

    settings = get_settings()
    settings.ensure_data_dirs()
    configure_logging()
    bind_host = host or settings.host
    bind_port = port or settings.port
    typer.echo(f"BubuBook berjalan di http://localhost:{bind_port}")
    typer.echo(f"Folder data: {settings.data_dir.resolve()}")
    uvicorn.run(
        "bububook.main:create_app",
        factory=True,
        host=bind_host,
        port=bind_port,
        reload=reload,
    )


@app.command()
def doctor() -> None:
    """Periksa apakah BubuBook siap dijalankan."""
    settings = get_settings()
    frontend_ok = (settings.frontend_dist / "index.html").is_file()
    python_ok = sys.version_info >= (3, 12)
    checks = [
        (python_ok, f"Python {sys.version_info.major}.{sys.version_info.minor} (minimal 3.12)"),
        (True, f"BubuBook versi {__version__}"),
        (True, f"Folder data: {settings.data_dir.resolve()}"),
        (True, f"Basis data: {'sudah ada' if settings.db_path.is_file() else 'dibuat saat mulai'}"),
        (True, f"Port: {settings.port}"),
        (True, f"Penyedia AI: {settings.ai_provider}"),
        (frontend_ok, "Tampilan sudah dibangun (frontend/dist)"),
    ]
    for ok, label in checks:
        typer.echo(f"[{'OK' if ok else '!!'}] {label}")
    if not frontend_ok:
        typer.echo("Jalankan `npm run build` di folder frontend untuk membangun tampilan.")
    if not python_ok:
        raise typer.Exit(code=1)

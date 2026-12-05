"""One canonical file inventory for build signing and runtime verification."""
from __future__ import annotations

from pathlib import Path


def collect_build_files(root: Path) -> list[Path]:
    core = root / "services/core"
    package = core / "src/superwiki_core"
    web = root / "apps/web/dist"
    candidates = {web / "index.html", core / "alembic.ini", *package.rglob("*.py")}
    for directory in (web / "assets", package / "seed", core / "seed", core / "migrations"):
        candidates.update(directory.rglob("*"))
    return sorted(
        file for file in candidates
        if file.is_file() and "__pycache__" not in file.relative_to(root).parts
        and file.suffix not in {".pyc", ".pyo"}
    )

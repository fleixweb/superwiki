from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from superwiki_core.config import Settings


@pytest.mark.parametrize("location", ["shallow", "temporary_app", "site_packages"])
def test_default_storage_root_falls_back_outside_source_checkout(
    tmp_path: Path, location: str
) -> None:
    from superwiki_core.config import _default_storage_root

    paths = {
        "shallow": Path(tmp_path.anchor) / "app" / "superwiki_core" / "config.py",
        "temporary_app": tmp_path / "app" / "config.py",
        "site_packages": (
            tmp_path
            / "venv"
            / "lib"
            / "python3.12"
            / "site-packages"
            / "superwiki_core"
            / "config.py"
        ),
    }

    assert _default_storage_root(paths[location]) == Path.home() / ".superwiki" / "storage"


def test_default_storage_root_is_absolute_and_independent_of_startup_cwd(tmp_path: Path) -> None:
    core_src = Path(__file__).resolve().parents[1] / "src"
    env = {
        key: value for key, value in os.environ.items() if key.upper() != "SUPERWIKI_STORAGE_ROOT"
    }
    env["PYTHONPATH"] = str(core_src)
    roots = []
    for directory in (tmp_path / "desktop", tmp_path / "mcp"):
        directory.mkdir()
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "from superwiki_core.config import Settings; "
                    "print(Settings(_env_file=None).storage_root)"
                ),
            ],
            cwd=directory,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        roots.append(Path(result.stdout.strip()))

    assert all(root.is_absolute() for root in roots)
    assert roots[0] == roots[1]
    assert roots[0] == Path(__file__).resolve().parents[3] / "storage"


def test_explicit_storage_environment_overrides_default(monkeypatch, tmp_path: Path) -> None:
    expected = tmp_path / "configured-storage"
    monkeypatch.setenv("SUPERWIKI_STORAGE_ROOT", str(expected))

    assert Settings(_env_file=None).storage_root == str(expected)


@pytest.mark.parametrize("environment_set", [False, True])
def test_explicit_storage_argument_has_priority(
    monkeypatch, tmp_path: Path, environment_set
) -> None:
    if environment_set:
        monkeypatch.setenv("SUPERWIKI_STORAGE_ROOT", str(tmp_path / "environment"))
    else:
        monkeypatch.delenv("SUPERWIKI_STORAGE_ROOT", raising=False)
    expected = tmp_path / "desktop-managed-storage"

    assert Settings(storage_root=str(expected), _env_file=None).storage_root == str(expected)

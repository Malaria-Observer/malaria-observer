"""Checks on the shell scripts in scripts/: each can be run directly."""

import os
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
SHELL_SCRIPTS = sorted(SCRIPTS.glob("*.sh"))


def test_shell_scripts_found() -> None:
    assert SHELL_SCRIPTS


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_shell_script_has_shebang(script: Path) -> None:
    assert script.read_bytes().startswith(b"#!")


@pytest.mark.parametrize("script", SHELL_SCRIPTS, ids=lambda path: path.name)
def test_shell_script_is_executable(script: Path) -> None:
    assert os.access(script, os.X_OK)

"""Source and test files must never be hidden by .gitignore (a bare `build/` once hid src/lolhelper/build)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("git") is None or not (ROOT / ".git").exists(), reason="not a git checkout")
def test_no_source_file_is_gitignored():
    out = subprocess.run(
        ["git", "ls-files", "--others", "--ignored", "--exclude-standard", "src", "tests"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()
    build_meta = ("__pycache__", ".egg-info/")
    hidden = [p for p in out if not any(m in p for m in build_meta) and not p.endswith(".pyc")]
    assert hidden == []

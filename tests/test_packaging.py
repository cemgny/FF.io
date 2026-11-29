"""Every bundled asset must be listed in package-data, or a built exe/wheel ships without it."""

import fnmatch
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "lolhelper"


def test_every_asset_is_in_package_data():
    patterns = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"][
        "package-data"]["lolhelper"]
    assets = [p.relative_to(PKG).as_posix() for p in (PKG / "assets").rglob("*") if p.is_file()]
    missing = [a for a in assets if not any(fnmatch.fnmatch(a, pat) for pat in patterns)]
    assert assets and missing == []

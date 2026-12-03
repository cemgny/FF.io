import hashlib
import tomllib
import zipfile
from pathlib import Path

from lolhelper import VERSION, installer
from lolhelper.config import Settings
from lolhelper.update import Release, Updater, fetch_setup, is_newer, latest_release, parse_release

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/someone/overlay/releases/download/v0.4.0/Feeder.io-0.4.0-Setup.exe"


def release_json(tag="v0.4.0", digest="sha256:" + "ab" * 32, **kw):
    return {"tag_name": tag, "assets": [{"name": "notes.txt", "browser_download_url": URL},
                                        {"name": "Feeder.io-0.4.0-Setup.exe", "browser_download_url": URL,
                                         "digest": digest, "size": 5}], **kw}


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert VERSION == project


def test_versions_compare_by_number():
    assert is_newer("0.10.0", "0.9.5") and is_newer("v1.0", "0.9.9") and not is_newer("0.3.0", "0.3.0")
    assert not is_newer("0.2.9", "0.3.0") and not is_newer("garbage", "0.3.0")


def test_a_release_is_its_setup_file_with_the_published_checksum():
    r = parse_release(release_json())
    assert r == Release("0.4.0", URL, "ab" * 32, 5)
    assert parse_release(release_json(digest="")).sha256 is None
    assert parse_release(release_json(draft=True)) is None and parse_release(release_json(prerelease=True)) is None
    assert parse_release({"tag_name": "v1", "assets": []}) is None and parse_release(None) is None
    elsewhere = release_json()
    elsewhere["assets"][1]["browser_download_url"] = "https://example.com/Feeder.io-0.4.0-Setup.exe"
    assert parse_release(elsewhere) is None                    # only files hosted by GitHub


def test_nothing_is_asked_without_a_repository():
    asked = []
    assert latest_release("", asked.append) is None and latest_release("not a repo", asked.append) is None
    assert asked == []
    assert latest_release("someone/overlay", lambda url: asked.append(url) or release_json()).version == "0.4.0"
    assert asked == ["https://api.github.com/repos/someone/overlay/releases/latest"]


def test_the_setup_is_kept_only_when_its_checksum_matches(tmp_path):
    data = b"setup"
    good = Release("0.4.0", URL, hashlib.sha256(data).hexdigest(), 5)
    write = lambda url, dest: dest.write_bytes(data) > 0       # noqa: E731
    path = fetch_setup(good, tmp_path, write)
    assert path is not None and path.read_bytes() == data
    bad = Release("0.4.0", URL, "00" * 32, 5)
    assert fetch_setup(bad, tmp_path / "b", write) is None and not list((tmp_path / "b").glob("*"))
    assert fetch_setup(Release("0.4.0", URL, None, 5), tmp_path / "c", write) is None       # no checksum: no install
    assert fetch_setup(good, tmp_path / "d", lambda url, dest: False) is None


def test_the_updater_reports_only_newer_versions(tmp_path):
    s = Settings(update_repo="someone/overlay")
    seen = []
    u = Updater(s, "0.3.0", tmp_path, run_async=lambda fn: fn(), get=lambda url: release_json())
    u.checked.connect(lambda release, asked: seen.append((release.version if release else None, asked)))
    u.check(asked=True)
    assert seen == [("0.4.0", True)] and u.release.version == "0.4.0" and u.configured
    old = Updater(s, "0.4.0", tmp_path, run_async=lambda fn: fn(), get=lambda url: release_json())
    old.check()
    assert old.release is None and not Updater(Settings(update_repo=""), "0.3.0", tmp_path).configured


def package(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_install_unpacks_the_app_and_an_update_keeps_what_the_user_made(tmp_path):
    target = tmp_path / "app"
    v1 = package(tmp_path / "v1.zip", {"Feeder.io/Feeder.io.exe": "one", "Feeder.io/_internal/old.dll": "x",
                                       "Feeder.io/OKU_BENI.txt": "read"})
    installer.install(v1, target)
    assert (target / "Feeder.io.exe").read_text() == "one" and (target / "_internal" / "old.dll").exists()
    (target / "settings.json").write_text("{\"mine\": 1}")
    (target / "history").mkdir()
    (target / "history" / "1.json").write_text("{}")
    v2 = package(tmp_path / "v2.zip", {"Feeder.io/Feeder.io.exe": "two", "Feeder.io/_internal/new.dll": "y",
                                       "Feeder.io/settings.json": "{}"})
    installer.install(v2, target)
    assert (target / "Feeder.io.exe").read_text() == "two"
    assert (target / "_internal" / "new.dll").exists() and not (target / "_internal" / "old.dll").exists()
    assert (target / "settings.json").read_text() == "{\"mine\": 1}" and (target / "history" / "1.json").exists()


def test_a_package_cannot_write_outside_the_install_folder(tmp_path):
    evil = package(tmp_path / "evil.zip", {"../outside.txt": "x", "ok.txt": "y"})
    try:
        installer.install(evil, tmp_path / "app")
    except ValueError:
        pass
    assert not (tmp_path / "outside.txt").exists()


def test_waiting_for_a_process_that_is_gone_returns_at_once():
    assert installer.wait_for_exit(0) and installer.default_dir().name == "Feeder.io"


def test_the_setup_module_needs_only_the_standard_library():
    source = (ROOT / "src" / "lolhelper" / "installer.py").read_text(encoding="utf-8")
    assert "PySide6" not in source and "requests" not in source and "from ." not in source

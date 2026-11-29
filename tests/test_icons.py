import cv2
import numpy as np

from lolhelper.minimap.icons import CDN, IconStore


def _png(color=(10, 20, 30)) -> bytes:
    img = np.zeros((8, 8, 4), np.uint8)
    img[:, :, :3] = color
    img[:, :, 3] = 255
    return cv2.imencode(".png", img)[1].tobytes()


class FakeFetch:
    """Serves a dict of file name -> bytes; unknown names are 404 (b''); value None = network error."""

    def __init__(self, files):
        self.files, self.calls = dict(files), []

    def __call__(self, url):
        self.calls.append(url)
        key, name = url.split("/characters/")[1].split("/hud/")
        return self.files.get(name, b"")


def test_skin_icon_preferred(tmp_path):
    f = FakeFetch({"ahri_circle_7.png": _png((1, 2, 3)), "ahri_circle_0.png": _png()})
    img = IconStore(tmp_path, fetch=f).icon("Ahri", 7)
    assert img.shape == (8, 8, 3) and tuple(img[0, 0]) == (1, 2, 3)
    assert f.calls == [CDN.format(key="ahri", name="ahri_circle_7.png")]


def test_falls_back_to_base_circle_when_skin_missing(tmp_path):
    f = FakeFetch({"briar_circle_0.png": _png((4, 5, 6))})
    img = IconStore(tmp_path, fetch=f).icon("Briar", 13)
    assert tuple(img[0, 0]) == (4, 5, 6)


def test_falls_back_to_plain_circle(tmp_path):
    f = FakeFetch({"sion_circle.png": _png((7, 8, 9))})
    assert tuple(IconStore(tmp_path, fetch=f).icon("Sion", 0)[0, 0]) == (7, 8, 9)


def test_cached_on_disk_second_call_no_fetch(tmp_path):
    f = FakeFetch({"briar_circle_0.png": _png()})
    IconStore(tmp_path, fetch=f).icon("Briar", 13)
    n = len(f.calls)
    assert IconStore(tmp_path, fetch=f).icon("Briar", 13) is not None
    assert len(f.calls) == n


def test_network_error_returns_none_and_is_retried_later(tmp_path):
    f = FakeFetch({"ahri_circle_7.png": None})
    store = IconStore(tmp_path, fetch=f)
    assert store.icon("Ahri", 7) is None
    f.files["ahri_circle_7.png"] = _png((1, 1, 1))
    assert tuple(store.icon("Ahri", 7)[0, 0]) == (1, 1, 1)


def test_all_missing_returns_none(tmp_path):
    assert IconStore(tmp_path, fetch=FakeFetch({})).icon("Nobody", 3) is None


def test_garbage_bytes_are_not_an_icon(tmp_path):
    f = FakeFetch({"ahri_circle_7.png": b"<html>oops</html>", "ahri_circle_0.png": _png((2, 2, 2))})
    assert tuple(IconStore(tmp_path, fetch=f).icon("Ahri", 7)[0, 0]) == (2, 2, 2)

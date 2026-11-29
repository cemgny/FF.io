import cv2
import numpy as np

from lolhelper.champselect.images import ImageStore


def _png():
    return cv2.imencode(".png", np.zeros((4, 4, 3), np.uint8))[1].tobytes()


class FakeFetch:
    def __init__(self, files):
        self.files, self.calls = files, []

    def __call__(self, url):
        self.calls.append(url)
        return self.files.get(url)


def test_fetch_downloads_once_and_local_finds_it(tmp_path):
    url = "https://x/img/champion/LeeSin.png"
    f = FakeFetch({url: _png()})
    store = ImageStore(tmp_path, fetch=f)
    assert store.local(url) is None
    p = store.fetch(url)
    assert p.exists() and store.local(url) == p
    store.fetch(url)
    assert f.calls == [url]


def test_missing_or_broken_images_are_not_cached(tmp_path):
    f = FakeFetch({"https://x/a.png": b"<html>nope</html>"})
    store = ImageStore(tmp_path, fetch=f)
    assert store.fetch("https://x/a.png") is None and store.local("https://x/a.png") is None
    assert store.fetch("https://x/b.png") is None


def test_prefetch_skips_none_and_duplicates(tmp_path):
    f = FakeFetch({"https://x/a.png": _png()})
    ImageStore(tmp_path, fetch=f).prefetch(["https://x/a.png", None, "https://x/a.png"])
    assert f.calls == ["https://x/a.png"]


def test_concurrent_fetches_of_the_same_icon_do_not_fail(tmp_path):
    import threading
    import time

    def slow(url):
        time.sleep(0.01)
        return _png()

    errors = []

    def run():
        try:
            for i in range(10):
                ImageStore(tmp_path, fetch=slow).fetch(f"https://x/{i}.png")
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and len(list(tmp_path.glob("*.png"))) == 10

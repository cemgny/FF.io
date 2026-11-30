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


def test_old_miss_marker_is_rechecked(tmp_path):
    import os
    import time

    f = FakeFetch({})
    store = IconStore(tmp_path, fetch=f)
    assert store.icon("Ahri", 7) is None
    for m in (tmp_path / "ahri").glob("*.miss"):
        old = time.time() - 2 * 24 * 3600
        os.utime(m, (old, old))
    f.files["ahri_circle_7.png"] = _png((5, 5, 5))  # published later (e.g. after patch day)
    assert tuple(IconStore(tmp_path, fetch=f).icon("Ahri", 7)[0, 0]) == (5, 5, 5)


def test_stale_icon_is_refreshed_but_kept_when_offline(tmp_path):
    import os
    import time

    f = FakeFetch({"ahri_circle_7.png": _png((1, 1, 1))})
    IconStore(tmp_path, fetch=f).icon("Ahri", 7)
    p = tmp_path / "ahri" / "ahri_circle_7.png"
    old = time.time() - 30 * 24 * 3600
    os.utime(p, (old, old))
    f.files["ahri_circle_7.png"] = None  # offline
    assert tuple(IconStore(tmp_path, fetch=f).icon("Ahri", 7)[0, 0]) == (1, 1, 1)
    f.files["ahri_circle_7.png"] = _png((9, 9, 9))  # champion visual update
    assert tuple(IconStore(tmp_path, fetch=f).icon("Ahri", 7)[0, 0]) == (9, 9, 9)


def test_skin_zero_is_fetched_once(tmp_path):
    f = FakeFetch({"sion_circle.png": _png()})
    IconStore(tmp_path, fetch=f).icon("Sion", 0)
    assert len(f.calls) == len(set(f.calls)) == 2


def test_icons_gives_the_skin_and_the_default_icon(tmp_path):
    # Bots report a skin id but the minimap shows their default skin: match against both.
    f = FakeFetch({"teemo_circle_14.png": _png((1, 2, 3)), "teemo_circle_0.png": _png((4, 5, 6))})
    icons = IconStore(tmp_path, fetch=f).icons("Teemo", 14)
    assert [tuple(i[0, 0]) for i in icons] == [(1, 2, 3), (4, 5, 6)]


def test_icons_without_a_skin_is_just_the_default(tmp_path):
    f = FakeFetch({"olaf_circle.png": _png((7, 8, 9))})
    store = IconStore(tmp_path, fetch=f)
    assert [tuple(i[0, 0]) for i in store.icons("Olaf", 0)] == [(7, 8, 9)]
    assert [tuple(i[0, 0]) for i in store.icons("Olaf", 5)] == [(7, 8, 9)]   # skin 5 not published
    assert IconStore(tmp_path / "x", fetch=FakeFetch({})).icons("Nobody", 3) == []


LISTING = b'<a href="blitzcrank_circle_1.png">x</a> <a href="blitzcrank_circle_20.png">x</a> <a href="steamgolem_circle.png">x</a> <a href="steamgolem_square.png">x</a>'


def test_default_icon_under_an_internal_name_is_found_in_the_folder(tmp_path):
    # Blitzcrank's default icon is steamgolem_circle.png: neither blitzcrank_circle_0 nor blitzcrank_circle exist.
    f = FakeFetch({"": LISTING, "steamgolem_circle.png": _png((9, 9, 9))})
    icons = IconStore(tmp_path, fetch=f).icons("Blitzcrank", 0)
    assert [tuple(i[0, 0]) for i in icons] == [(9, 9, 9)]
    again = FakeFetch({})                                 # second time: straight from the disk cache
    assert [tuple(i[0, 0]) for i in IconStore(tmp_path, fetch=again).icons("Blitzcrank", 0)] == [(9, 9, 9)]
    assert again.calls == []


def test_an_unusable_folder_listing_means_no_default_icon(tmp_path):
    f = FakeFetch({"": b"<html>nothing here</html>"})
    assert IconStore(tmp_path, fetch=f).icons("Nobody", 0) == []


BRIAR_LISTING = (b'<a href="briar_circle_0.png">x</a> <a href="briar_circle_1.png">x</a> '
                 b'<a href="briar_circle_10.png">x</a> <a href="briar_circle_20.png">x</a>')


def test_a_chroma_uses_its_skins_icon(tmp_path):
    # Skin 13 is "Primordian Briar (Aquamarine)", a chroma of skin 10: the minimap shows skin 10's icon.
    f = FakeFetch({"": BRIAR_LISTING, "briar_circle_10.png": _png((1, 1, 1)), "briar_circle_0.png": _png((2, 2, 2))})
    icons = IconStore(tmp_path, fetch=f).icons("Briar", 13)
    assert [tuple(i[0, 0]) for i in icons] == [(1, 1, 1), (2, 2, 2)]
    again = FakeFetch({})
    assert len(IconStore(tmp_path, fetch=again).icons("Briar", 13)) == 2 and again.calls == []   # all cached


def test_a_chroma_below_any_skin_icon_falls_back_to_the_default(tmp_path):
    f = FakeFetch({"": BRIAR_LISTING, "briar_circle_0.png": _png((2, 2, 2))})
    store = IconStore(tmp_path, fetch=f)
    assert [tuple(i[0, 0]) for i in store.icons("Briar", 0)] == [(2, 2, 2)]
    f.files["briar_circle_1.png"] = _png((3, 3, 3))
    assert [tuple(i[0, 0]) for i in store.icons("Briar", 5)] == [(3, 3, 3), (2, 2, 2)]   # 5 is a chroma of 1

from lolhelper.app import poll_wait, safe_shutdown, toggle_alert
from lolhelper.dragon import Alert


def test_safe_shutdown_runs_every_step_even_if_one_fails():
    done = []

    def boom():
        raise OSError("disk full")

    safe_shutdown(lambda: done.append("timer"), boom, lambda: done.append("release"), lambda: done.append("quit"))
    assert done == ["timer", "release", "quit"]


def test_poll_wait_keeps_a_fixed_rate():
    assert poll_wait(0.5, 0.1) == 0.4
    assert poll_wait(0.5, 0.7) == 0.0


def test_toggle_alert_texts():
    assert toggle_alert("İMLEÇ KİLİDİ", True) == Alert("İMLEÇ KİLİDİ AÇIK", "big")
    assert toggle_alert("EJDERHA UYARILARI", False) == Alert("EJDERHA UYARILARI KAPALI", "big")

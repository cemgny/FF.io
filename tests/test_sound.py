import wave

from lolhelper.dragon import Alert
from lolhelper.sound import JUNGLER_FILE, ROAR_FILE, AlertSound, make_wav, sound_for


def test_sound_for_alerts():
    assert sound_for(Alert("DRAGON IN 60s", "big")) == "roar"
    assert sound_for(Alert("ELDER IN 15s", "big")) == "roar"
    assert sound_for(Alert("MID MISSING", "big")) == "chime"   # only the dragon roars
    assert sound_for(Alert("DRAGON 3", "countdown")) == "tick"
    assert sound_for(Alert("DRAGON 1", "countdown")) == "tick"
    assert sound_for(Alert("DRAGON 7", "countdown")) is None


def test_make_wav_writes_a_short_valid_file(tmp_path):
    for kind in ("chime", "tick"):
        p = make_wav(tmp_path / f"{kind}.wav", kind)
        with wave.open(str(p)) as w:
            seconds = w.getnframes() / w.getframerate()
            assert w.getnchannels() == 1 and w.getsampwidth() == 2 and 0.03 < seconds < 1.0


class FakePlayer:
    def __init__(self):
        self.played, self.volume = [], None

    def __call__(self, path, volume):
        self.played.append(path.name)
        self.volume = volume


def test_alert_sound_plays_and_respects_settings(tmp_path):
    player = FakePlayer()
    s = AlertSound(tmp_path, play=player)
    s.play(Alert("DRAGON IN 60s", "big"), enabled=True, volume=70)
    s.play(Alert("DRAGON 7", "countdown"), enabled=True, volume=70)
    s.play(Alert("DRAGON 2", "countdown"), enabled=True, volume=70)
    s.play(Alert("DRAGON IN 30s", "big"), enabled=False, volume=70)
    assert player.played == ["dragon_roar.wav", "tick.wav"] and player.volume == 0.7


def test_prepare_writes_both_sounds_and_play_never_raises(tmp_path):
    s = AlertSound(tmp_path, play=FakePlayer())
    s.prepare()
    assert all((tmp_path / f"{k}.wav").exists() for k in ("chime", "tick"))
    (tmp_path / "blocked").write_text("a file, not a folder")
    broken = AlertSound(tmp_path / "blocked" / "sounds", play=FakePlayer())
    broken.play(Alert("DRAGON IN 60s", "big"), enabled=True, volume=70)  # must not raise


def test_jungler_cue_plays_the_bundled_sword(tmp_path):
    played = []
    s = AlertSound(tmp_path, play=lambda path, volume: played.append((path, volume)))
    s.play_kind("caution", enabled=True, volume=80)
    assert played == [(JUNGLER_FILE, 0.8)] and not (tmp_path / "caution.wav").exists()


def test_bundled_sword_is_short_and_clean():
    import numpy as np

    rate, x = _read(JUNGLER_FILE)
    assert 0.3 < len(x) / rate < 1.2               # a quick cue, never in the way of the game audio
    assert np.abs(x).max() < 0.95


def test_sword_credit_ships_with_it():
    credits = (JUNGLER_FILE.parent / "CREDITS.txt").read_text(encoding="utf-8")
    assert "freesound.org/people/Qat/sounds/107589" in credits



def _read(path):
    import numpy as np

    with wave.open(str(path)) as w:
        assert w.getnchannels() == 1 and w.getsampwidth() == 2
        rate = w.getframerate()
        return rate, np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float) / 32767


def test_bundled_roar_is_a_short_clean_wav():
    import numpy as np

    rate, x = _read(ROAR_FILE)
    assert 1.0 < len(x) / rate < 2.5
    assert np.abs(x).max() < 0.95                       # no clipping
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)))  # noqa: E731
    assert rms(x[-rate // 20:]) < rms(x[: len(x) // 2]) / 4   # fades out instead of cutting off


def test_roar_plays_the_bundled_file_never_a_cache_copy(tmp_path):
    played = []
    s = AlertSound(tmp_path, play=lambda path, volume: played.append(path))
    s.play(Alert("ELDER IN 30s", "big"), enabled=True, volume=50)
    assert played == [ROAR_FILE] and not (tmp_path / "roar.wav").exists()


def test_roar_credit_ships_with_it():
    credits = (ROAR_FILE.parent / "CREDITS.txt").read_text(encoding="utf-8")
    assert "CC0" in credits and "freesound.org/people/bevibeldesign/sounds/315798" in credits

import wave

from lolhelper.dragon import Alert
from lolhelper.sound import AlertSound, make_wav, sound_for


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
    assert player.played == ["roar.wav", "tick.wav"] and player.volume == 0.7


def test_prepare_writes_both_sounds_and_play_never_raises(tmp_path):
    s = AlertSound(tmp_path, play=FakePlayer())
    s.prepare()
    assert all((tmp_path / f"{k}.wav").exists() for k in ("chime", "tick", "caution", "roar"))
    (tmp_path / "blocked").write_text("a file, not a folder")
    broken = AlertSound(tmp_path / "blocked" / "sounds", play=FakePlayer())
    broken.play(Alert("DRAGON IN 60s", "big"), enabled=True, volume=70)  # must not raise


def test_caution_sound(tmp_path):
    player = FakePlayer()
    s = AlertSound(tmp_path, play=player)
    s.play_kind("caution", enabled=True, volume=80)
    assert player.played == ["caution.wav"] and player.volume == 0.8
    with wave.open(str(tmp_path / "caution.wav")) as w:
        assert 0.2 < w.getnframes() / w.getframerate() < 0.8


def _roar(tmp_path):
    import numpy as np

    p = make_wav(tmp_path / "roar.wav", "roar")
    with wave.open(str(p)) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float) / 32767
    return p, rate, x


def test_roar_is_a_long_low_growl(tmp_path):
    import numpy as np

    _, rate, x = _roar(tmp_path)
    assert 1.0 < len(x) / rate < 2.0
    spectrum = np.abs(np.fft.rfft(x)) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / rate)
    assert spectrum[freqs < 1000].sum() / spectrum.sum() > 0.6        # mostly low: a roar, not a beep
    assert spectrum[(freqs > 1500) & (freqs < 5000)].sum() > 0.01 * spectrum.sum()  # with some grit/breath
    assert np.abs(x).max() < 0.95                                      # no hard clipping


def test_roar_swells_and_fades(tmp_path):
    import numpy as np

    _, rate, x = _roar(tmp_path)
    rms = lambda a: float(np.sqrt(np.mean(a ** 2)))  # noqa: E731
    start, body, end = rms(x[: rate // 50]), rms(x[int(0.2 * rate): int(0.6 * rate)]), rms(x[-rate // 20:])
    assert start < body / 2 and end < body / 4


def test_roar_is_the_same_every_time(tmp_path):
    a = make_wav(tmp_path / "a.wav", "roar").read_bytes()
    b = make_wav(tmp_path / "b.wav", "roar").read_bytes()
    assert a == b

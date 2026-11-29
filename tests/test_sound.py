import wave

from lolhelper.dragon import Alert
from lolhelper.sound import AlertSound, make_wav, sound_for


def test_sound_for_alerts():
    assert sound_for(Alert("DRAGON IN 60s", "big")) == "chime"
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
    assert player.played == ["chime.wav", "tick.wav"] and player.volume == 0.7

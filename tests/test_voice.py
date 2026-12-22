from types import SimpleNamespace

from lolhelper.voice import SCRIPT, VoiceCalls, clip_for_alert, clip_for_jungler, clip_for_reminder, group_of


def settings(**over):
    base = dict(sound_enabled=True, voice_calls_enabled=True, voice_off=[], voice_name="skye", voice_volume=80)
    return SimpleNamespace(**{**base, **over})


def calls(root, clips=SCRIPT, **over):
    tmp_path = root / f"v{len(list(root.iterdir()))}"
    (tmp_path / over.get("voice_name", "skye")).mkdir(parents=True)
    for clip in clips:
        (tmp_path / over.get("voice_name", "skye") / f"{clip}.wav").write_bytes(b"x")
    played, now = [], [100.0]
    return VoiceCalls(settings(**over), lambda p, v: played.append((p.stem, v)), tmp_path, lambda: now[0]), played, now


def test_alert_texts_map_to_clips():
    assert clip_for_alert("TOP MISSING") == "top_miss"
    assert clip_for_alert("BOT MISSING") == "bot_miss"
    assert clip_for_alert("DRAGON IN 60s") == "dragon_one_minute"
    assert clip_for_alert("ELDER IN 60s") == "elder_one_minute"
    assert clip_for_alert("DRAGON IN 30s") is None
    assert clip_for_alert("BARON FREE · enemy jungler dead") == "baron_free"
    assert clip_for_alert("VOIDGRUBS FREE · x") == "grubs_free"
    assert clip_for_alert("5v4 · 30s · TAKE VOIDGRUBS") == "grubs_free"
    assert clip_for_alert("5v4 · 30s · TAKE DRAGON") == "dragon_free"
    assert clip_for_alert("ENEMY LEVEL 6") is None


def test_reminders_and_jungler():
    assert clip_for_reminder("Baron in 1:10") == "baron_one_minute"
    assert clip_for_reminder("Voidgrubs in 1:00") == "grubs_one_minute"
    assert clip_for_reminder("No control ward") == "control_ward"
    assert clip_for_reminder("Dragon in 1:00") is None
    assert clip_for_jungler(None, lambda p: "TOP") == "jungler_spotted"
    assert clip_for_jungler((1, 1), lambda p: "BOT") == "jungler_bot"
    assert clip_for_jungler((1, 1), lambda p: "RIVER") == "jungler_spotted"
    assert {group_of(c) for c in SCRIPT} == {"miss", "jungler", "objectives"}


def test_say_plays_and_holds_back_overlap_and_repeats(tmp_path):
    voice, played, now = calls(tmp_path)
    assert voice.say("top_miss") and played == [("top_miss", 0.8)]
    now[0] += 1.0
    assert voice.say("mid_miss") and len(played) == 1          # too soon after another call: dropped, still handled
    now[0] += 2.0
    assert voice.say("top_miss") and len(played) == 1          # the same call again within a few seconds
    assert voice.say("mid_miss") and played[-1][0] == "mid_miss"
    now[0] += 10.0
    assert voice.say("top_miss") and len(played) == 3


def test_the_sample_plays_at_the_volume_being_set_every_time(tmp_path):
    voice, played, _ = calls(tmp_path, voice_volume=30)
    voice.sample()
    voice.sample()
    assert played == [("control_ward", 0.3)] * 2
    voice, played, _ = calls(tmp_path, sound_enabled=False)
    voice.sample()
    assert played == []


def test_say_falls_back_when_off_or_missing(tmp_path):
    assert not calls(tmp_path)[0].say(None)
    assert not calls(tmp_path, clips=())[0].say("top_miss")
    assert not calls(tmp_path, voice_calls_enabled=False)[0].say("top_miss")
    assert not calls(tmp_path, sound_enabled=False)[0].say("top_miss")
    voice, played, _ = calls(tmp_path, voice_off=["top_miss"])
    assert not voice.say("top_miss") and voice.say("mid_miss") and played[0][0] == "mid_miss"
    voice, played, _ = calls(tmp_path, voice_name="juno")
    assert voice.say("top_miss") and voice.folder().name == "juno"
    assert calls(tmp_path, voice_name="nobody", clips=())[0].folder().name == "skye"
    assert calls(tmp_path, clips=("top_miss",))[0].available() == ["top_miss"]


def test_tray_has_a_switch_per_call_and_a_voice_choice(qtbot):
    from lolhelper.config import Settings
    from lolhelper.tray import LolTray

    class Lock:
        enabled = False

    s, saved = Settings(), []
    tray = LolTray(s, Lock(), on_quit=lambda: None, on_change=lambda: saved.append(1))
    assert set(tray.voice_clip_actions) == set(SCRIPT)
    assert not tray.voice_clip_actions["dragon_one_minute"].isChecked()      # the roar says it already
    assert tray.voice_clip_actions["top_miss"].isChecked()
    tray.voice_clip_actions["top_miss"].setChecked(False)
    tray.voice_clip_actions["dragon_one_minute"].setChecked(True)
    assert s.voice_off == ["elder_one_minute", "top_miss"] and saved

    pages = {title: [a.text() for a in actions] for title, actions in tray.sections()}
    assert len(pages["Voice calls"]) == len(SCRIPT) and "Jungler bottom" in pages["Voice calls"]
    assert "Voice artist: Juno (off: Skye)" in pages["Sound"]

    tray.voice_juno_action.setChecked(True)
    assert s.voice_name == "juno" and tray.voice_name_actions["juno"].isChecked()
    tray.voice_name_actions["skye"].trigger()
    assert s.voice_name == "skye" and not tray.voice_juno_action.isChecked()

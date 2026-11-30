from lolhelper.config import Settings, SettingsStore, load_settings, save_settings


def test_bom_file_loads(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"hotkey_dragon": "ctrl+alt+f9", "dragon_thresholds": [90, 45]}', encoding="utf-8-sig")
    s = load_settings(p)
    assert s.hotkey_dragon == "ctrl+alt+f9" and s.dragon_thresholds == [90, 45]


def test_store_never_writes_a_file_that_failed_to_parse(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"cursor_lock_enabled": false,}', encoding="utf-8")  # trailing comma
    before = p.read_bytes()
    store = SettingsStore(p)
    s = store.load()
    s.dragon_alerts_enabled = False
    store.save(s)
    assert p.read_bytes() == before


def test_store_save_keeps_unknown_keys_and_untouched_bad_values(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"future_key": 7, "dragon_respawn_s": "beş", "cursor_lock_enabled": true}', encoding="utf-8")
    store = SettingsStore(p)
    s = store.load()
    s.cursor_lock_enabled = False
    store.save(s)
    data = __import__("json").loads(p.read_text(encoding="utf-8"))
    assert data == {"future_key": 7, "dragon_respawn_s": "beş", "cursor_lock_enabled": False}


def test_store_save_without_changes_does_not_write(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"cursor_lock_enabled": true}', encoding="utf-8")
    store = SettingsStore(p)
    store.save(store.load())
    assert p.read_text(encoding="utf-8") == '{"cursor_lock_enabled": true}'


def test_unwritable_location_does_not_crash(tmp_path):
    p = tmp_path / "missing-dir" / "settings.json"
    store = SettingsStore(p)
    s = store.load()
    assert s == Settings()
    s.cursor_lock_enabled = False
    store.save(s)  # must not raise


def test_new_settings_ranges(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(
        '{"vision_fps": 60, "minimap_rect_bp": [1, 2, 3, 99999], "jungler_unknown_fraction": 2}',
        encoding="utf-8",
    )
    s = load_settings(p)
    assert s.vision_fps == 6.0 and s.minimap_rect_bp == [] and s.jungler_unknown_fraction == 0.5


def test_out_of_range_values_use_default(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text(
        '{"poll_interval_s": 0, "alert_duration_ms": -5, "dragon_thresholds": [-5, 30],'
        ' "dragon_countdown_from": -1, "first_dragon_spawn_s": -10}',
        encoding="utf-8",
    )
    s = load_settings(p)
    d = Settings()
    assert (s.poll_interval_s, s.alert_duration_ms, s.dragon_thresholds) == (
        d.poll_interval_s, d.alert_duration_ms, d.dragon_thresholds)
    assert (s.dragon_countdown_from, s.first_dragon_spawn_s) == (d.dragon_countdown_from, d.first_dragon_spawn_s)


def test_missing_file_creates_defaults(tmp_path):
    p = tmp_path / "settings.json"
    s = load_settings(p)
    assert s == Settings()
    assert p.exists()


def test_roundtrip(tmp_path):
    p = tmp_path / "settings.json"
    s = Settings(cursor_lock_enabled=False, dragon_thresholds=[45, 20])
    save_settings(s, p)
    assert load_settings(p) == s


def test_unknown_keys_ignored(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"foo": 1, "dragon_respawn_s": 290}', encoding="utf-8")
    assert load_settings(p).dragon_respawn_s == 290


def test_bad_type_uses_default_for_that_key(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"dragon_respawn_s": "beş dakika", "cursor_lock_enabled": false}', encoding="utf-8")
    s = load_settings(p)
    assert s.dragon_respawn_s == 300.0
    assert s.cursor_lock_enabled is False


def test_invalid_json_falls_back_without_overwriting(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{ bozuk", encoding="utf-8")
    assert load_settings(p) == Settings()
    assert p.read_text(encoding="utf-8") == "{ bozuk"


def test_sound_volume_range(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"sound_volume": 150}', encoding="utf-8")
    assert load_settings(p).sound_volume == 70


def test_packaged_app_logs_next_to_the_exe(monkeypatch, tmp_path):
    import sys

    from lolhelper.config import log_path

    assert log_path() is None                       # from source: the console is enough
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Feeder.io.exe"))
    assert log_path() == tmp_path / "feeder.log"


def test_windowed_exe_without_a_console_logs_to_the_file_only(monkeypatch, tmp_path):
    import logging
    import sys

    from lolhelper import app

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Feeder.io.exe"))
    monkeypatch.setattr(sys, "stderr", None)        # a windowed exe has no console streams
    handlers = app._log_handlers()
    try:
        assert len(handlers) == 1 and isinstance(handlers[0], logging.FileHandler)
        assert handlers[0].baseFilename == str(tmp_path / "feeder.log")
    finally:
        for h in handlers:
            h.close()


def test_the_diagnosis_logs_to_its_own_file(monkeypatch, tmp_path):
    import sys

    from lolhelper.config import log_path

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Feeder.io.exe"))
    assert log_path("feeder-diagnose.log") == tmp_path / "feeder-diagnose.log"   # never truncates the app's log


def test_miss_calls_after_5_seconds_by_default_and_kept_in_range(tmp_path):
    from lolhelper.config import Settings, SettingsStore

    assert Settings().miss_unseen_s == 5.0
    path = tmp_path / "settings.json"
    for raw, expected in (("2", 5.0), ("90", 5.0), ("12", 12.0)):
        path.write_text('{"miss_unseen_s": %s}' % raw, encoding="utf-8")
        assert SettingsStore(path).load().miss_unseen_s == expected

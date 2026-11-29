from lolhelper.config import Settings, load_settings, save_settings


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

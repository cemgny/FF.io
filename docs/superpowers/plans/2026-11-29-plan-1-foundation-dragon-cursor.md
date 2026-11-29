# Plan 1 — Foundation, Dragon Timer, Cursor Lock — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python tray app that wakes up when a Summoner's Rift game starts. It shows large dragon spawn alerts (60/30/15 s, a 10 s countdown, "DOĞDU") over the game, and locks the cursor to the LoL window while LoL is in the foreground.

**Architecture:** This is one PySide6 process. A poller thread reads Riot's Live Client Data API, or a recorded replay file, about twice a second. The raw JSON is parsed into an immutable `GameSnapshot`. Pure-logic modules (`session`, `dragon`, `cursorlock`) turn snapshots into alerts and actions. A transparent, click-through Qt window draws the alerts. Win32 calls go through `ctypes` in one module (`winutil`) and are injected into the logic, so the logic can be tested without Windows or a game.

**Tech Stack:** Python 3.14 (venv via `py -3.14`), PySide6 6.12.0, requests 2.34.2, pytest 9.2.0, pytest-qt (latest), ctypes for Win32.

**Spec:** `docs/superpowers/specs/2026-11-29-lol-overlay-design.md` — this plan covers spec §7.1 (structure), §7.8 (dragon), §7.9 (cursor lock), the mode gate from §3, and the replay/record testing from §8. These are covered by later plans: minimap calibration and vision (§7.2–7.4), the build panel (§7.5), back/push (§7.6–7.7) and packaging.

## Global Constraints

- **Never touch the game process.** No memory reading, no injection, no hooks into LoL, no SendInput/keystrokes/clicks to the game. The only game data comes from `https://127.0.0.1:2999/liveclientdata/allgamedata`.
- The overlay must never take focus or swallow clicks. It must be click-through, no-activate and tool-window.
- UI text is Turkish.
- Supported modes are Summoner's Rift 5v5 only: `gameData.mapNumber == 11` and `gameData.gameMode` in `{"CLASSIC", "PRACTICETOOL"}`. Every other mode keeps the overlay silent.
- Nothing is hard-coded to 5120×1440. All placement derives from the LoL window rect or the screen.
- Dragon timing constants live in settings and are configurable: first spawn `300` s, respawn `300` s, Elder respawn `360` s.
- Alert thresholds: `[60, 30, 15]` s. Countdown from `10` s.
- Settings live in one hand-editable JSON file, `settings.json`. It sits next to the exe when frozen, otherwise at the project root.
- When the app is unsure, it stays silent instead of raising a wrong alert.

## Review Focus

1. **Turkish client.** `summonerSpells.*.displayName` is localized ("Çarp", not "Smite"). Smite detection must use `rawDisplayName` containing `SummonerSmite`. Test: Task 2 `test_smite_detected_from_raw_name_in_turkish_client`.
2. **App started mid-game, or a lag spike.** The remaining time is already below the thresholds, or one tick jumps across several of them. There must be no burst of stale alerts; at most the lowest crossed threshold fires. Tests: Task 4 `test_no_alerts_on_first_update_mid_window` and `test_lag_jump_fires_only_lowest_threshold`.
3. **Second game in the same app run.** The API goes away (None), or `gameTime` goes backwards. Dragon state must reset and must not carry over kills from the last game. Test: Task 6 `test_new_game_resets_dragon_alerts`.
4. **Broken hand-edited `settings.json`.** The app starts with defaults for the bad keys. It must not crash and must not overwrite the user's file. Test: Task 1 `test_invalid_json_falls_back_without_overwriting` and `test_bad_type_uses_default_for_that_key`.
5. **Cursor never trapped.** Alt-tab, LoL closed, LoL minimized, or the app quitting must release the clip. Tests: Task 5 `test_releases_when_lol_not_foreground`, `test_releases_when_lol_window_gone` and `test_release_on_shutdown`.

---

## File Structure

```
pyproject.toml                 project metadata, deps, pytest config (pythonpath=src)
.gitignore                     .venv/, settings.json, recordings/, __pycache__/, dist/, build/
src/lolhelper/__init__.py
src/lolhelper/__main__.py      `python -m lolhelper` → app.main()
src/lolhelper/config.py        Settings dataclass, load/save, settings_path()
src/lolhelper/snapshot.py      GameSnapshot / Player / Event + parse_snapshot()
src/lolhelper/liveclient.py    LiveClientSource, ReplaySource, Recorder
src/lolhelper/dragon.py        compute_dragon_state(), DragonAlerts, Alert
src/lolhelper/winutil.py       ctypes Win32: LoL window, rects, foreground, ClipCursor, click-through, DPI, hotkeys
src/lolhelper/cursorlock.py    CursorLock (pure logic over an injected win API)
src/lolhelper/session.py       GameSession: snapshot → state + alerts
src/lolhelper/overlay.py       AlertOverlay (Qt transparent window)
src/lolhelper/hotkeys.py       parse_hotkey(), HotkeyManager (RegisterHotKey + native event filter)
src/lolhelper/tray.py          build_tray()
src/lolhelper/app.py           Poller thread + wiring + main()
tools/record_game.py           CLI: record live API to recordings/*.jsonl
tests/fixtures/allgamedata_midgame.json
tests/test_*.py
```

---

### Task 1: Project scaffold + settings

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/lolhelper/__init__.py`, `src/lolhelper/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `@dataclass class Settings` with fields and defaults: `cursor_lock_enabled: bool = True`, `dragon_alerts_enabled: bool = True`, `dragon_thresholds: list[int] = [60, 30, 15]`, `dragon_countdown_from: int = 10`, `first_dragon_spawn_s: float = 300.0`, `dragon_respawn_s: float = 300.0`, `elder_respawn_s: float = 360.0`, `poll_interval_s: float = 0.5`, `alert_duration_ms: int = 2500`, `hotkey_cursor_lock: str = "ctrl+alt+l"`, `hotkey_dragon: str = "ctrl+alt+d"`
  - `load_settings(path: Path) -> Settings`
  - `save_settings(settings: Settings, path: Path) -> None` (pretty JSON, UTF-8, `ensure_ascii=False`)
  - `settings_path() -> Path`: `Path(sys.executable).parent / "settings.json"` if `sys.frozen`, else repo root `/ "settings.json"`

- [ ] **Step 1: Init repo and venv**

Run: `git init; py -3.14 -m venv .venv; .venv\Scripts\python -m pip install PySide6==6.12.0 requests==2.34.2 pytest==9.2.0 pytest-qt`
Write `pyproject.toml` (name `lolhelper`, `requires-python = ">=3.12"`, those deps, `[tool.pytest.ini_options] pythonpath = ["src"]`, `testpaths = ["tests"]`) and `.gitignore` (the entries from File Structure).
Expected: `.venv\Scripts\python -c "import PySide6, requests"` exits 0.

- [ ] **Step 2: Write failing tests** in `tests/test_config.py`

```python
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
```

- [ ] **Step 3: Run** `.venv\Scripts\python -m pytest tests/test_config.py -v` → FAIL (import error)

- [ ] **Step 4: Implement `config.py`.** Type check per field: compare against the default's type. `int` is accepted for `float` fields. Lists must be lists of ints. Log a warning (stdlib `logging`) for each rejected key.

- [ ] **Step 5: Run** the same command → 5 passed

- [ ] **Step 6: Commit** `git add -A; git commit -m "feat: project scaffold and settings"`

---

### Task 2: Snapshot parsing

**Files:**
- Create: `src/lolhelper/snapshot.py`, `tests/fixtures/allgamedata_midgame.json`
- Test: `tests/test_snapshot.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Player`: `riot_id: str`, `game_name: str`, `summoner_name: str`, `champion: str`, `team: str` ("ORDER"/"CHAOS"), `position: str` ("" if absent), `level: int`, `is_dead: bool`, `respawn_timer: float`, `item_ids: tuple[int, ...]`, `has_smite: bool`; method `matches(name: str) -> bool` (case-insensitive equal to riot_id, game_name or summoner_name)
  - `@dataclass(frozen=True) class Event`: `name: str`, `time: float`, `data: dict` (the full raw event)
  - `@dataclass(frozen=True) class GameSnapshot`: `game_time: float`, `game_mode: str`, `map_number: int`, `active_name: str`, `current_gold: float`, `players: tuple[Player, ...]`, `events: tuple[Event, ...]`; properties `active_player -> Player | None`, `is_supported_mode -> bool`; method `team_of(name: str) -> str | None`
  - `parse_snapshot(raw: dict) -> GameSnapshot | None` — returns None when `gameData` or `allPlayers` is missing or empty (loading screen)

- [ ] **Step 1: Write the fixture** `tests/fixtures/allgamedata_midgame.json`. It holds 4 players: active player `Cem#TR1` (Lee Sin, ORDER, JUNGLE, English Smite), an ally `Ali#TR1` (Ahri, ORDER, MIDDLE), enemy `Veli#EUW` (Graves, CHAOS, JUNGLE, summonerSpellOne `{"displayName": "Çarp", "rawDisplayName": "GeneratedTip_SummonerSpell_SummonerSmite_DisplayName"}`), and enemy `Ayse#TR1` (Zed, CHAOS, MIDDLE, `isDead: true`, `respawnTimer: 12.5`). Give at least one item to each player. Use the real API shape: `activePlayer.riotId`, `activePlayer.currentGold: 1312.5`, `allPlayers[].riotId / riotIdGameName / summonerName / championName / team / position / level / isDead / respawnTimer / items[{itemID}] / summonerSpells`. Set `events.Events` to `GameStart@0.0` and `DragonKill@612.3` (`DragonType "Fire"`, `KillerName "Veli"`). Set `gameData` to `{"gameMode": "CLASSIC", "gameTime": 700.0, "mapNumber": 11}`.

- [ ] **Step 2: Write failing tests**

```python
def test_parses_core_fields(midgame):            # fixture loads the JSON
    s = parse_snapshot(midgame)
    assert s.game_time == 700.0 and s.current_gold == 1312.5
    assert s.active_player.champion == "Lee Sin"
    assert len(s.players) == 4

def test_smite_detected_from_raw_name_in_turkish_client(midgame):
    s = parse_snapshot(midgame)
    graves = next(p for p in s.players if p.champion == "Graves")
    ahri = next(p for p in s.players if p.champion == "Ahri")
    assert graves.has_smite and not ahri.has_smite

def test_team_of_matches_game_name_and_riot_id(midgame):
    s = parse_snapshot(midgame)
    assert s.team_of("Veli") == "CHAOS"
    assert s.team_of("veli#euw") == "CHAOS"
    assert s.team_of("Nobody") is None

def test_supported_modes(midgame):
    assert parse_snapshot(midgame).is_supported_mode
    for mode, mapnum in [("ARAM", 12), ("CHERRY", 30), ("CLASSIC", 12), ("URF", 11)]:
        midgame["gameData"].update(gameMode=mode, mapNumber=mapnum)
        assert not parse_snapshot(midgame).is_supported_mode
    midgame["gameData"].update(gameMode="PRACTICETOOL", mapNumber=11)
    assert parse_snapshot(midgame).is_supported_mode

def test_loading_screen_returns_none():
    assert parse_snapshot({}) is None
    assert parse_snapshot({"gameData": {"gameTime": 0}, "allPlayers": []}) is None

def test_old_client_without_riot_id(midgame):
    for p in midgame["allPlayers"]:
        p.pop("riotId", None); p.pop("riotIdGameName", None)
    midgame["activePlayer"].pop("riotId", None)
    midgame["activePlayer"]["summonerName"] = midgame["allPlayers"][0]["summonerName"]
    assert parse_snapshot(midgame).active_player is not None
```

- [ ] **Step 3: Run** `.venv\Scripts\python -m pytest tests/test_snapshot.py -v` → FAIL

- [ ] **Step 4: Implement `snapshot.py`.** `active_name` comes from `activePlayer.riotId`, falling back to `activePlayer.summonerName`. Missing optional keys use defaults; the parser never raises `KeyError`.

- [ ] **Step 5: Run** → 6 passed

- [ ] **Step 6: Commit** `feat: parse live client snapshots`

---

### Task 3: Live client source, replay source, recorder

**Files:**
- Create: `src/lolhelper/liveclient.py`, `tools/record_game.py`
- Test: `tests/test_liveclient.py`

**Interfaces:**
- Consumes: nothing
- Produces:
  - `LIVE_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"`
  - `class SnapshotSource(Protocol): def fetch(self) -> dict | None`
  - `class LiveClientSource(session: requests.Session | None = None, url: str = LIVE_URL, timeout: float = 0.5)`. Its `fetch()` returns parsed JSON, or None on connection error, timeout, non-200 or invalid JSON. It uses `verify=False` and silences `urllib3` `InsecureRequestWarning` for this host only (it uses a dedicated session; it never disables warnings globally).
  - `class ReplaySource(path: Path)`. It reads a JSONL file whose lines are `{"t": float, "data": dict | null}`. Each `fetch()` returns the next line's `data`, and None after the end.
  - `class Recorder(path: Path)`. `write(data: dict | None, t: float) -> None` appends one JSONL line.
  - `tools/record_game.py`: `python tools/record_game.py [--interval 1.0]`. It waits for a game, records to `recordings/YYYYmmdd-HHMMSS.jsonl` while fetch returns data, and stops after 10 consecutive Nones once recording has started.

- [ ] **Step 1: Write failing tests**

```python
class FakeResp:
    def __init__(self, status, payload): self.status_code, self._p = status, payload
    def json(self):
        if isinstance(self._p, Exception): raise self._p
        return self._p

class FakeSession:
    def __init__(self, result): self.result, self.calls = result, []
    def get(self, url, **kw):
        self.calls.append(kw)
        if isinstance(self.result, Exception): raise self.result
        return self.result

def test_fetch_ok_uses_no_verify_and_timeout():
    s = FakeSession(FakeResp(200, {"a": 1}))
    assert LiveClientSource(session=s).fetch() == {"a": 1}
    assert s.calls[0]["verify"] is False and s.calls[0]["timeout"] == 0.5

def test_fetch_connection_error_returns_none():
    assert LiveClientSource(session=FakeSession(requests.ConnectionError())).fetch() is None

def test_fetch_404_and_bad_json_return_none():
    assert LiveClientSource(session=FakeSession(FakeResp(404, {}))).fetch() is None
    assert LiveClientSource(session=FakeSession(FakeResp(200, ValueError()))).fetch() is None

def test_record_then_replay(tmp_path):
    p = tmp_path / "r.jsonl"
    rec = Recorder(p); rec.write({"x": 1}, 0.0); rec.write(None, 0.5); rec.write({"x": 2}, 1.0)
    src = ReplaySource(p)
    assert [src.fetch(), src.fetch(), src.fetch(), src.fetch()] == [{"x": 1}, None, {"x": 2}, None]
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_liveclient.py -v` → FAIL
- [ ] **Step 3: Implement `liveclient.py` and `tools/record_game.py`**
- [ ] **Step 4: Run** → 4 passed
- [ ] **Step 5: Commit** `feat: live client and replay sources`

---

### Task 4: Dragon timer logic

**Files:**
- Create: `src/lolhelper/dragon.py`
- Test: `tests/test_dragon.py`

**Interfaces:**
- Consumes: `GameSnapshot`, `Event`, `Settings`
- Produces:
  - `@dataclass(frozen=True) class DragonState`: `next_spawn: float`, `is_elder: bool`
  - `compute_dragon_state(snap: GameSnapshot, s: Settings) -> DragonState`
  - `@dataclass(frozen=True) class Alert`: `text: str`, `kind: str` (`"big"` | `"countdown"`)
  - `class DragonAlerts(s: Settings)`: `update(snap: GameSnapshot) -> list[Alert]`; `reset() -> None`

**Rules (from spec §7.8, values from Settings):**
- With no `DragonKill` events: `next_spawn = first_dragon_spawn_s`, `is_elder = False`.
- Otherwise, take the last kill by `EventTime`. Count non-Elder kills per team via `snap.team_of(KillerName)`. If any team has ≥ 4, it is Elder: `next_spawn = last.time + elder_respawn_s`, `is_elder = True`. Otherwise `next_spawn = last.time + dragon_respawn_s`. A kill whose killer's team is unknown still counts for respawn, but not toward a team's soul. `DragonType == "Elder"` kills never count toward soul; after one, the next spawn is Elder again.
- Alert text. The prefix `P` is `"EJDERHA"` or `"ELDER"`. Threshold alerts: `f"{P} {t} SN"` (kind `"big"`). Countdown: `f"{P} {n}"` for each whole second n from `dragon_countdown_from` down to 1 (kind `"countdown"`). At 0: `"EJDERHA DOĞDU"` / `"ELDER DOĞDU"` (kind `"big"`).
- A threshold fires when `prev_remaining > t >= remaining` (remaining = `next_spawn - game_time`). Per update, at most **one** alert is returned: the lowest crossed item among thresholds, countdown seconds and spawn.
- The first update after construction or `reset()` only records `prev_remaining`; it fires nothing.
- If `next_spawn` changes (a new kill), `prev_remaining` is rebased and nothing fires on that update.

- [ ] **Step 1: Write failing tests.** Use a helper `snap(game_time, kills=[(time, killer)], …)` that builds a `GameSnapshot` from the Task 2 dataclasses with ORDER players `"A1"…"A5"` and CHAOS players `"B1"…"B5"`.

```python
def test_first_spawn_default():
    st = compute_dragon_state(snap(100), Settings())
    assert st == DragonState(next_spawn=300.0, is_elder=False)

def test_respawn_after_kill():
    assert compute_dragon_state(snap(700, kills=[(612.3, "B1")]), Settings()).next_spawn == pytest.approx(912.3)

def test_soul_makes_elder():
    kills = [(400, "A1"), (800, "A2"), (1200, "B1"), (1600, "A3"), (2000, "A1")]
    st = compute_dragon_state(snap(2100, kills=kills), Settings())
    assert st.is_elder and st.next_spawn == 2360

def test_unknown_killer_counts_for_respawn_not_soul():
    kills = [(400, "A1"), (800, "A2"), (1200, "A3"), (1600, "??")]
    st = compute_dragon_state(snap(1700, kills=kills), Settings())
    assert not st.is_elder and st.next_spawn == 1900

def test_threshold_sequence():
    a = DragonAlerts(Settings())
    texts = []
    for t in range(230, 302):        # 1 s ticks across first spawn at 300
        texts += [x.text for x in a.update(snap(t))]
    assert texts[:3] == ["EJDERHA 60 SN", "EJDERHA 30 SN", "EJDERHA 15 SN"]
    assert texts[3:13] == [f"EJDERHA {n}" for n in range(10, 0, -1)]
    assert texts[13] == "EJDERHA DOĞDU" and len(texts) == 14

def test_no_alerts_on_first_update_mid_window():
    a = DragonAlerts(Settings())
    assert a.update(snap(255)) == []          # 45 s remaining: 60 already passed
    assert a.update(snap(256)) == []

def test_lag_jump_fires_only_lowest_threshold():
    a = DragonAlerts(Settings())
    a.update(snap(230))
    assert [x.text for x in a.update(snap(287))] == ["EJDERHA 15 SN"]

def test_new_kill_rebases_without_firing():
    a = DragonAlerts(Settings())
    a.update(snap(610))
    assert a.update(snap(613, kills=[(612.3, "B1")])) == []
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_dragon.py -v` → FAIL
- [ ] **Step 3: Implement `dragon.py`**
- [ ] **Step 4: Run** → 8 passed
- [ ] **Step 5: Commit** `feat: dragon spawn timer and alerts`

---

### Task 5: Win32 utilities + cursor lock

**Files:**
- Create: `src/lolhelper/winutil.py`, `src/lolhelper/cursorlock.py`
- Test: `tests/test_cursorlock.py`

**Interfaces:**
- Produces in `winutil.py` (ctypes, `user32`; Windows only):
  - `Rect = tuple[int, int, int, int]` (left, top, right, bottom, screen pixels)
  - `enable_dpi_awareness() -> None` — `SetProcessDpiAwarenessContext(-4)` (per-monitor v2). It ignores failure.
  - `find_lol_window() -> int | None`. First `FindWindowW("RiotWindowClass", None)`, then `FindWindowW(None, "League of Legends (TM) Client")`. It returns None if not found or if `IsIconic`.
  - `get_client_rect(hwnd: int) -> Rect`. `GetClientRect` plus `ClientToScreen`.
  - `foreground_window() -> int`
  - `clip_cursor(rect: Rect | None) -> None`. `ClipCursor(byref(RECT))`, or `ClipCursor(None)` to release.
  - `make_click_through(hwnd: int) -> None`. It ORs `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW` into `GWL_EXSTYLE` using `GetWindowLongPtrW`/`SetWindowLongPtrW`.
  - `register_hotkey(id: int, mods: int, vk: int) -> bool`, `unregister_hotkey(id: int) -> None`. Both pass hwnd NULL, so messages go to the calling thread's queue.
- Produces in `cursorlock.py`:
  - `class CursorLock(win, enabled: bool = True)`. `win` is any object with `find_lol_window`, `foreground_window`, `get_client_rect`, `clip_cursor` (the `winutil` module in production).
  - `enabled: bool` (property), `toggle() -> bool`, `tick() -> None`, `release() -> None`
  - Behavior: while enabled, LoL found and LoL is the foreground window, call `clip_cursor(rect)` **on every tick**, because Windows resets clips on focus or resize events. Otherwise, if a clip was applied, call `clip_cursor(None)` once. `release()` always calls `clip_cursor(None)` if a clip was applied.

- [ ] **Step 1: Write failing tests** using `FakeWin` (fields: `lol`, `fg`, `rect`, `clips: list`)

```python
def test_clips_when_lol_foreground():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 5120, 1440))
    c = CursorLock(w); c.tick(); c.tick()
    assert w.clips == [(0, 0, 5120, 1440)] * 2

def test_releases_when_lol_not_foreground():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100)); c = CursorLock(w); c.tick()
    w.fg = 2; c.tick(); c.tick()
    assert w.clips == [(0, 0, 100, 100), None]

def test_releases_when_lol_window_gone():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100)); c = CursorLock(w); c.tick()
    w.lol = None; c.tick()
    assert w.clips[-1] is None

def test_toggle_off_releases_and_stops():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100)); c = CursorLock(w); c.tick()
    assert c.toggle() is False; c.tick(); c.tick()
    assert w.clips == [(0, 0, 100, 100), None]

def test_release_on_shutdown():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100)); c = CursorLock(w); c.tick()
    c.release()
    assert w.clips[-1] is None

def test_never_clips_when_disabled():
    w = FakeWin(lol=1, fg=1, rect=(0, 0, 100, 100)); c = CursorLock(w, enabled=False); c.tick()
    assert w.clips == []
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_cursorlock.py -v` → FAIL
- [ ] **Step 3: Implement `winutil.py` and `cursorlock.py`.** `toggle()` to off calls `clip_cursor(None)` right away if a clip was applied; the next tick then does nothing.
- [ ] **Step 4: Run** → 6 passed. Smoke: `.venv\Scripts\python -c "from lolhelper import winutil as w; print(w.foreground_window(), w.find_lol_window())"` prints an int and `None` (no game open).
- [ ] **Step 5: Commit** `feat: win32 helpers and cursor lock`

---

### Task 6: Game session

**Files:**
- Create: `src/lolhelper/session.py`
- Test: `tests/test_session.py`

**Interfaces:**
- Consumes: `parse_snapshot`, `GameSnapshot`, `DragonAlerts`, `Alert`, `Settings`
- Produces:
  - `class GameSession(settings: Settings)`
  - `state: str` — one of `"waiting"` (no game), `"active"`, `"unsupported"` (another mode)
  - `on_raw(raw: dict | None) -> list[Alert]`. It parses the raw JSON. On None it sets `"waiting"` and resets the dragon state. On an unsupported mode it sets `"unsupported"` and returns `[]`. If `game_time` is lower than the last seen `game_time` by more than 5 s, it resets (new game). It returns `DragonAlerts.update(snap)` only when `settings.dragon_alerts_enabled`; otherwise it returns `[]`.

- [ ] **Step 1: Write failing tests** (reuse the Task 4 `snap` helper. Move it to `tests/helpers.py`, and build raw dicts with a `raw(game_time, kills, mode="CLASSIC", map_number=11)` helper that matches the fixture shape.)

```python
def test_waiting_then_active():
    g = GameSession(Settings())
    g.on_raw(None); assert g.state == "waiting"
    g.on_raw(raw(100)); assert g.state == "active"

def test_unsupported_mode_is_silent():
    g = GameSession(Settings())
    g.on_raw(raw(230, mode="ARAM", map_number=12))
    assert g.on_raw(raw(241, mode="ARAM", map_number=12)) == [] and g.state == "unsupported"

def test_new_game_resets_dragon_alerts():
    g = GameSession(Settings())
    g.on_raw(raw(600, kills=[(500, "B1")])); g.on_raw(raw(601, kills=[(500, "B1")]))
    g.on_raw(raw(230)); assert g.on_raw(raw(241)) == [Alert("EJDERHA 60 SN", "big")]

def test_disabled_dragon_alerts_return_nothing():
    g = GameSession(Settings(dragon_alerts_enabled=False))
    g.on_raw(raw(230)); assert g.on_raw(raw(241)) == []
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_session.py -v` → FAIL
- [ ] **Step 3: Implement `session.py`**
- [ ] **Step 4: Run the whole suite** `.venv\Scripts\python -m pytest -v` → all passed
- [ ] **Step 5: Commit** `feat: game session state and alert routing`

---

### Task 7: Overlay window, hotkeys, tray, app wiring

**Files:**
- Create: `src/lolhelper/overlay.py`, `src/lolhelper/hotkeys.py`, `src/lolhelper/tray.py`, `src/lolhelper/app.py`, `src/lolhelper/__main__.py`
- Test: `tests/test_overlay.py`, `tests/test_hotkeys.py`

**Interfaces:**
- Consumes: everything above
- Produces:
  - `overlay.AlertOverlay(QWidget)`:
    - `place_on(rect: Rect) -> None` sets the geometry to the rect.
    - `show_alert(alert: Alert, duration_ms: int) -> None`. A `"countdown"` alert replaces the text and lasts 1100 ms. A `"big"` alert lasts `duration_ms`.
    - `current_text -> str | None` is None when hidden.
    - Window flags: `FramelessWindowHint | WindowStaysOnTopHint | Tool | WindowTransparentForInput | WindowDoesNotAcceptFocus`. Attributes: `WA_TranslucentBackground`, `WA_ShowWithoutActivating`. After the first `show()` it calls `winutil.make_click_through(int(self.winId()))`.
    - Painting: the text is centered horizontally at 30 % of the height. Font height is 8 % of the rect height, bold. White fill with a 4 px black outline via `QPainterPath`. Countdown text is 1.3× size.
  - `hotkeys.parse_hotkey(s: str) -> tuple[int, int]`. It returns `(mods, vk)`. Supported tokens are `ctrl`, `alt`, `shift`, `win`, `a–z`, `0–9` and `f1–f24`, joined by `+` and case-insensitive. It raises `ValueError` otherwise. `MOD_NOREPEAT` is always ORed in.
  - `hotkeys.HotkeyManager(QAbstractNativeEventFilter)`. `register(spec: str, callback: Callable[[], None]) -> bool` returns False if the key is taken or invalid. `nativeEventFilter` dispatches `WM_HOTKEY (0x0312)` by id. `unregister_all()` cleans up.
  - `tray.build_tray(app, settings, cursor_lock, on_quit) -> QSystemTrayIcon`. Its menu has checkable "İmleç kilidi" and "Ejderha uyarıları" entries, then "Çıkış". `set_status(state: str)` sets the tooltip: `"LoL Helper – Oyun bekleniyor"` / `"– Aktif"` / `"– Bu mod desteklenmiyor"`. The icon is a generated 32×32 `QPixmap` (a gold circle), with no asset files.
  - `app.Poller(QThread)` with signal `raw = Signal(object)`. It calls `source.fetch()` every `poll_interval_s`.
  - `app.main(argv: list[str]) -> int`. CLI is `python -m lolhelper [--replay PATH] [--replay-speed 1.0]`. In replay mode the poller interval is divided by the speed. It wires:
    - DPI awareness, then QApplication with `setQuitOnLastWindowClosed(False)`, then settings, source, `GameSession`, `AlertOverlay`, `CursorLock(winutil, settings.cursor_lock_enabled)`, tray and hotkeys.
    - `Poller.raw` goes to `session.on_raw`, then `overlay.show_alert` for each alert, then `tray.set_status`.
    - On every raw, the overlay is placed on the LoL client rect when the window exists, else on the primary screen geometry.
    - A 100 ms `QTimer` drives `cursor_lock.tick`.
    - Hotkeys toggle the cursor lock and the dragon alerts, and the settings are saved on change.
    - On quit: `cursor_lock.release()`, `hotkeys.unregister_all()`, save the settings. Also `atexit` → `winutil.clip_cursor(None)`.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_hotkeys.py
def test_parse_hotkey():
    assert parse_hotkey("ctrl+alt+l") == (0x0002 | 0x0001 | 0x4000, ord("L"))
    assert parse_hotkey("F9") == (0x4000, 0x78)
    with pytest.raises(ValueError): parse_hotkey("ctrl+banana")

# tests/test_overlay.py  (pytest-qt; QT_QPA_PLATFORM=offscreen set in conftest.py)
def test_big_alert_shows_then_hides(qtbot):
    o = AlertOverlay(); qtbot.addWidget(o); o.place_on((0, 0, 800, 450))
    o.show_alert(Alert("EJDERHA 60 SN", "big"), 200)
    assert o.current_text == "EJDERHA 60 SN"
    qtbot.waitUntil(lambda: o.current_text is None, timeout=1000)

def test_countdown_replaces_text(qtbot):
    o = AlertOverlay(); qtbot.addWidget(o); o.place_on((0, 0, 800, 450))
    o.show_alert(Alert("EJDERHA 3", "countdown"), 2500)
    o.show_alert(Alert("EJDERHA 2", "countdown"), 2500)
    assert o.current_text == "EJDERHA 2"
```

`make_click_through` must not fail under the offscreen platform. Guard it with `if QGuiApplication.platformName() == "windows"`.

- [ ] **Step 2: Run** `.venv\Scripts\python -m pytest tests/test_hotkeys.py tests/test_overlay.py -v` → FAIL
- [ ] **Step 3: Implement** `overlay.py`, `hotkeys.py`, `tray.py`, `app.py`, `__main__.py`
- [ ] **Step 4: Run the whole suite** → all passed
- [ ] **Step 5: Replay smoke test.** Create `recordings/sample_first_dragon.jsonl` with a small script. It should hold lines from `raw(225)` to `raw(305)` in 1 s steps, built with the test helper. Then run `.venv\Scripts\python -m lolhelper --replay recordings/sample_first_dragon.jsonl --replay-speed 4`.
Expected: on the primary screen, "EJDERHA 60 SN", "30 SN" and "15 SN" appear, then the countdown 10…1, then "EJDERHA DOĞDU". Clicking through the text reaches the desktop behind it, and focus does not move. Then quit from the tray.
- [ ] **Step 6: Commit** `feat: overlay, tray, hotkeys and app wiring`

---

### Task 8: In-game verification (manual, with the user)

- [ ] **Step 1:** Set LoL to Borderless (Ayarlar → Görüntü → Pencere Modu: Kenarlıksız). Start a Practice Tool game. Run `.venv\Scripts\python -m lolhelper`.
- [ ] **Step 2:** The tray tooltip shows "Aktif" within about 2 s of the game loading.
- [ ] **Step 3:** The cursor cannot leave the game monitor. After Alt-Tab it moves freely, and after returning it is locked again. `ctrl+alt+l` toggles the lock.
- [ ] **Step 4:** In Practice Tool, fast-forward to about 4:00 (or wait). The 60/30/15 alerts and the countdown appear over the game. The game keeps receiving every click. There is no visible FPS drop: compare the in-game FPS counter (Ctrl+F) with the app on and off.
- [ ] **Step 5:** Kill the dragon. A new timer starts 5:00 later, and the 60-second alert arrives at the right time.
- [ ] **Step 6:** Record the session with `tools/record_game.py` (in parallel) and keep the file under `recordings/` for future regression tests. Commit only small trimmed samples, not full recordings.
- [ ] **Step 7:** Exit the game, then start a second game without restarting the app. Alerts reset correctly.
- [ ] **Step 8:** Write down any gaps (wrong timings or alert text, focus problems) as follow-up items before Plan 2 (minimap vision).

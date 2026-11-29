# Plan 2 — Minimap Vision + Enemy Jungler Tracking — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read the on-screen minimap several times a second and recognise champion icons. When the enemy jungler is visible, track it. When it disappears, draw on top of the real minimap its last-seen spot, a "X sn" counter and the area it could have reached since. Once that area covers too much of the map, show "BİLİNMİYOR".

**Architecture:**
- A `VisionWorker` thread captures only the calibrated minimap rectangle with `mss` (GDI, the same as a screenshot; it never touches the game process).
- It finds ring-bordered circles with OpenCV Hough and classifies each ring as red or blue.
- It identifies the champion by template-matching against that player's **skin-specific** minimap circle icon. The skin comes from the API's `skinID`; the icon comes from CommunityDragon, cached on disk.
- A pure `JunglerTracker` turns the sightings plus the game clock into a view state.
- A second click-through Qt window draws that state over the minimap.

**Tech Stack:** Plan 1's stack, plus numpy 2.5.5, opencv-python 5.1.0.95 and mss 10.2.0.

**Spec:** `docs/superpowers/specs/2026-11-29-lol-overlay-design.md`, §7.2 (calibration) and §7.3 (minimap tracking: detection + jungler). Laner miss alerts (also §7.3) use this plan's detector but belong to the lane plan.

**Builds on:** Plan 1 (branch `plan-1-foundation`). Work continues on branch `plan-2-minimap`, cut from `plan-1-foundation`.

**Spike evidence (2026-11-29, 8 real Practice Tool frames, 5120×1440, minimap ≈445 px):**
- The icon diameter is ≈38 px, with a ring 2–3 px wide. The ring is red for enemies and blue for allies.
- Hough plus ring hue plus `TM_CCORR_NORMED` against the circle icons, using a circular mask at 80 % of the radius, identified enemies with a best score of 0.83–0.99 and a margin of 0.07–0.17 over the second best.
- There was one constant false blue match at the bottom-left fountain corner. Overlapping icons score low; that is acceptable, because the tracker stays silent.

## Global Constraints

- Plan 1's constraints all still apply: never touch the game process, keep the overlay click-through and no-focus, Turkish UI, Summoner's Rift only, nothing hard-coded to 5120×1440, stay silent when unsure.
- Screen capture reads only the calibrated minimap rectangle, never the full screen. Frames are never saved or sent anywhere except by the explicit developer tool `tools/capture_minimap.py`.
- Network access is limited to two public CDNs: `raw.communitydragon.org` for the icons and `ddragon.leagueoflegends.com` for the version list. The User-Agent is `lolhelper`. No user data is ever placed in a URL.
- Vision runs at `vision_fps` (default 6, minimum 1, maximum 15). Detection time per frame must stay under 30 ms on the 445 px minimap.
- Settings additions:
  - `minimap_rect_bp: list[int] = []`. Basis points (0–10000) of the LoL client rect, in the order left, top, right, bottom. An empty list means not calibrated.
  - `vision_fps: float = 6.0`
  - `jungler_speed: float = 380.0` (game units per second)
  - `jungler_unknown_fraction: float = 0.5`
  - `minimap_tracking_enabled: bool = True`
  - `hotkey_calibrate: str = "ctrl+alt+m"`
- Map constants: `MAP_SIZE = 14870` game units. Fountains: `ORDER (400, 420)`, `CHAOS (14340, 14390)`. The minimap's y axis points down; the map's y axis points up.

## Review Focus

1. **Skins.** A player in a skin whose circle icon CommunityDragon lacks (`briar_circle_13.png` 404s) must fall back to `_circle_0`, then `_circle`. Test: Task 3 `test_falls_back_to_base_circle_when_skin_missing`.
2. **Champion internal names.** The match must use `rawChampionName`'s suffix (`MonkeyKing`, `FiddleSticks`), not the localized `championName`, and lowercase it for the CDN path. Test: Task 1 `test_champion_key_from_raw_name`.
3. **A single false detection** must not teleport the jungler marker. A sighting farther than the reach radius plus 1500 units from the last position needs a second consecutive confirming frame. Test: Task 5 `test_impossible_jump_needs_confirmation`.
4. **An uncalibrated minimap, or a client rect change** (resolution or window change) must never crash. The minimap overlay stays hidden, and the tray offers calibration. Test: Task 2 `test_from_bp_rejects_bad_lists`, plus Task 7 wiring.
5. **The CDN is unreachable.** There must be no crash and no tracking for that champion; a cached icon from an earlier run is used. Test: Task 3 `test_network_error_returns_none_and_is_retried_later`.

---

## File Structure

```
src/lolhelper/minimap/__init__.py
src/lolhelper/minimap/geometry.py   MinimapGeometry, bp conversions, map<->px, icon radius
src/lolhelper/minimap/icons.py      IconStore: skin circle icons from CommunityDragon, disk cache
src/lolhelper/minimap/detect.py     find_candidates(), IconMatcher, detect()
src/lolhelper/minimap/tracker.py    JunglerTracker, JunglerView
src/lolhelper/minimap/overlay.py    MinimapOverlay (Qt, click-through, draws JunglerView)
src/lolhelper/minimap/worker.py     VisionWorker (QThread + mss)
src/lolhelper/minimap/calibrate.py  CalibrationWindow (Qt, takes input while open)
tools/capture_minimap.py            dev tool: minimap crop + API snapshot pairs for fixtures
tests/fixtures/minimap/*.png        3 real minimap frames + labels.json (copied from samples/minimap)
tests/fixtures/icons/*.png          circle icons for the fixture champions (offline tests)
```

Modify: `snapshot.py` (Player.champion_key, skin_id), `config.py` (new fields), `session.py` (expose last snapshot), `app.py`, `tray.py`, `pyproject.toml`.

---

### Task 1: Dependencies + snapshot fields

**Files:** Modify `pyproject.toml`, `src/lolhelper/snapshot.py`. Test `tests/test_snapshot.py`.

**Interfaces — Produces:**
- `Player.champion_key: str`. This is the suffix of `rawChampionName` after the last `_` (for example `game_character_displayname_LeeSin` → `LeeSin`). If `rawChampionName` is missing, it is `championName` with non-alphanumeric characters removed.
- `Player.skin_id: int`. It comes from `skinID` and defaults to 0.
- `Player.position` maps `"NONE"` to `""`.
- `GameSnapshot.enemies_of(team: str) -> tuple[Player, ...]`, `GameSnapshot.jungler_of(team: str) -> Player | None`. The jungler is the first player of that team with `has_smite`.

- [ ] **Step 1:** Add `numpy==2.5.5`, `opencv-python==5.1.0.95` and `mss==10.2.0` to the pyproject dependencies, then `.venv\Scripts\python -m pip install -e .`
- [ ] **Step 2: Failing tests**
```python
def test_champion_key_from_raw_name(midgame):
    midgame["allPlayers"][0]["rawChampionName"] = "game_character_displayname_MonkeyKing"
    midgame["allPlayers"][0]["championName"] = "Wukong"
    assert parse_snapshot(midgame).players[0].champion_key == "MonkeyKing"

def test_champion_key_fallback_and_skin(midgame):
    p = midgame["allPlayers"][1]; p.pop("rawChampionName", None); p["championName"] = "Kai'Sa"; p["skinID"] = 7
    s = parse_snapshot(midgame).players[1]
    assert s.champion_key == "KaiSa" and s.skin_id == 7

def test_position_none_is_empty(midgame):
    midgame["allPlayers"][0]["position"] = "NONE"
    assert parse_snapshot(midgame).players[0].position == ""

def test_jungler_and_enemies(midgame):
    s = parse_snapshot(midgame)
    assert s.jungler_of("CHAOS").champion == "Graves"
    assert {p.champion for p in s.enemies_of("ORDER")} == {"Graves", "Zed"}
```
- [ ] **Step 3:** Run `.venv\Scripts\python -m pytest tests/test_snapshot.py -q` → 4 new tests FAIL. **Step 4:** Implement. **Step 5:** Run → all pass. **Step 6:** Commit `feat: champion keys, skins and team helpers in snapshots`.

---

### Task 2: Settings + minimap geometry

**Files:** Modify `src/lolhelper/config.py`. Create `src/lolhelper/minimap/__init__.py` and `src/lolhelper/minimap/geometry.py`. Test `tests/test_minimap_geometry.py` and `tests/test_config.py`.

**Interfaces — Produces:**
- New `Settings` fields with the defaults from Global Constraints. `_MINIMUMS`: `minimap_rect_bp: 0`, `vision_fps: 1`, `jungler_speed: 100`, `jungler_unknown_fraction: 0.05`. Add a `_MAXIMUMS` dict checked the same way: `vision_fps: 15`, `minimap_rect_bp: 10000`, `jungler_unknown_fraction: 1.0`.
- In `geometry.py`, `MAP_SIZE = 14870`, `ICON_RADIUS_FRACTION = 19 / 445`, and `FOUNTAIN = {"ORDER": (400, 420), "CHAOS": (14340, 14390)}`.
- `@dataclass(frozen=True) class MinimapGeometry`: `rect: Rect` (screen px)
  - `size -> int` (the min of width and height)
  - `icon_radius -> int` (`max(6, round(size * ICON_RADIUS_FRACTION))`)
  - `px_to_map(x: float, y: float) -> tuple[float, float]`, where x and y are relative to the rect's top-left
  - `map_to_px(mx: float, my: float) -> tuple[float, float]`
  - `units_to_px(d: float) -> float`
- `geometry_from_bp(client: Rect, bp: list[int]) -> MinimapGeometry | None`. It returns None unless `bp` has 4 ints with `0 <= l < r <= 10000` and `0 <= t < b <= 10000`, and the resulting rect is at least 80 px on each side.
- `bp_from_rect(client: Rect, rect: Rect) -> list[int]`

- [ ] **Step 1: Failing tests**
```python
def test_px_map_roundtrip_and_axes():
    g = MinimapGeometry((4660, 980, 5105, 1425))           # 445 px
    assert g.px_to_map(0, 445) == (0.0, 0.0)               # bottom-left = map origin
    assert g.px_to_map(445, 0) == pytest.approx((14870, 14870))
    assert g.map_to_px(*g.px_to_map(100, 200)) == pytest.approx((100, 200))
    assert g.icon_radius == 19

def test_bp_roundtrip():
    client = (0, 0, 5120, 1440)
    bp = bp_from_rect(client, (4660, 980, 5105, 1425))
    assert geometry_from_bp(client, bp).rect == pytest.approx((4660, 980, 5105, 1425), abs=1)

def test_from_bp_rejects_bad_lists():
    c = (0, 0, 1920, 1080)
    for bp in ([], [1, 2, 3], [5000, 0, 4000, 100], [0, 0, 10, 10], [0, 0, 20000, 5000]):
        assert geometry_from_bp(c, bp) is None

def test_new_settings_ranges(tmp_path):     # in test_config.py
    p = tmp_path / "settings.json"
    p.write_text('{"vision_fps": 60, "minimap_rect_bp": [1, 2, 3, 99999], "jungler_unknown_fraction": 2}', encoding="utf-8")
    s = load_settings(p)
    assert s.vision_fps == 6.0 and s.minimap_rect_bp == [] and s.jungler_unknown_fraction == 0.5
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run the whole suite → pass. **Step 5:** Commit `feat: minimap geometry and vision settings`.

---

### Task 3: Skin circle icons

**Files:** Create `src/lolhelper/minimap/icons.py`. Test `tests/test_icons.py`.

**Interfaces — Produces:**
- `CDN = "https://raw.communitydragon.org/latest/game/assets/characters/{key}/hud/{name}"`
- `class IconStore(cache_dir: Path, fetch: Callable[[str], bytes | None] = http_fetch)`
  - `icon(champion_key: str, skin_id: int) -> np.ndarray | None`. It returns a BGR image (alpha dropped). The candidate names, in order, are `{k}_circle_{skin}.png`, `{k}_circle_0.png`, `{k}_circle.png`, with `k = champion_key.lower()`. A cached file on disk wins over the network. A 404 is cached as a miss marker file `<name>.miss`; the next candidate is still tried.
  - Network errors (`fetch` returns None) are **not** cached, so a later call retries.
- `http_fetch(url: str) -> bytes | None`. It uses `requests.get(url, timeout=5, headers={"User-Agent": "lolhelper"})`. A 200 response returns the content, a 404 returns `b""` (miss), and anything else or an exception returns None (error).
- The cache dir is `settings_path().parent / "cache" / "icons"`. Add `cache/` to `.gitignore`.

- [ ] **Step 1: Failing tests.** `fake_fetch` serves a dict of url to bytes: a missing url returns `b""`, and the special value `None` simulates a network error. Use a real 8×8 PNG made with `cv2.imencode`.
```python
def test_skin_icon_preferred(tmp_path): ...            # ahri_circle_7.png served → returned, shape (8,8,3)
def test_falls_back_to_base_circle_when_skin_missing(tmp_path): ...   # briar_circle_13 missing, briar_circle_0 served
def test_cached_on_disk_second_call_no_fetch(tmp_path): ...           # fetch called once across two icon() calls
def test_network_error_returns_none_and_is_retried_later(tmp_path): ... # first fetch None → None; then served → array
def test_all_missing_returns_none(tmp_path): ...
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: skin circle icon store`.

---

### Task 4: Detection on real minimap frames

**Files:** Create `src/lolhelper/minimap/detect.py`, `tests/fixtures/minimap/` and `tests/fixtures/icons/`. Test `tests/test_detect.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class Candidate`: `x: int`, `y: int` (px in the minimap image), `ring: str` (`"red"` | `"blue"`)
- `find_candidates(img: np.ndarray, radius: int) -> list[Candidate]`. It uses Hough circles with radius `radius±3`, `minDist = 0.8*radius`, on a median-blurred grey image. The ring hue is sampled on the annulus `[radius-3, radius+1]`. Saturated pixels count when `S>110` and `V>110`. A ring is `red` when more than 30 % of the pixels have hue <10 or >170. It is `blue` when more than 30 % have hue in 90–125. Otherwise the circle is dropped.
- `class IconMatcher(templates: dict[str, np.ndarray], radius: int)`. The keys are `champion_key`. Each template is center-cropped to 80 % of the icon (dropping the icon's own border) and resized to the inner disc of `2*int(radius*0.8)`.
  - `identify(img, cand) -> tuple[str, float] | None`. It uses masked `TM_CCORR_NORMED`. It returns the best match only if `score >= MIN_SCORE (0.85)` and `score - second >= MIN_MARGIN (0.05)`. With a single template, the margin check is skipped.
- `@dataclass(frozen=True) class Sighting`: `champion_key: str`, `team: str`, `map_xy: tuple[float, float]`, `score: float`
- `detect(img, geom: MinimapGeometry, enemy_team: str, enemy_templates: dict, ally_templates: dict) -> list[Sighting]`. Red rings are matched against the enemy templates and blue against the ally templates. At most one sighting per champion per frame is kept: the highest score wins.

**Fixtures:**
- Copy `samples/minimap/mm_185450_2.png`, `mm_185455_4.png` and `mm_185502_7.png` into `tests/fixtures/minimap/`.
- Copy the circle icons cached by the spike into `tests/fixtures/icons/`, for: urgot, shen, kayle, briar, swain, corki, sona, karthus, varus and sion.
- Write `labels.json`. It holds, per file, the minimap rect inside the 500×500 crop (measure the inner map square once by eye on a 4× zoom; the spike frames had the map at about (40,40)–(485,485)), and the enemy icons that are actually visible as `{"Sion": [x, y], "Sona": [x, y]}`. Before writing, verify every label by eye on a 4× zoom crop around the spike's reported position.

- [ ] **Step 1: Failing tests**
```python
@pytest.mark.parametrize("name", LABELLED)               # the 3 fixture frames
def test_finds_every_labelled_enemy(name):
    sightings = detect_fixture(name)                      # helper: loads frame, labels, icon templates
    found = {s.champion_key: s for s in sightings if s.team == "CHAOS"}
    for champ, (x, y) in labels[name]["enemies"].items():
        assert champ in found
        px = geom.map_to_px(*found[champ].map_xy)
        assert abs(px[0] - x) <= 6 and abs(px[1] - y) <= 6

@pytest.mark.parametrize("name", LABELLED)
def test_no_unlabelled_enemy_reported(name):
    assert {s.champion_key for s in detect_fixture(name) if s.team == "CHAOS"} <= set(labels[name]["enemies"])

def test_detection_is_fast_enough():
    img = load_frame(LABELLED[0]); t = time.perf_counter()
    for _ in range(10): detect_fixture_img(img)
    assert (time.perf_counter() - t) / 10 < 0.030

def test_ring_colour_on_synthetic_icons():
    # draw a 19 px circle with a red 3 px ring and another with a blue ring on a dark-olive background
    assert {c.ring for c in find_candidates(img, 19)} == {"red", "blue"}
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. Port the spike's logic, which is in this plan's Spike evidence, and tune only the constants listed above if a labelled frame fails. Record any change in the ledger. **Step 4:** Run → pass. **Step 5:** Commit `feat: minimap icon detection`.

---

### Task 5: Jungler tracker

**Files:** Create `src/lolhelper/minimap/tracker.py`. Test `tests/test_tracker.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class JunglerView`: `status: str` (`"never"` | `"visible"` | `"seen"` | `"unknown"` | `"dead"`), `champion_key: str`, `pos: tuple[float, float] | None` (map units), `seconds_ago: float`, `reach: float` (map units)
- `class JunglerTracker(speed: float, unknown_fraction: float)`:
  - `reset(champion_key: str | None, team: str | None) -> None`
  - `observe(game_time: float, sightings: list[Sighting]) -> None`
  - `set_dead(game_time: float, dead: bool) -> None`
  - `view(game_time: float) -> JunglerView`
- Rules (spec §7.3):
  - A sighting of the jungler sets `pos` and `last_time` → `"visible"` while sightings keep arriving within 0.6 s.
  - When there is no sighting for more than 0.6 s → `"seen"`, with `seconds_ago = now - last_time` and `reach = speed * seconds_ago`.
  - **Unknown:** when `π·reach² / MAP_SIZE² > unknown_fraction` → `"unknown"`.
  - **Impossible jump:** a sighting farther than `reach + 1500` from `pos` is held as pending. It is accepted only if the next observe call (within 1 s) has a sighting within 1500 of it. Otherwise it is dropped.
  - **Death:** `set_dead(t, True)` → `"dead"`. When it flips back to False at time t → `pos = FOUNTAIN[team]`, `last_time = t`, `"seen"`.
  - Before the first sighting → `"never"`.

- [ ] **Step 1: Failing tests**
```python
def test_never_then_visible_then_seen(): ...           # view(5).status=="never"; observe(10,[s(3000,3000)]) → visible; view(13) → seen, seconds_ago 3, reach 1140
def test_becomes_unknown_after_half_map():             # 380 u/s: π r² / 14870² > .5 at ~15.6 s
    t = tracker(); t.observe(100, [s(7000, 7000)])
    assert t.view(115).status == "seen" and t.view(116.5).status == "unknown"
def test_impossible_jump_needs_confirmation(): ...     # pos (2000,2000) at t=100; at 100.5 sighting at (13000,13000) → still (2000,2000); at 101 again near (13000,13000) → accepted
def test_single_outlier_is_dropped(): ...              # outlier at 100.5, normal sighting at 101 near (2100,2000) → pos stays near 2000
def test_dead_then_respawn_at_fountain(): ...          # CHAOS jungler: set_dead(200,True) → dead; set_dead(230,False) → pos FOUNTAIN["CHAOS"], seen
def test_other_champions_ignored(): ...
def test_reset_clears_state(): ...
```
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: enemy jungler tracker`.

---

### Task 6: Minimap overlay window

**Files:** Create `src/lolhelper/minimap/overlay.py`. Test `tests/test_minimap_overlay.py`.

**Interfaces — Produces:** `class MinimapOverlay(QWidget)`. It uses the same window flags, attributes and `make_click_through` as Plan 1's `AlertOverlay`; reuse a shared helper `overlay.apply_overlay_window_flags(widget)`, extracted from `AlertOverlay`.
- `set_geometry(geom: MinimapGeometry | None) -> None`. None hides the window.
- `set_view(view: JunglerView | None) -> None`, plus `current_view` for tests.
- Painting, everything in minimap px via `geom.map_to_px`:
  - `"seen"`: a red translucent filled circle of radius `units_to_px(reach)` (alpha 50) with a red 2 px edge, a hollow red ring at `pos` with radius `icon_radius`, and the text `f"{int(seconds_ago)} sn"` above it (bold, outlined like the alerts, pixel size `icon_radius`).
  - `"visible"` and `"never"`: nothing drawn (the real icon is on the map).
  - `"unknown"`: the text `"JUNGLER ?"` at the top-center of the minimap.
  - `"dead"`: `"JUNGLER ÖLÜ"` at the top-center.

- [ ] **Step 1: Failing tests (pytest-qt)**: `test_hidden_without_geometry`, `test_seen_view_draws_red_pixels_inside_reach` (render to a QImage and check a pixel at pos has red > blue), `test_unknown_draws_text_not_circle` (pixel at pos stays transparent), `test_geometry_matches_minimap_rect`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: minimap overlay for jungler state`.

---

### Task 7: Vision worker, calibration, wiring

**Files:** Create `src/lolhelper/minimap/worker.py`, `src/lolhelper/minimap/calibrate.py` and `tools/capture_minimap.py`. Modify `session.py`, `app.py` and `tray.py`. Tests: `tests/test_worker.py`, `tests/test_session.py`.

**Interfaces — Produces:**
- `GameSession.snapshot: GameSnapshot | None` (the last supported snapshot), and `GameSession.game_clock(now_monotonic: float) -> float | None`. The clock is the last `game_time` plus the wall seconds elapsed since that snapshot, capped at +2 s.
- `class VisionWorker(QThread)` with signal `sightings = Signal(float, list)`; the float is the monotonic capture time.
  - `configure(geom: MinimapGeometry | None, enemy_team: str | None, enemy_templates: dict, ally_templates: dict) -> None`. This is thread-safe: it swaps under a lock.
  - `set_fps(fps: float)` and `stop()`.
  - `run()` grabs `geom.rect` with `mss.mss().grab({"left", "top", "width", "height"})`, converts BGRA→BGR, calls `detect` and emits. It idles, without grabbing, while `geom` is None or the templates are empty.
  - It takes `grab: Callable[[Rect], np.ndarray]` for tests.
- `class CalibrationWindow(QWidget)`. It is a frameless, top-most window covering the LoL client rect, with a translucent dark background. It **does** accept input while open; the only exception to the click-through rule is that it is opened by the user.
  - It shows the current or default rectangle (the default is `DEFAULT_MINIMAP_BP = [9102, 6806, 9971, 9896]`, measured on 5120×1440).
  - The user drags a new square with the mouse; holding Shift keeps it square.
  - Enter or a double-click emits `saved(list[int])` (bp); Esc emits `cancelled`.
  - On-screen help text: `"Minimapin harita alanını kenarlarına tam oturacak şekilde seç · Enter: kaydet · Esc: iptal"`.
- Tray: add the entries "Minimap kalibrasyonu" and "Jungler takibi" (checkable). The `ctrl+alt+m` hotkey opens calibration.
- Wiring in `app.py`:
  - **New game:** when `session.snapshot` changes to a game whose player set differs from the last one, load the icons for all 10 players via `IconStore`. This runs in a plain `threading.Thread`, so a slow CDN never blocks the GUI. Then call `worker.configure(...)` and `tracker.reset(jungler.champion_key, enemy_team)`.
  - **Every raw:** recompute the geometry from `settings.minimap_rect_bp` and the LoL client rect, then apply it to both the worker and the `MinimapOverlay`. Call `tracker.set_dead(...)` from the enemy jungler's `is_dead`. If the game is active, `minimap_rect_bp` is empty and calibration has not yet been offered this run, show a tray message: "Minimap ayarlı değil — Ctrl+Alt+M ile kalibre et".
  - **On sightings:** `tracker.observe(session.game_clock(t), sightings)`.
  - **A 200 ms QTimer:** `minimap_overlay.set_view(tracker.view(clock))` when tracking is enabled and the session is active; otherwise None.
- `tools/capture_minimap.py`: `python tools/capture_minimap.py [--every 3] [--count 40]`. It writes `samples/minimap/<ts>.png` (the calibrated rect only) and `<ts>.json` (the API response) in pairs, for new fixtures.

- [ ] **Step 1: Failing tests**:
  - `test_game_clock_advances_and_caps`
  - `test_worker_idles_without_geometry` (the fake grab is never called)
  - `test_worker_emits_detect_results` (a fake grab returns the fixture frame; one emission includes Sion)
  - `test_configure_is_applied_between_frames`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run the full suite → pass. Replay smoke from Plan 1 still logs the same alerts.
- [ ] **Step 5:** Smoke test. Calibrate on the live client with `ctrl+alt+m`, then run `tools/capture_minimap.py --count 2`. The saved PNGs show only the minimap, edge to edge.
- [ ] **Step 6:** Commit `feat: vision worker, calibration and jungler overlay wiring`.

---

### Task 8: In-game verification (manual, with the user)

- [ ] Practice Tool with bots, Borderless. Calibrate once (`ctrl+alt+m`).
- [ ] When the enemy jungler appears on the minimap, nothing extra is drawn (the real icon is there). When it walks into fog, a red ring stays at its last spot with "N sn" counting up, and a red circle grows around it. After about 15 s, "JUNGLER ?" appears.
- [ ] Kill the enemy jungler: "JUNGLER ÖLÜ" shows. After respawn, the circle starts from their fountain.
- [ ] FPS with tracking on vs off (Ctrl+F). Uses 6 fps vision; if FPS drops, lower `vision_fps` and record the value.
- [ ] Clicking on the minimap still moves the camera, and the overlay never takes focus.
- [ ] Record about 40 frame pairs with `tools/capture_minimap.py` and keep them for new fixtures: other skins, overlapping icons, a red-side game.

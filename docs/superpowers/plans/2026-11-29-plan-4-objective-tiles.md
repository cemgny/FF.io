# Plan 4 — Objective Cooldown Tiles — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show two square tiles next to the in-game ability bar that look like ability icons, with a LoL-style cooldown sweep and the remaining time in the middle:
- **Tile 1** is the Dragon, or Elder after a soul.
- **Tile 2** cycles through **Voidgrubs → Rift Herald → Baron** as the game moves on.

When an objective is up, its tile is bright and shows "UP".

**User request (2026-11-29, with screenshot of the ability bar):** "There should also be a cooldown timer here: two extra skill-like squares for dragon and the bugs. When the bugs are gone, replace with Baron etc."

**Architecture:**
- A pure `objectives.py` turns a `GameSnapshot` (game time + events) into `ObjectiveState`s. It reuses `compute_dragon_state()` for tile 1.
- `ObjectiveTiles` is a click-through overlay window (`OverlayWindow`) that draws the two tiles with icons fetched from CommunityDragon through the existing `ImageStore`.
- The position is stored in settings and can be adjusted through a tray "Move objective timers" mode. Only in that mode does the window accept the mouse, so the user can drag it.

**Timings (Season 16 / patch 26.x, from secondary guides; configurable in settings, verified in Task 4):**
- Dragon: first spawn 5:00, respawn 5:00. Elder: 6:00 after a soul, and after each Elder kill (already in `dragon.py`).
- Voidgrubs: a single camp of 3, spawning at 8:00 and leaving at 14:45.
- Rift Herald: spawns at 15:00, leaves at 19:45, never respawns.
- Baron: first spawn 20:00, respawn 6:00 after a `BaronKill`.
- Atakhan was removed in 26.1 and is not shown.

**Events:**
- `DragonKill`, `HeraldKill` and `BaronKill` are known Live Client events.
- A grub kill event name is unverified. Any event whose name contains `Horde` or `Grub` counts as a grub kill, and the grubs are gone after 3 such kills. Otherwise the clock decides.

**Icons (CommunityDragon, `…/latest/game/assets/ux/announcements/`):**
- `dragon_circle.png`, plus `dragon_circle_{air,chemtech,earth,fire,hextech,water}.png` for the next dragon's element when known
- `sru_voidgrub_circle.png`
- `sruriftherald_circle.png`
- `baron_circle.png`
- Elder: `…/ux/minimap/icons/dragon_elder.png`

## Global Constraints

- Plans 1–3 constraints still hold. The overlay is click-through and excluded from capture, except in move mode. It never touches the game process.
- English UI.
- The tiles are drawn only while a supported game is active **and** LoL is the foreground window (same rule as the minimap overlay).
- Tile size defaults to `objective_tile_px = 44`, roughly an ability icon at 1440p. Position is `objective_tiles_bp: list[int] = []` (left, top, in basis points of the client rect). When it is empty, the default is `[5480, 8960]`, just right of centre above the ability bar.
- Cooldown text: `m:ss` above 60 s, otherwise whole seconds. "UP" when the objective is alive. "?" when the state is uncertain (for example an uncertain soul from `compute_dragon_state` returning None).

## Review Focus

1. **Grubs at 14:45:** the second tile must switch to Herald even with no grub kill event. Test: `test_grubs_leave_at_1445_then_herald`.
2. **Herald taken before 19:45:** the tile shows the Baron countdown, and must never show Herald again. Test: `test_herald_kill_switches_to_baron`.
3. **Baron respawn:** a `BaronKill` at 26:10 means the next Baron is at 32:10. Test: `test_baron_respawn_after_kill`.
4. **App started mid-game (at 23:00, no events):** Baron is shown as "UP", not a countdown from 20:00. Test: `test_mid_game_start_baron_up`.
5. **Move mode:** the tiles take mouse input only while move mode is on, and the new position is saved as basis points. Test: `test_move_mode_drag_saves_bp`.

---

### Task 1: Objective timeline (pure)

**Files:** Create `src/lolhelper/objectives.py`. Test `tests/test_objectives.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class ObjectiveState`:
  - `kind: str`: one of `"dragon"`, `"elder"`, `"grubs"`, `"herald"`, `"baron"`
  - `status: str`: `"cooldown"` | `"up"` | `"unknown"`
  - `remaining: float` (seconds; 0 when up)
  - `total: float` (cooldown length, for the sweep)
  - `element: str` (dragon element if known, else "")
- `objective_tiles(snap: GameSnapshot, s: Settings) -> tuple[ObjectiveState, ObjectiveState]`
- `format_remaining(seconds: float) -> str`, for example `"1:23"`, `"45"` and `"UP"`.
- New settings, with their defaults: `grubs_spawn_s=480`, `grubs_leave_s=885`, `herald_spawn_s=900`, `herald_leave_s=1185`, `baron_spawn_s=1200`, `baron_respawn_s=360`, `objective_tiles_enabled=True`, `objective_tiles_bp=[]`, `objective_tile_px=44`.

- [ ] Step 1: Write failing tests (use `tests/helpers.raw`, extended with `extra_events=[{"EventName": "BaronKill", "EventTime": 1570.0}]`):
  - `test_dragon_tile_counts_down_then_up`
  - `test_elder_after_soul`
  - `test_grubs_before_8_then_up`
  - `test_grubs_leave_at_1445_then_herald`
  - `test_three_grub_events_end_grubs_early`
  - `test_herald_kill_switches_to_baron`
  - `test_baron_respawn_after_kill`
  - `test_mid_game_start_baron_up`
  - `test_format_remaining`
- [ ] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → pass. Step 5: Commit `feat: objective timeline (dragon, grubs, herald, baron)`.

### Task 2: Tile overlay (drawing + move mode)

**Files:** Create `src/lolhelper/objective_tiles.py`. Test `tests/test_objective_tiles.py`.

**Interfaces — Produces:** `class ObjectiveTiles(OverlayWindow)`
- `set_states(states: tuple[ObjectiveState, ObjectiveState] | None, icons: dict[str, Path | None])`
- `place(client: Rect, bp: list[int], tile_px: int)`
- `set_move_mode(on: bool)`. On turns off `WindowTransparentForInput` and the WS_EX_TRANSPARENT style, and shows a dashed gold frame with the hint "Drag · click tray again to lock". Off restores click-through and emits `moved(list[int])` with the new bp.

Drawing, per tile:
- A rounded square with a dark background and a 1.5 px gold-dark border.
- The icon fills the tile.
- On cooldown: a dark 60 % pie sweep over the remaining fraction (clockwise from 12 o'clock, like LoL), with white bold seconds text centred and outlined.
- When up: the full-brightness icon, a gold border, and a small "UP" at the bottom.
- When unknown: a dimmed icon and "?".
- The gap between the two tiles is 6 px.

- [ ] Step 1: Write failing tests (pytest-qt, render to a QImage):
  - `test_cooldown_tile_is_darker_than_up_tile`
  - `test_remaining_text_drawn` (via a `last_texts` debug attribute)
  - `test_hidden_without_states`
  - `test_move_mode_drag_saves_bp`
  - `test_place_uses_default_bp_when_empty`
- [ ] Step 2: Run → FAIL. Step 3: Implement. Step 4: Run → pass. Step 5: Commit `feat: objective cooldown tiles overlay`.

### Task 3: Wiring

**Files:** Modify `app.py` and `tray.py`. Test `tests/test_objectives.py` (+1 integration-ish test with a fake overlay).

The 0.5 s poll and a 250 ms timer update `objective_tiles(session.snapshot extrapolated by game_clock)`. Icons are prefetched once at start in a background thread. Two tray entries are added: "Objective timers" (checkable) and "Move objective timers" (checkable; turning it off saves the position). Tiles are hidden unless the game is active, tiles are enabled, and LoL is in front.

- [ ] Tests, implementation, full suite, replay smoke with `recordings/sample_first_dragon.jsonl` (the dragon tile counts down 1:15 → UP). Commit `feat: objective tiles wiring`.

### Task 4: In-game verification (with the user)

- [ ] **Check:** In Practice Tool, the tiles sit next to the ability bar. Drag them once in move mode if needed.
- [ ] **Check:** The dragon tile counts down to 5:00 and shows UP. Killing the dragon starts a 5:00 cooldown.
- [ ] **Check:** At 8:00 the grubs tile shows UP. After 14:45 it shows Herald, and after Herald, Baron.
- [ ] **Data:** Record one real game with `tools/record_game.py` and check which event names appear for grubs, Herald and Baron. Adjust the matching if needed.

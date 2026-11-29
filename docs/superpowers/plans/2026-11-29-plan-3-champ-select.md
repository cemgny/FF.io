# Plan 3 — Champion Select Assistant — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** During champion select, a small panel beside the League Client:
- Before you pick, it shows the best counter picks against the likely enemy laner for your position.
- Once you hover or lock a champion, it shows the highest win-rate runes, summoner spells and item build for that champion and position.
- **One click** loads the runes into your dedicated rune page, sets your spells (Flash stays on its key) and writes a LoL Helper item set.

**Architecture:**
- An `LcuWorker` thread polls the League Client's local API (LCU, found through its lockfile) and emits the champion-select session.
- A `StatsService` fetches op.gg's per-champion JSON (runes, spells, items, counters, lane distribution) and caches it per patch. It also holds Riot Data Dragon static data (Turkish champion, item and rune names).
- Pure functions turn the session plus stats into a `ChampSelectView`.
- `ChampSelectPanel`, a clickable Qt tool window, renders that view.
- `importer.py` performs the three client writes only when the user clicks.

**Tech Stack:** As before, plus psutil 7.2.2 (to find the client's install folder from its running process).

**Spec:** `docs/superpowers/specs/2026-11-29-lol-overlay-design.md`, §7.11 (champion select assistant) and §7.5 (meta build data source). The **in-game** rule-based build panel (§7.5, updating against enemy items) is Plan 4. It reuses this plan's `StatsService` and static data.

**Builds on:** Plan 2 (branch `plan-2-minimap`). Work happens on branch `plan-3-champ-select`, cut from `plan-2-minimap`.

**Recon (2026-11-29, live on the user's PC):**
- **Client:** The client runs at `F:\Riot Games\League of Legends\LeagueClientUx.exe`, with the lockfile in the same folder (`name:pid:port:password:https`).
- **LCU:** It answers on `https://127.0.0.1:<port>` with basic auth `riot:<password>`.
- **Rune pages:** The user has 3 custom rune pages, all editable, and `inventory.canAddCustomPage == false`, so the page limit is reached. Region is TR.
- **op.gg:** `GET https://lol-api-champion.op.gg/api/global/champions/ranked/{championId}/{POSITION}?tier=emerald_plus` returns 200 JSON `data` with these keys:
  - `summary.positions[]`
  - `summoner_spells[{ids, win, play, pick_rate}]`
  - `runes[{primary_page_id, primary_rune_ids[4], secondary_page_id, secondary_rune_ids[2], stat_mod_ids[3], play, win, pick_rate}]`
  - `starter_items`, `core_items`, `boots`, `last_items` (each `[{ids, play, win, pick_rate}]`)
  - `skills[{order[15], …}]`
  - `counters[{champion_id, play, win}]`
- **Counter direction:** `counters[].win` is the **requested champion's** wins against `champion_id`. Lee vs J4 is 5360/10954, and J4 vs Lee is 5594/10954.
- **Lane distribution:** `GET …/api/global/champions/ranked?tier=emerald_plus` lists all 173 champions, each with `positions[{name, stats:{role_rate, …}}]`.
- **Data Dragon:** the version list's first entry is `16.23.1`. `…/cdn/16.23.1/data/tr_TR/{champion,item,runesReforged}.json` are reachable, and `champion.json` maps `key` (numeric id string) to `id` (`LeeSin`) and `name`.

## Global Constraints

- Everything in Plans 1–2 still holds. Never touch the game process.
- The LCU talks to the **client**, not the game. It is used only for reading the champion-select session and rune pages, and for the three writes below.
- **Nothing is written to the client without a user click.** The app never picks, bans, locks or changes anything on its own.
- **Rune page:** The app writes **only** to the one page the user dedicated: `settings.rune_page_id`, chosen once in the panel. When writing, it renames that page to `LoL Helper`. If the page no longer exists, the panel asks again. Other pages are never modified or deleted.
- **Summoner spells:** Flash (id 4) stays on the slot (D/F) the user currently has it on. If the user has no Flash, the order from op.gg is used.
- **Item sets:** Only sets whose `uid` starts with `lolhelper-` are added or replaced. All other item sets are sent back unchanged.
- **Build choice:** Among options with `pick_rate >= 0.05`, the highest win rate (`win/play`) wins. If none qualifies, the most played option is used.
- **Counters:** Only champions with at least `max(150, 2% of the enemy's total counter games)` games against the enemy are considered. They are ranked by the enemy's win rate against them, ascending, and the top 5 are shown.
- **Network:** Only `lol-api-champion.op.gg`, `ddragon.leagueoflegends.com`, `raw.communitydragon.org` (stat-shard and objective icons, added with the icon UI) and the local LCU are contacted. The User-Agent for op.gg/ddragon is `lolhelper`. No user data goes into any URL; region is a fixed `global` and tier comes from settings.
- **Caching:** op.gg responses are cached in `cache/stats/<ddragon-version>/` and refreshed after 6 h. Data Dragon files are cached in `cache/ddragon/<version>/`. When offline, the last cache is used and the panel says `(eski veri)`.
- **New settings:**
  - `rune_page_id: int = 0` (0 means unset)
  - `stats_tier: str = "emerald_plus"`
  - `champ_select_enabled: bool = True`
  - `league_dir: str = ""` (auto-detected when empty)
- UI text is Turkish, and champion, item and rune names come from Data Dragon `tr_TR`.

## Review Focus

1. **The rune page limit is full and the dedicated page was deleted in the client.** The app must never delete or overwrite another page. It must show the chooser again. Test: Task 5 `test_missing_dedicated_page_asks_again_and_writes_nothing`.
2. **Blind pick or a custom game with no `assignedPosition`.** The position must fall back to the champion's main role from the op.gg list; it must never be empty or crash. Test: Task 4 `test_position_falls_back_to_main_role`.
3. **The enemy has not picked yet, or picks champions with no matchup data against us.** The panel shows `Karşı laner henüz seçmedi`, or no counters, and never raises. Test: Task 3 `test_counters_empty_when_no_enemy_laner`.
4. **The client restarts during the session** (the lockfile port and password change) **or the client is closed.** The worker re-reads the lockfile on auth or connection failure and never spins hot. Test: Task 2 `test_rereads_lockfile_after_failure`.
5. **op.gg changes its JSON shape or blocks us** (403/HTML). There is no crash. The last cache or `veri yok` is shown, and the import button is disabled when no build exists. Test: Task 3 `test_bad_payload_is_treated_as_no_data`.

---

## File Structure

```
src/lolhelper/champselect/__init__.py
src/lolhelper/champselect/ddragon.py    StaticData: version, champions, items, runes (tr_TR), disk cache
src/lolhelper/champselect/stats.py      StatsService (op.gg), pick_best(), counters_against(), main_position()
src/lolhelper/champselect/lcu.py        find_lockfile(), LcuClient (get/put/post/patch/delete), LcuWorker (QThread)
src/lolhelper/champselect/session.py    parse_session() -> ChampSelectState; build_view() -> ChampSelectView
src/lolhelper/champselect/importer.py   import_runes(), import_spells(), import_item_set()
src/lolhelper/champselect/panel.py      ChampSelectPanel (Qt) + rune page chooser
src/lolhelper/champselect/controller.py ChampSelectController (glue, background fetches, click handlers)
tests/fixtures/opgg/leesin_jungle.json, jarvan_jungle.json, list.json (trimmed to the champions used)
tests/fixtures/ddragon/champion.json, item.json, runesReforged.json (trimmed)
tests/fixtures/lcu/session_pick.json, session_blind.json, pages.json, itemsets.json
```

Modify: `config.py` (new fields), `app.py`, `tray.py` ("Şampiyon seçimi" toggle), `winutil.py` (`find_client_window()`), `pyproject.toml` (psutil).

---

### Task 1: Static data (Data Dragon)

**Files:** Create `champselect/__init__.py`, `champselect/ddragon.py`, the `tests/fixtures/ddragon/*` trimmed files (Lee Sin, Jarvan IV, Zed, Ahri, Graves, Kindred, Nidalee; items 1101, 1102, 2003, 3047, 3071, 6333, 6692; full runesReforged). Test `tests/test_ddragon.py`.

**Interfaces — Produces:**
- `class StaticData(cache_dir: Path, fetch: Callable[[str], bytes | None] = http_fetch_json)`
  - `load() -> bool`. It reads `api/versions.json[0]` (falling back to the newest cached version when offline), then the three tr_TR files. It returns False if nothing is available.
  - `version: str`
  - `champion(id: int) -> Champion | None`, where `Champion(id: int, key: str, name: str)`
  - `champion_name(id) -> str` (falls back to `f"#{id}"`)
  - `item_name(id: int) -> str`
  - `rune_name(id: int) -> str` (covers both styles and perks)
  - `stat_shard_name(id: int) -> str`. Use a fixed Turkish map for 5001/5005/5007/5008/5010/5011/5013 (stat shards are not in runesReforged).
- The cache layout is `cache/ddragon/<version>/<file>`, written atomically.
- `champselect/__init__.py` re-exports nothing.

- [ ] **Step 1: Failing tests:**
  - `test_loads_from_fixtures_and_maps_ids`: 64 → `LeeSin` / `Lee Sin`; `item_name(3047)` is non-empty; `rune_name(8010)` is non-empty; `rune_name(8000)` is the style name.
  - `test_offline_uses_newest_cached_version`
  - `test_unknown_ids_have_fallback_names`
  - `test_nothing_available_returns_false`

  Use a fake fetch that serves the fixture files by URL suffix.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: data dragon static data (tr_TR)`.

### Task 2: LCU client + lockfile discovery

**Files:** Create `champselect/lcu.py`. Modify `pyproject.toml` (add `psutil==7.2.2`). Test `tests/test_lcu.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class Lockfile(port: int, password: str, protocol: str)`, plus `parse_lockfile(text: str) -> Lockfile | None`
- `find_lockfile(league_dir: str = "") -> Path | None`. The search order is: `league_dir`, then the folder of a running `LeagueClientUx.exe` (psutil, name match only, reading `exe()`), then `C|D|E|F:\Riot Games\League of Legends`.
- `class LcuClient(locate: Callable[[], Path | None] = find_lockfile, session_factory=requests.Session)`
  - `request(method: str, path: str, json: object = None) -> tuple[int, object | None]`. It returns `(0, None)` when the client is unreachable. On a connection error or a 401 it re-reads the lockfile once and retries.
  - Convenience methods `get(path)`, `put(path, json)`, `post(path, json)`, `patch(path, json)` and `delete(path)`.
  - The client uses `verify=False` (local self-signed certificate; warnings are silenced only around these calls, as in `liveclient.py`) and a `timeout=2`.
- `class LcuWorker(QThread)` with signal `changed = Signal(str, object)`, carrying the gameflow phase and the champion-select session dict (or None).
  - It polls `/lol-gameflow/v1/gameflow-phase` every 2 s. While the phase is `"ChampSelect"`, it also polls `/lol-champ-select/v1/session` every 0.7 s.
  - It emits only when something changed (dict equality).
  - `stop()`.

- [ ] **Step 1: Failing tests** (fake session objects):
  - `test_parse_lockfile`: `"LeagueClient:123:54321:pw:https"` gives port 54321, password `pw`, protocol `https`.
  - `test_unreachable_returns_zero`
  - `test_rereads_lockfile_after_failure`: the first lockfile's port refuses the connection; the second locate returns a new port that answers 200.
  - `test_basic_auth_and_no_verify`
  - `test_worker_emits_only_on_change`: drive `LcuWorker.step()` with a fake client.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: league client (LCU) access`.

### Task 3: Stats service (op.gg) + selection rules

**Files:** Create `champselect/stats.py` and `tests/fixtures/opgg/*`. Trim the real responses saved during recon: keep `summary`, `summoner_spells`, `runes`, `starter_items`, `core_items`, `boots`, `skills[:1]`, and the `counters` (Lee and J4). For the list, keep 7 champions. Test `tests/test_stats.py`.

**Interfaces — Produces:**
- `POSITIONS = {"top": "TOP", "jungle": "JUNGLE", "middle": "MID", "bottom": "ADC", "utility": "SUPPORT"}` (LCU name to op.gg name)
- `@dataclass(frozen=True) class Build`:
  - `champion_id: int`, `position: str` (op.gg name), `win_rate: float`, `games: int`
  - `runes: RunePage(primary_style: int, sub_style: int, perks: tuple[int, ...])`. `perks` holds 9 ids: 4 primary, 2 secondary, 3 shards.
  - `spells: tuple[int, int]`
  - `starter`, `core` and `boots`: each a `tuple[int, ...]`
  - `skill_order: tuple[str, ...]`
  - `stale: bool`
- `@dataclass(frozen=True) class Counter(champion_id: int, enemy_win_rate: float, games: int)`
- `pick_best(options: list[dict]) -> dict | None`. This applies the Global Constraints rule.
- `class StatsService(cache_dir: Path, version: str, tier: str, fetch=http_fetch_json)`:
  - `build(champion_id: int, position: str) -> Build | None`
  - `counters_against(enemy_id: int, position: str, limit: int = 5) -> list[Counter]`. It uses the enemy's own data at that position and the counter threshold from Global Constraints.
  - `main_position(champion_id: int) -> str | None`. This is the highest `role_rate` in the list endpoint.
  - `role_rate(champion_id: int, position: str) -> float`
  - Every method returns None or `[]` on a missing or malformed payload. A cache entry older than 6 h is refetched, and on a fetch failure the stale cache is used with `stale=True`.

- [ ] **Step 1: Failing tests:**
  - `test_pick_best_prefers_win_rate_above_min_pick_rate`: synthetic options. A rare option at 70% win with pick rate 0.01 loses; the option at 0.30 pick rate and 53% win wins.
  - `test_build_from_lee_fixture`: the perks length is 9, the spells are `(4, 11)` or the best qualifying pair, and `stat_mod_ids` are the last 3 perks.
  - `test_counters_against_lee`: there are 5 entries, they are sorted by `enemy_win_rate` ascending, and every entry has at least the minimum games.
  - `test_counters_empty_when_no_enemy_laner`: `counters_against` for a champion with no payload returns `[]`.
  - `test_main_position`: 64 gives `JUNGLE`.
  - `test_bad_payload_is_treated_as_no_data`: HTML or a missing `data` gives None or `[]`.
  - `test_stale_cache_used_when_offline`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: op.gg stats service and selection rules`.

### Task 4: Champion-select state and view

**Files:** Create `champselect/session.py` and `tests/fixtures/lcu/session_pick.json` / `session_blind.json`. Write these from the LCU schema:
- `localPlayerCellId`
- `myTeam[{cellId, championId, championPickIntent, assignedPosition, spell1Id, spell2Id, summonerId}]`
- `theirTeam[{cellId, championId}]`
- `timer.phase`

`session_pick` has the user as jungle hovering Lee Sin (intent 64, championId 0) with enemy picks Zed (238) and Graves (104). `session_blind` has empty `assignedPosition`. Test `tests/test_champ_session.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class ChampSelectState`:
  - `my_champion: int` (the locked `championId`, else `championPickIntent`, else 0)
  - `my_position: str` (LCU name or "")
  - `my_spells: tuple[int, int]`
  - `summoner_id: int`
  - `enemy_champions: tuple[int, ...]` (non-zero only)
- `parse_session(raw: dict | None) -> ChampSelectState | None`
- `@dataclass(frozen=True) class ChampSelectView`:
  - `position: str` (op.gg name)
  - `enemy_laner: int | None`
  - `counters: tuple[Counter, ...]`
  - `build: Build | None`
- `build_view(state, stats: StatsService) -> ChampSelectView`. Steps:
  - **Position:** `POSITIONS[state.my_position]`. If that is empty, use `stats.main_position(my_champion)` when a champion is chosen; otherwise `"MID"`.
  - **Enemy laner:** the enemy pick with the highest `role_rate` at the position, if that rate is ≥ 0.2; otherwise None.
  - **Counters:** `stats.counters_against(enemy_laner, position)` when an enemy laner exists.
  - **Build:** `stats.build(my_champion, position)` when `my_champion` is set.

- [ ] **Step 1: Failing tests:**
  - `test_parse_pick_session`: the intent counts as the champion, the position is `jungle`, and the enemies are `(238, 104)`.
  - `test_parse_none_and_garbage`
  - `test_view_guesses_enemy_jungler`: Graves, with a fake stats object giving Graves a jungle role rate of 0.9 and Zed 0.0.
  - `test_position_falls_back_to_main_role` (the blind session)
  - `test_no_champion_means_no_build`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: champion select state and view`.

### Task 5: Importers (runes, spells, item set)

**Files:** Create `champselect/importer.py` and `tests/fixtures/lcu/pages.json`, `itemsets.json`. Test `tests/test_importer.py`, with a `FakeLcu` that records requests and serves canned responses.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class ImportResult(ok: bool, message: str)`. The Turkish messages are:
  - `"Rünler yüklendi"`, `"Spell'ler ayarlandı"`, `"Item seti yüklendi"`
  - `"Rün sayfası seçilmemiş"`, `"LoL Helper sayfası bulunamadı — yeniden seç"`
  - `"İstemciye ulaşılamadı"`
- `editable_pages(lcu) -> list[tuple[int, str]]`. These are pages with `isEditable` and `isDeletable` both true.
- `import_runes(lcu, page_id: int, runes: RunePage, title: str) -> tuple[ImportResult, int]`. It returns the result and the page id to store, which can change.
  - `GET /lol-perks/v1/pages`. If `page_id` is missing → `(fail "…yeniden seç", 0)`, with **no writes**.
  - Otherwise `PUT /lol-perks/v1/pages/{id}` with `{name: "LoL Helper", primaryStyleId, subStyleId, selectedPerkIds, current: true}`.
  - If the PUT fails, `DELETE` that same page id and then `POST` the same body. Use the returned id.
  - Never touch any other id.
- `import_spells(lcu, current: tuple[int, int], wanted: tuple[int, int]) -> ImportResult`
  - Keep Flash (4) on its current slot. Example: current `(4, 12)` with wanted `(11, 4)` gives `(4, 11)`.
  - Send `PATCH /lol-champ-select/v1/session/my-selection {spell1Id, spell2Id}`.
- `import_item_set(lcu, summoner_id: int, build: Build, champion_key: str, names) -> ImportResult`
  - `GET /lol-item-sets/v1/item-sets/{summoner_id}/sets`.
  - Remove only the sets with `uid` starting `lolhelper-`, then add `{uid: f"lolhelper-{champion_key}-{position}", title: f"LoL Helper – {name} {pos}", associatedChampions: [champion_id], associatedMaps: [11], blocks: [Başlangıç, Çekirdek, Bot]}`.
  - Send `PUT` with the whole document back.

- [ ] **Step 1: Failing tests:**
  - `test_runes_put_to_dedicated_page_only`
  - `test_runes_put_fails_then_delete_and_post_same_page`: the returned new id is stored, and no other id is touched.
  - `test_missing_dedicated_page_asks_again_and_writes_nothing`
  - `test_spells_keep_flash_slot`: covers `(4,12)+(11,4) → (4,11)`, `(12,4)+(4,11) → (11,4)`, and no Flash `(12,14)+(4,11) → (4,11)`.
  - `test_item_set_keeps_user_sets`: 2 user sets plus 1 old `lolhelper-` set → 2 user sets unchanged plus 1 new set.
  - `test_unreachable_client_message`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: one-click runes, spells and item set import`.

### Task 6: Panel UI

**Files:** Create `champselect/panel.py`. Modify `winutil.py` to add `find_client_window() -> int | None`, which uses `FindWindowW("RCLIENT", None)`. Test `tests/test_champ_panel.py` (pytest-qt).

**Interfaces — Produces:** `class ChampSelectPanel(QWidget)`. It is a frameless, top-most tool window with `WA_ShowWithoutActivating`. It is **clickable** (not transparent for input) and excluded from capture. Its width is 320 px.
- Signals: `import_all = Signal()` and `page_chosen = Signal(int)`.
- `show_view(view: ChampSelectView, names: StaticData, page_choices: list[tuple[int, str]] | None, status: str)`
- `place_beside(client_rect: Rect, screen_rect: Rect)`. The panel sits to the right of the client, or inside its right edge if there is no room on the screen.

Content, top to bottom, in Turkish:
- The title `LoL Helper — Şampiyon Seçimi`.
- The counters block:
  - With an enemy laner: `Karşı: <name>`, followed by up to 5 rows `<name>  %53,4  (1.234 maç)`.
  - Without one: `Karşı laner henüz seçmedi`.
- The build block, shown when a build exists:
  - `<champion> · <pozisyon> · %50,9 · 12.345 maç`, with ` · eski veri` appended when the data is stale.
  - `Rünler: <primary style> — <keystone>; <sub style>`
  - `Spell: <a> + <b>`
  - `Başlangıç: …`, `Çekirdek: …`, `Bot: …` and `Yetenek: Q > W > E` (the max order from the first 15 levels).
- The button `Hepsini yükle`. It is disabled without a build, or while `page_choices` is pending.
- The chooser block, shown when `page_choices` is not None: `Rünler hangi sayfaya yazılsın? (diğerlerine dokunulmaz)`, a combo of page names, and the button `Bu sayfayı ayır`.
- The status line.

Positions are shown in Turkish: `Üst`, `Orman`, `Orta`, `Nişancı`, `Destek`.

- [ ] **Step 1: Failing tests:**
  - `test_shows_counters_and_build`: the label texts contain the names and `%`.
  - `test_import_button_disabled_without_build`
  - `test_chooser_emits_page_id`
  - `test_place_beside_right_or_inside`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → pass. **Step 5:** Commit `feat: champion select panel`.

### Task 7: Controller + wiring

**Files:** Create `champselect/controller.py`. Modify `config.py`, `app.py` and `tray.py`. Test `tests/test_champ_controller.py`.

**Interfaces — Produces:** `class ChampSelectController(QObject)`, constructed as `(settings, persist, lcu: LcuClient, static: StaticData, stats_factory, panel, run_async=start_thread)`.
- `on_lcu(phase: str, session: dict | None)`:
  - In `ChampSelect` with `champ_select_enabled`, it parses the session. When the state changes, it computes the view in the background (op.gg and Data Dragon fetches run off the GUI thread) and shows the panel when done.
  - In any other phase, it hides the panel.
- `on_import_all()`:
  - If `rune_page_id` is unset or stale, it shows the chooser (`editable_pages`) and does nothing else.
  - Otherwise it runs the three importers in the background, saves a changed page id, and shows a combined status, for example `Rünler yüklendi · Spell'ler ayarlandı · Item seti yüklendi`.
- `on_page_chosen(page_id)` stores the id, persists it, then continues the pending import.
- Wiring:
  - `LcuWorker.changed` → `controller.on_lcu`
  - Each new view → `panel.place_beside(client rect via find_client_window + get_client_rect, screen)`
  - Tray: add a checkable "Şampiyon seçimi" entry bound to `champ_select_enabled`.
  - Static data loads once in the background at start-up.
  - The stats service is recreated when the Data Dragon version changes.

- [ ] **Step 1: Failing tests** (fakes for lcu, stats, panel; synchronous `run_async`):
  - `test_panel_shown_in_champ_select_and_hidden_after`
  - `test_import_without_page_shows_chooser_then_imports_after_choice`
  - `test_import_saves_new_page_id`
  - `test_disabled_setting_hides_panel`
  - `test_same_state_not_recomputed`
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run the whole suite → pass. Then `python -c "import lolhelper.app"` succeeds, and the replay smoke still logs the dragon alerts.
- [ ] **Step 5:** Commit `feat: champion select controller and wiring`.

### Task 8: In-client verification (manual, with the user)

- [ ] **Setup:** Start a custom game lobby, or a Practice Tool with champion select, then start LoL Helper.
- [ ] **Counters:** Before hovering a champion, with an enemy pick visible (a custom game against bots shows the bots' picks), the panel shows `Karşı: …` plus counters. Otherwise it shows `Karşı laner henüz seçmedi`.
- [ ] **Build block:** Hover Lee Sin. The build block appears within about 2 s, with Turkish rune and item names.
- [ ] **First import:** Click **Hepsini yükle**. The chooser appears; pick a page. Runes load into that page, which gets renamed to "LoL Helper", and the other 2 pages stay unchanged. Spells are set with Flash on its usual key. The item set "LoL Helper – Lee Sin Orman" is visible in the in-game shop.
- [ ] **Second import:** Click again with another champion. Only the same page changes.
- [ ] **Leaving select:** Leave champion select. The panel disappears.

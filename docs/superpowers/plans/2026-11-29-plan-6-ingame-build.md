# Plan 6 — In-Game Build Panel (adapts to the enemy team) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** In game, a small panel shows the **next 3 items** to buy, as icons with a one-line reason each. The base is the champion's op.gg core build. It is adjusted by rules against the enemy team's champions and **current items**: anti-heal, armor or MR, armor penetration, Mercury's vs Steelcaps, and a defensive item against a fed assassin. **Hovering an item shows its name, cost and description**; the user noted Mobalytics lacks this. Clicking does nothing in the game; buying from the panel is impossible without input injection (see spec §3).

**Spec:** §7.5 (build panel), plus the user's requests of 2026-11-29: live builds countered against the enemy's items, icons, hover details.

**Builds on:** `plan-5-lane`. Branch `plan-6-ingame-build`, in worktree `.worktrees/plan-6`.

## Global Constraints

- All earlier constraints hold: never touch the game process, no input to the game, English UI, excluded from capture, silent when unsure.
- The panel **accepts mouse hover**, so it is not click-through, but it never takes focus (WS_EX_NOACTIVATE). It is small, and movable through tray "Move build panel" (same drag/lock as the objective tiles). Its position is stored as `build_panel_bp` (left, top basis points). The default is `[8900, 2200]`: right side, upper half.
- It is shown only while a Summoner's Rift game is active, LoL is in front and `build_panel_enabled` is on. The hotkey `ctrl+alt+b` toggles it.
- Rules live in `src/lolhelper/assets/build_rules.json` (data, not code). Item ids are checked against the current Data Dragon items (they must exist and be purchasable); missing ids are skipped silently.
- Damage profile:
  - Each enemy starts with Data Dragon `info.attack` vs `info.magic`.
  - Their items' tags shift it: `Damage`, `CriticalStrike`, `AttackSpeed` and `ArmorPenetration` count as AD; `SpellDamage` and `MagicPenetration` count as AP.

## Review Focus

1. **The suggestion is something I already own**, or something in the same "group" as an owned item. Example: Mortal Reminder when Executioner's Calling or Mortal Reminder is owned. Test: `test_no_duplicate_group_suggestions`.
2. **An enemy has no items yet** (early game). The suggestions fall back to the base build and give no counter reasons. Test: `test_early_game_is_base_build`.
3. **A rule item missing from the current patch** is skipped, and nothing crashes. Test: `test_unknown_rule_items_are_skipped`.
4. **Hover while LoL is in front:** the panel shows a tooltip and does not steal focus. Test: a tooltip text check plus the no-activate style (Windows-only branch, guarded).
5. **The panel takes mouse input:** it must never sit over the user's ability bar by default. Test: `test_default_position_is_upper_right`.

### Task 1: Data — champion profile, item tags, scores

- **Data Dragon:** `StaticData` keeps `info` and `tags` per champion (`champion_profile(id) -> (attack, magic, tags)`) and item `tags` (`item_tags(id)`). The fixtures gain `info`, `tags` and item `tags`.
- **Snapshot:** `Player` gains `kills` and `deaths`, from `scores`.
- **Tests:** profile/tags lookups and score parsing.

### Task 2: Rules engine (pure)

`build/rules.py`:
- `enemy_profile(enemies, static) -> EnemyProfile(ad_share, healing, armor_stackers, hard_cc, fed_assassins)`
- `suggest(my_champion_id, base: Build | None, owned, enemies, static, rules) -> list[Suggestion(item_id, reason)]`, returning up to 3, in order.

The rules file maps a condition to item choices per **my class**: `ad` (attack ≥ magic and not a tank), `ap`, or `tank` (tag Tank). Conditions:
- **healing:** a healer is listed in the rules, or the enemy owns LifeSteal/SpellVamp items ≥ 2. Suggest anti-heal (`ad`: 3123 → 3033 or 6609; `ap`: 3916 → 3165; `tank`: 3076 → 3075). The reason names the healers.
- **heavy AD:** `ad_share` ≥ 0.65 → armor (`tank`: 3143 / 3110; `ad`: 6333 / 3026; `ap`: 3157), and boots 3047.
- **heavy AP:** `ad_share` ≤ 0.35 → MR (`tank`: 3065 / 4401; `ad`: 3156; `ap`: 3157 or a spellshield item), and boots 3111.
- **armor stackers:** at least 2 enemies own ≥ 2 Armor-tag items → `ad`: 3036 / 6694; `ap`: 3135.
- **hard CC:** ≥ 3 hard-CC champions listed in the rules → boots 3111.
- **fed assassin:** an enemy with the Assassin tag and kills − deaths ≥ 4 → `ap`: 3157; `ad`: 3026 or 3156 (picked by that assassin's damage type); `tank`: as for heavy AD or AP.
- **Order:** counters first (by severity: fed assassin > healing > heavy damage > armor stackers), then the base core items not yet owned. Boots replace the base boots only if no boots are owned. No duplicate groups (rules declare `groups`: anti-heal, armor-pen and so on).

**Tests:**
- `test_early_game_is_base_build`
- `test_healers_trigger_anti_heal_for_my_class`
- `test_heavy_ad_gives_armor_and_steelcaps`
- `test_armor_stackers_trigger_armor_pen`
- `test_fed_assassin_defensive_item`
- `test_no_duplicate_group_suggestions`
- `test_unknown_rule_items_are_skipped`
- `test_owned_items_never_suggested`

### Task 3: Panel

`build/panel.py` `BuildPanel(OverlayWindow-like, hover-enabled)`. It shows 3 item tiles (36 px), each with the reason under it (small, muted). There is a header "NEXT ITEMS" in Cinzel gold. On hover, a tooltip shows the item name, cost and plain description, using Data Dragon text (`StaticData.item_description`). Move mode works as for the objective tiles.

**Tests:**
- `test_tiles_and_reasons`
- `test_tooltip_has_name_cost_and_description`
- `test_hidden_without_suggestions`
- `test_default_position_is_upper_right`
- `test_move_mode_saves_bp`

### Task 4: Wiring

`BuildController.tick(session, client, now, front)` recomputes when the enemy items, my items or the base build change. The base build comes from the lane profile loader (extended to return the whole `Build`). It adds tray entries ("Build panel", "Move build panel") and the hotkey. The icons are prefetched with `ImageStore`. Tests use fakes. Finally: full suite, replay smoke, and a visual check.

### Task 5: In-game verification (with the user)

- [ ] **Anti-heal:** against Soraka or Aatrox, anti-heal shows up. Against an AD-heavy team, armor and Steelcaps show up.
- [ ] **Hover:** hovering an item shows its details, and the game keeps focus.

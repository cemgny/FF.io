"""Which items to buy next: the champion's core build, adjusted against the enemy team's champions and items."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

RULES_FILE = Path(__file__).resolve().parents[1] / "assets" / "build_rules.json"
MAX_SUGGESTIONS = 3       # items; the boots come on top of these until a finished pair is owned
NO_BOOTS = frozenset({69})   # Cassiopeia cannot buy them


@dataclass(frozen=True)
class Suggestion:
    item_id: int
    reason: str


@dataclass(frozen=True)
class EnemyProfile:
    ad_share: float
    healers: tuple[str, ...]
    lifesteal_items: int
    armor_stackers: int
    hard_cc: int
    fed_assassins: tuple[tuple[str, int, int, bool], ...]  # (name, kills, deaths, deals AD)
    developed: bool


def load_rules(path: Path = RULES_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _profile(static, key: str) -> tuple[int, int, tuple[str, ...]]:
    cid = static.champion_id_for_key(key)
    return static.champion_profile(cid) if cid is not None else (5, 5, ())


def enemy_profile(enemies, static, rules: dict) -> EnemyProfile:
    ad = ap = 0.0
    healers, fed = [], []
    lifesteal = stackers = cc = 0
    gold = 0
    healer_keys = {k.casefold() for k in rules["healers"]}
    cc_keys = {k.casefold() for k in rules["hard_cc"]}
    for p in enemies:
        attack, magic, tags = _profile(static, p.champion_key)
        a, m = float(attack), float(magic)
        armor_items = 0
        for item in p.item_ids:
            itags = static.item_tags(item)
            gold += static.item_cost(item)
            a += 2 * any(t in itags for t in rules["ad_item_tags"])
            m += 2 * any(t in itags for t in rules["ap_item_tags"])
            lifesteal += any(t in itags for t in rules["lifesteal_tags"])
            armor_items += rules["armor_tag"] in itags
        ad, ap = ad + a, ap + m
        stackers += armor_items >= rules["armor_items_per_stacker"]
        key = p.champion_key.casefold()
        if key in healer_keys:
            healers.append(p.champion)
        cc += key in cc_keys
        if "Assassin" in tags and p.kills - p.deaths >= rules["fed_kill_lead"]:
            fed.append((p.champion, p.kills, p.deaths, a >= m))
    share = ad / (ad + ap) if ad + ap else 0.5
    return EnemyProfile(share, tuple(healers), lifesteal, stackers, cc, tuple(fed), gold >= rules["developed_enemy_gold"])


def my_class(static, champion_id: int) -> str:
    attack, magic, tags = static.champion_profile(champion_id)
    if tags[:1] == ("Tank",):
        return "tank"
    return "ap" if magic > attack else "ad"


def finished_boots(item: int, static) -> bool:
    """A pair that was built from something: plain Boots and Slightly Magical Footwear still get upgraded."""
    return "Boots" in static.item_tags(item) and bool(static.item_components(item))


def suggest(my_champion_id: int, base, owned, enemies, static, rules: dict) -> list[Suggestion]:
    owned_set = set(owned)
    core_boots = [i for i in (base.core if base else ()) if "Boots" in static.item_tags(i)]
    core = [i for i in (base.core if base else ()) if i not in core_boots]
    planned = set(core)   # the core items still to buy count as owned for the shop's locks
    locks = getattr(static, "item_conflicts", None)
    groups = {name: set(items) for name, items in rules.get("groups", {}).items()}
    taken_groups = {g for g, items in groups.items() if items & owned_set}
    chosen: list[Suggestion] = []
    plain_boots = {i for i in owned_set if "Boots" in static.item_tags(i) and not finished_boots(i, static)}
    needs_boots = my_champion_id not in NO_BOOTS and not any(finished_boots(i, static) for i in owned_set)

    def usable(item: int) -> bool:
        if item in owned_set or not static.item_purchasable(item) or any(s.item_id == item for s in chosen):
            return False
        kept = owned_set - set(static.item_components(item))   # its own components turn into it
        if "Boots" in static.item_tags(item):
            kept -= plain_boots
        if locks is not None and locks(item, kept | {s.item_id for s in chosen} | (planned - {item})):
            return False   # the shop would lock it next to what is owned, picked or planned
        group = next((g for g, items in groups.items() if item in items), None)
        return group is None or (group not in taken_groups and not any(s.item_id in groups[group] for s in chosen))

    def add_first(candidates, reason: str) -> bool:
        for item in candidates:
            if usable(item):
                chosen.append(Suggestion(item, reason))
                return True
        return False

    cls = my_class(static, my_champion_id)
    items = rules["items"]
    prof = enemy_profile(enemies, static, rules)
    boots: Suggestion | None = None

    if prof.developed:
        for name, kills, deaths, deals_ad in prof.fed_assassins:
            kind = "armor" if deals_ad else "mr"
            add_first(items[kind][cls], f"{name} is fed ({kills}/{deaths})")
        if prof.healers or prof.lifesteal_items >= rules["lifesteal_items"]:
            who = ", ".join(prof.healers[:2]) if prof.healers else "lifesteal"
            add_first(items["anti_heal"][cls], f"Anti-heal vs {who}")
        if prof.ad_share >= rules["heavy_ad_share"]:
            add_first(items["armor"][cls], f"Enemy damage {round(prof.ad_share * 100)}% physical")
            boots = Suggestion(items["boots_armor"], "Armor boots vs physical damage")
        elif prof.ad_share <= rules["heavy_ap_share"]:
            add_first(items["mr"][cls], f"Enemy damage {round((1 - prof.ad_share) * 100)}% magic")
            boots = Suggestion(items["boots_mr"], "Magic resist boots vs magic damage")
        if prof.armor_stackers >= rules["armor_stackers"]:
            add_first(items["armor_pen"][cls], "Enemies stacking armor")
        if prof.hard_cc >= rules["hard_cc_count"]:
            boots = Suggestion(items["boots_mr"], f"{prof.hard_cc} hard-CC enemies (tenacity)")

    core_reason = f"Core build ({round(base.win_rate * 100, 1)}% WR)" if base else "Core build"
    for item in core:
        add_first([item], core_reason)
    del chosen[MAX_SUGGESTIONS:]

    if needs_boots:      # against this enemy team when it leans one way, else the pair this build usually takes
        usual = [Suggestion(i, "Boots most taken with this build") for i in (*core_boots, *(base.boots if base else ()))]
        pair = next((b for b in ([boots] if boots else []) + usual if usable(b.item_id)), None)
        if pair is not None:
            chosen.insert(min(1, len(chosen)), pair)
    return chosen

"""Items the shop lets you own only a limited number of (one Last Whisper item, one Lifeline item, one pair of
boots, one of each unique item, ...), read from the game's own item data as published by CommunityDragon.

ItemData entries list their groups in mItemGroups; ItemGroup entries carry mMaxGroupOwnable. Groups without a
limit (like "Default") are dropped, so the result is small enough to cache per patch.
"""

from __future__ import annotations

import json
from collections.abc import Iterable

Groups = dict[int, tuple[tuple[str, int], ...]]   # item id -> ((group key, max owned), ...)


def parse_item_groups(raw: bytes | None) -> Groups:
    try:
        data = json.loads(raw) if raw else None
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    limits = {key: v["mMaxGroupOwnable"] for key, v in data.items()
              if isinstance(v, dict) and v.get("__type") == "ItemGroup" and isinstance(v.get("mMaxGroupOwnable"), int)}
    out: Groups = {}
    for v in data.values():
        if not isinstance(v, dict) or v.get("__type") != "ItemData" or not isinstance(v.get("itemID"), int):
            continue
        limited = tuple((g, limits[g]) for g in v.get("mItemGroups") or [] if isinstance(g, str) and g in limits)
        if limited:
            out[v["itemID"]] = limited
    return out


def conflicts(item: int, others: Iterable[int], groups: Groups) -> bool:
    """True when owning `others` would leave the shop no room for `item` in one of its groups."""
    others = [o for o in others if o != item]
    for group, max_owned in groups.get(item, ()):
        if sum(1 for o in others if any(g == group for g, _ in groups.get(o, ()))) >= max_owned:
            return True
    return False


def dump(groups: Groups) -> bytes:
    return json.dumps({str(k): [list(g) for g in v] for k, v in groups.items()}).encode()


def load_dump(raw: bytes) -> Groups:
    data = json.loads(raw)
    return {int(k): tuple((str(g), int(n)) for g, n in v) for k, v in data.items()}

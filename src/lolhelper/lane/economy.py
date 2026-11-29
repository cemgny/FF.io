"""What can I buy right now on the way to my next core item?"""

from __future__ import annotations


def _price(item: int, owned: set[int], static) -> int:
    """Cost of an item minus the direct components already in the inventory."""
    return max(0, static.item_cost(item) - sum(static.item_cost(c) for c in static.item_components(item) if c in owned))


def next_purchase(build_core: tuple[int, ...], owned: tuple[int, ...], gold: float, static) -> tuple[int, int] | None:
    owned_set = set(owned)
    target = next((i for i in build_core if i not in owned_set), None)
    if target is None or not static.item_cost(target):
        return None
    full = _price(target, owned_set, static)
    if gold >= full:
        return target, full
    # Otherwise the most expensive affordable piece of it (one level down, then the level below).
    level = [c for c in static.item_components(target) if c not in owned_set]
    for _ in range(2):
        affordable = [(_price(c, owned_set, static), c) for c in level if 0 < _price(c, owned_set, static) <= gold]
        if affordable:
            cost, item = max(affordable)
            return item, cost
        level = [g for c in level for g in static.item_components(c) if g not in owned_set]
    return None

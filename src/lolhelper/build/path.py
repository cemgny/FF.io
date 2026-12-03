"""How to get to the next item: its components, which of them are already owned or affordable, and how much gold
is still missing. Only arithmetic over the shop's own recipes and the gold the game reports for this player."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Part:
    item_id: int
    cost: int            # gold still to pay for this component (0: owned)
    owned: bool
    affordable: bool     # not owned, and the gold in hand pays for it


@dataclass(frozen=True)
class Plan:
    item_id: int
    parts: tuple[Part, ...]     # the recipe's components, in the shop's order
    remaining: int              # gold still to pay for the whole item
    missing: int                # of that, what the gold in hand does not cover (0: buy it now)
    next_buy: int | None        # the component to buy with the gold in hand (None: nothing yet, or the item itself)


def remaining_cost(item: int, inventory: list[int], static) -> int:
    """Gold still to pay for `item`; owned components are taken out of `inventory` (each one counts once)."""
    if item in inventory:
        inventory.remove(item)
        return 0
    parts = static.item_components(item)
    combine = static.item_cost(item) - sum(static.item_cost(c) for c in parts)
    return max(0, combine) + sum(remaining_cost(c, inventory, static) for c in parts)


def _affordable_piece(item: int, cost: int, gold: float, inventory: list[int], static) -> tuple[int, int] | None:
    """The dearest thing on the way to `item` that `gold` buys: (item id, price)."""
    if 0 < cost <= gold:
        return item, cost
    best = None
    for c in static.item_components(item):
        price = remaining_cost(c, list(inventory), static)
        found = _affordable_piece(c, price, gold, inventory, static)
        if found and (best is None or found[1] > best[1]):
            best = found
    return best


def plan(item: int, owned, gold: float, static) -> Plan:
    inventory = list(owned)
    parts = []
    for c in static.item_components(item):
        before = list(inventory)
        cost = remaining_cost(c, inventory, static)
        parts.append((c, cost, before))
    combine = max(0, static.item_cost(item) - sum(static.item_cost(c) for c in static.item_components(item)))
    remaining = combine + sum(cost for _c, cost, _b in parts)
    missing = max(0, round(remaining - gold))
    next_buy, best = None, 0
    if missing > 0:
        for c, cost, before in parts:
            found = _affordable_piece(c, cost, gold, before, static) if cost else None
            if found and found[1] > best:
                next_buy, best = found
    return Plan(item, tuple(Part(c, cost, cost == 0, 0 < cost <= gold) for c, cost, _b in parts),
                remaining, missing, next_buy)


def plan_items(item: int, static) -> list[int]:
    """Every item on the way to `item` (for fetching icons)."""
    out: list[int] = []
    for c in static.item_components(item):
        out.append(c)
        out += plan_items(c, static)
    return out

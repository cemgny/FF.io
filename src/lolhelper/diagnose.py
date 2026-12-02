"""Feeder.io.exe --diagnose: one look at the live game and its minimap, written to the log, then exit.

No overlays, no tray, nothing sent to the game: it reads the same things the app reads (the LoL window, the
saved minimap box, the local game data, one screenshot of the minimap) and reports what the tracker would see.
The screenshot is kept as cache/diagnose_minimap.png.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from pathlib import Path

from .minimap.geometry import geometry_from_bp
from .snapshot import parse_snapshot


def _dpi_report(hwnd: int) -> str:
    try:
        user32 = ctypes.windll.user32
        ctx = user32.GetThreadDpiAwarenessContext()
        awareness = user32.GetAwarenessFromDpiAwarenessContext(ctx)
        return f"DPI awareness {awareness} (2 = per monitor), window DPI {user32.GetDpiForWindow(hwnd)}"
    except (AttributeError, OSError):
        return "DPI awareness unknown"


def diagnose(settings, cache_dir: Path, *, find_window: Callable, client_rect: Callable, foreground: Callable,
             fetch_game: Callable[[], dict | None], icon: Callable, grab: Callable, detect: Callable,
             save_png: Callable[[Path, object], None] | None = None) -> list[str]:
    out: list[str] = []
    hwnd = find_window()
    out.append(f"LoL game window: {hwnd or 'NOT FOUND (start a game first)'}")
    if not hwnd:
        return out
    client = client_rect(hwnd)
    if not client:
        out.append("client rect: the window has no area (minimised?)")
        return out
    out.append(f"client rect {client}; LoL in front: {foreground() == hwnd}; {_dpi_report(hwnd)}")
    geom = geometry_from_bp(client, settings.minimap_rect_bp)
    out.append(f"minimap box {settings.minimap_rect_bp} -> "
               f"{geom.rect if geom else 'NOT CALIBRATED (gear > Calibrate minimap)'}")
    out.append(f"tracking enabled: {settings.minimap_tracking_enabled}; miss alerts: {settings.miss_alerts_enabled}")
    raw = fetch_game()
    snap = parse_snapshot(raw) if raw else None
    me = snap.active_player if snap else None
    if me is None:
        out.append("live game data: NOT AVAILABLE (no game running?)")
        return out
    enemy_team = "CHAOS" if me.team == "ORDER" else "ORDER"
    out.append(f"me: {me.champion_key} ({me.team}); game time {snap.game_time:.0f}s")
    enemy_t, ally_t = {}, {}
    for p in snap.players:
        icons = icon(p.champion_key, p.skin_id)   # list: skin and default icon
        (enemy_t if p.team == enemy_team else ally_t).update({p.champion_key: icons} if icons else {})
        out.append(f"  {p.team} {p.champion_key:14} pos={p.position or '-':8} skin={p.skin_id:<3} "
                   f"icons={len(icons) if icons else 'MISSING'}")
    if geom is None:
        return out
    img = grab(geom.rect)
    if save_png is not None:
        save_png(Path(cache_dir) / "diagnose_minimap.png", img)
    found, candidates = detect(img, geom, enemy_team, enemy_t, ally_t)
    out.append(f"minimap screenshot {getattr(img, 'shape', '?')}: {len(candidates)} icon rings, "
               f"{sum(1 for s in found if s.champion_key)} recognised")
    out += [f"  seen {s.champion_key or '(unknown)'} {s.team} at {tuple(round(v) for v in s.map_xy)} score {s.score:.2f}"
            for s in found]
    return out

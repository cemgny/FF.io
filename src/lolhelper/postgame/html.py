"""The full post-game report as one self-contained HTML page (inline CSS and SVG; images from Riot's CDN)."""

from __future__ import annotations

from html import escape

from .report import MatchReport

QUEUES = {420: "Ranked Solo/Duo", 440: "Ranked Flex", 400: "Normal Draft", 430: "Normal Blind", 480: "Swiftplay",
          490: "Quickplay", 870: "Co-op vs AI", 880: "Co-op vs AI", 890: "Co-op vs AI", 0: "Custom"}
ROLE_TITLE = {"TOP": "Top", "JUNGLE": "Jungle", "MID": "Mid", "ADC": "ADC", "SUPPORT": "Support"}
OBJECTIVE_TITLE = {"dragon": "Dragon", "elder": "Elder Dragon", "baron": "Baron", "herald": "Rift Herald",
                   "grubs": "Voidgrub", "atakhan": "Atakhan", "tower": "Tower", "inhibitor": "Inhibitor"}
MAP_MAX = 14870.0

CSS = """
:root { --bg:#070b10; --panel:#0f161f; --raised:#172029; --line:rgba(255,255,255,.09); --text:#e6ebf0;
        --muted:#8c98a5; --faint:#5c6774; --gold:#c8aa6e; --gold-hi:#f0e6d2; --good:#48cd82; --bad:#e8584c;
        --blue:#68a4ec; --warn:#f0a63c;
        --ui:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif; --num:"Bahnschrift","Segoe UI",sans-serif;
        --display:"Cinzel","Palatino Linotype","Book Antiqua",serif; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font:14px/1.5 var(--ui);
  background-image:radial-gradient(1200px 500px at 50% -120px, rgba(200,170,110,.10), transparent 70%); }
main { max-width:1040px; margin:0 auto; padding:32px 20px 64px; }
h1 { margin:0; font-size:26px; font-weight:600; }
h2 { margin:32px 0 10px; font-size:13px; font-weight:600; color:var(--muted); }
.box h2 { margin:0 0 8px; }
.win { color:var(--good); } .loss { color:var(--bad); } .sub { color:var(--muted); font-size:13px; }
.game { padding:4px 0 22px; border-bottom:1px solid var(--line); margin-bottom:22px; }
.game h1 { font:700 44px/1.1 var(--display); letter-spacing:2px; }
.game .sub { margin-top:6px; font-size:14px; }
header { display:flex; gap:16px; align-items:center; margin-bottom:16px; }
header img { width:64px; height:64px; border-radius:10px; border:1px solid var(--gold); }
header .back { margin-left:auto; color:var(--muted); font-size:12px; white-space:nowrap; padding:6px 10px;
  border:1px solid var(--line); border-radius:6px; } header .back:hover { color:var(--gold-hi); border-color:var(--gold); }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; }
.tile { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
.tile b { display:block; font:600 26px/1.15 var(--num); margin:2px 0; } .tile span { color:var(--muted); font-size:12px; }
.cols { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
@media (max-width:760px) { .cols { grid-template-columns:1fr; } .game h1 { font-size:34px; } }
.box { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
ul { margin:0; padding:0; list-style:none; }
li { margin:6px 0; padding-left:12px; border-left:2px solid var(--line); }
.went li { border-left-color:var(--good); } .work li { border-left-color:var(--warn); }
.pos { color:var(--good); } .neg { color:var(--bad); }
table { width:100%; border-collapse:collapse; }
td, th { padding:7px 8px; border-bottom:1px solid var(--line); text-align:left; }
tr:last-child td { border-bottom:0; }
th { color:var(--faint); font-weight:600; font-size:11px; }
td.n, th.n { text-align:right; font-family:var(--num); font-size:15px; } th.n { font-family:var(--ui); font-size:11px; }
.teamrow:hover td { background:var(--raised); } .teamrow a { font-weight:600; }
.dmg { display:block; height:3px; border-radius:2px; background:var(--gold); margin:3px 0 0 auto; opacity:.8; }
svg text { fill:var(--muted); font:11px var(--num); } .chart { width:100%; height:auto; display:block; }
.player { border-top:1px solid var(--line); margin-top:28px; padding-top:22px; }
a { color:var(--text); text-decoration:none; } a:hover { color:var(--gold-hi); }
a:focus-visible { outline:2px solid var(--gold); outline-offset:2px; border-radius:4px; }
.review { border-left:3px solid var(--gold, #c8aa6e); } .review b { font-size:16px; } .review p { margin:8px 0 0; } .review .summary { margin:0 0 12px; } .verdict { margin:12px 0 22px; } .verdict p { margin:8px 0 0; } .verdict a { color:inherit; text-decoration:none; } .review + .cols { margin-top:12px; } .review .next { color:var(--muted); }
.mapbox { max-width:520px; } .mapbox svg { border-radius:6px; } .mapbox .sub { margin-top:8px; }
.ours { color:var(--blue); } .theirs { color:var(--bad); }
.icon { width:24px; height:24px; border-radius:5px; vertical-align:middle; margin-right:8px; }
"""


def _clock(seconds: float) -> str:
    s = int(max(0, seconds))
    return f"{s // 60}:{s % 60:02d}"


def _signed(v: int, unit: str = "") -> str:
    cls = "pos" if v > 0 else "neg" if v < 0 else ""
    return f'<span class="{cls}">{v:+d}{unit}</span>'


def _name(info, cid: int) -> str:
    try:
        return info.name(cid)
    except Exception:  # noqa: BLE001
        return f"#{cid}"


def _icon(info, cid: int) -> str:
    url = getattr(info, "icon_url", lambda _c: None)(cid)
    return f'<img class="icon" src="{escape(url)}" alt="">' if url else ""


def _objective_label(o) -> str:
    title = OBJECTIVE_TITLE.get(o.kind, o.kind)
    detail = "" if o.kind == "elder" else o.detail   # the elder's detail is "Elder" again
    return f"{title} {detail}".strip()


def _gold_chart(r: MatchReport) -> str:
    vals = r.team_gold_diff or [0]
    w, h, pad = 720, 230, 26
    top = max(1000, -(-max(abs(v) for v in vals) // 1000) * 1000)   # rounded up, so the axis label is exact
    step = (w - 2 * pad) / max(1, len(vals) - 1)
    mid = h / 2
    y = lambda v: mid - (v / top) * (mid - pad)  # noqa: E731
    pts = " ".join(f"{pad + i * step:.1f},{y(v):.1f}" for i, v in enumerate(vals))
    area = f"{pad:.1f},{mid:.1f} {pts} {pad + (len(vals) - 1) * step:.1f},{mid:.1f}"
    marks = []
    for o in r.objectives:
        if o.kind in ("tower", "inhibitor"):
            continue
        x = pad + (o.time / 60) * step
        colour = "var(--blue)" if o.ours else "var(--bad)"
        label = f"{_clock(o.time)} {_objective_label(o)}"
        marks.append(f'<circle cx="{x:.1f}" cy="{h - 9}" r="5" fill="{colour}"><title>{escape(label)}</title></circle>')
    ticks = "".join(f'<text x="{pad + m * step:.1f}" y="{mid + 14:.0f}">{m}\'</text>'
                    for m in range(5, len(vals), 5))
    return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="Team gold difference">'
            f'<defs><clipPath id="up"><rect width="{w}" height="{mid}"/></clipPath>'
            f'<clipPath id="down"><rect y="{mid}" width="{w}" height="{mid}"/></clipPath></defs>'
            f'<polygon points="{area}" fill="var(--blue)" opacity=".18" clip-path="url(#up)"/>'
            f'<polygon points="{area}" fill="var(--bad)" opacity=".18" clip-path="url(#down)"/>'
            f'<line x1="{pad}" x2="{w - pad}" y1="{mid}" y2="{mid}" stroke="rgba(255,255,255,.18)"/>'
            f'<text x="{pad}" y="14">+{top / 1000:.0f}k your team</text>'
            f'<text x="{pad}" y="{h - 22}">-{top / 1000:.0f}k</text>'
            f'{ticks}<polyline class="gold" fill="none" stroke="var(--gold)" stroke-width="2.5" '
            f'stroke-linejoin="round" points="{pts}"/>'
            f'{"".join(marks)}</svg>')


def _map(r: MatchReport, info) -> str:
    size = 512
    xy = lambda p: (p[0] / MAP_MAX * size, size - p[1] / MAP_MAX * size)  # noqa: E731
    url = getattr(info, "map_url", "")
    parts = [f'<image href="{escape(url)}" width="{size}" height="{size}" opacity="0.85"/>' if url else
             f'<rect width="{size}" height="{size}" fill="#16202a"/>']
    for t in r.takedowns:
        x, y = xy(t.xy)
        tip = f"{_clock(t.time)} {'kill' if t.kill else 'assist'}: {_name(info, t.victim)}"
        parts.append(f'<circle class="takedown" cx="{x:.0f}" cy="{y:.0f}" r="7" fill="#5acd78" stroke="#0b0f14">'
                     f'<title>{escape(tip)}</title></circle>')
    for d in r.deaths:
        x, y = xy(d.xy)
        tip = f"{_clock(d.time)} died to {_name(info, d.killer) if d.killer else 'a turret / minions'}"
        if d.by_jungler:
            tip += " (their jungler came)"
        parts.append(f'<g class="death"><title>{escape(tip)}</title>'
                     f'<path d="M{x - 7:.0f},{y - 7:.0f} L{x + 7:.0f},{y + 7:.0f} M{x + 7:.0f},{y - 7:.0f} '
                     f'L{x - 7:.0f},{y + 7:.0f}" stroke="#eb5f50" stroke-width="4"/></g>')
    return f'<svg class="chart" viewBox="0 0 {size} {size}" role="img" aria-label="Map">{"".join(parts)}</svg>'


def _player_section(r: MatchReport, info) -> str:
    """One player's part of the page: header, numbers, against their opponent, notes, their map, their jungle."""
    me, champ = r.me, _name(info, r.me.champion_id)
    role = ROLE_TITLE.get(me.role, me.role.title())
    big = getattr(info, "icon_url", lambda _c: None)(me.champion_id)
    who = f" · {escape(r.name)}" if r.name else ""
    result = '<span class="win">Win</span>' if r.win else '<span class="loss">Loss</span>'
    kda = (me.kills + me.assists) / max(1, me.deaths)
    head = (f'<header>{f"<img src={chr(39)}{escape(big)}{chr(39)} alt={chr(39)}{chr(39)}>" if big else ""}<div>'
            f'<h1>{escape(champ)}</h1><div class="sub">{escape(role)}{who} · {result}</div></div>'
            f'<a class="back" href="#teams">↑ All players</a></header>')
    tiles = [("KDA", f"{me.kills}/{me.deaths}/{me.assists}", f"{kda:.2f} ratio"),
             ("CS", f"{me.cs}", f"{me.cs / r.minutes:.1f} per minute"),
             ("Gold", f"{me.gold / 1000:.1f}k", f"{me.gold / r.minutes:.0f} per minute"),
             ("Damage", f"{r.damage_share:.0%}", f"{me.damage / 1000:.1f}k to champions"),
             ("Kill participation", f"{r.kill_participation:.0%}", "of the team's kills"),
             ("Vision", f"{me.vision}", f"{me.vision / r.minutes:.1f} per minute")]
    tiles_html = "".join(f'<div class="tile"><span>{escape(a)}</span><b>{escape(b)}</b><span>{escape(c)}</span></div>'
                         for a, b, c in tiles)
    versus = ""
    if r.opponent:
        rows = "".join(
            f"<tr><td>{label}</td><td class='n'>{_signed(d.gold)}</td><td class='n'>{_signed(d.cs)}</td>"
            f"<td class='n'>{_signed(d.xp)}</td><td class='n'>{_signed(d.level)}</td></tr>"
            for label, d in (("10:00", r.at10), ("15:00", r.at15)) if d)
        versus = (f"<h2>Against the lane opponent</h2><div class='box'>{_icon(info, r.opponent.champion_id)}"
                  f"{escape(_name(info, r.opponent.champion_id))}<table><tr><th>Time</th><th class='n'>Gold</th><th class='n'>CS</th>"
                  f"<th class='n'>XP</th><th class='n'>Level</th></tr>{rows}</table></div>")
    praise = "".join(f"<li>{escape(t)}</li>" for t in r.praise) or "<li class='sub'>Nothing stood out this time</li>"
    tips = "".join(f"<li>{escape(t)}</li>" for t in r.tips) or "<li class='sub'>Nothing to fix this time</li>"
    review = ""
    if getattr(r, "review", None):
        v = r.review
        points = lambda items: "".join(f"<li>{escape(t)}</li>" for t in items)  # noqa: E731
        lists = ""
        if v.did_well or v.to_fix:
            lists = ("<div class='cols'>"
                     + (f"<div class='box went'><h2>Did well</h2><ul>{points(v.did_well)}</ul></div>" if v.did_well else "")
                     + (f"<div class='box work'><h2>To fix</h2><ul>{points(v.to_fix)}</ul></div>" if v.to_fix else "")
                     + "</div>")
        review = ("<h2>Claude's review" + (f" · “{escape(v.title)}”" if v.title else "") + "</h2><div class='box review'>"
                  + (f"<p class='summary'>{escape(v.summary)}</p>" if v.summary else "")
                  + (f"<div class='sub'>One thing to fix</div><b>{escape(v.fix)}</b>" if v.fix else "")
                  + (f"<p>{escape(v.why)}</p>" if v.why else "")
                  + (f"<p class='next'>Next game: {escape(v.next_game)}</p>" if v.next_game else "")
                  + f"</div>{lists}")
    notes = (f"{review}<h2>Notes</h2><div class='cols'><div class='box went'><h2>What went well</h2><ul>{praise}</ul></div>"
             f"<div class='box work'><h2>What to work on</h2><ul>{tips}</ul></div></div>")
    jungle = ""
    if r.jungle:
        jg = r.jungle
        opp = f" (their jungler: {jg.opponent_camps})" if jg.opponent_camps is not None else ""
        split = (f" · own jungle {jg.own_camps}, enemy jungle {jg.enemy_camps}" if jg.own_camps is not None else "")
        lanes = "".join(f"<tr><td>{lane}</td><td class='n'>{r.ganks.get(lane, 0)}</td></tr>" for lane in ("TOP", "MID", "BOT"))
        jungle = (f"<h2>Gank map</h2><div class='cols'><div class='box'>Jungle camps: <b>{jg.camps}</b>{escape(opp)}"
                  f"{escape(split)}</div><div class='box'><table><tr><th>Lane takedowns before 15:00</th><th></th>"
                  f"</tr>{lanes}</table></div></div>")
    game_map = (f"<h2>Kills and deaths on the map</h2><div class='box mapbox'>{_map(r, info)}"
                f"<div class='sub'>green: takedowns · red: deaths (hover for details)</div></div>")
    return (f'<section class="player" id="p{me.participant_id}">{head}<div class="tiles">{tiles_html}</div>'
            f"{versus}{notes}{game_map}{jungle}</section>")


def render_html(r: MatchReport, info, players: dict | None = None) -> str:
    """The page for report `r` (the player this report is for); with `players` (participant id -> report) every
    player gets a section, opened by clicking their row in the team tables (theirs shows first: `r`'s)."""
    players = dict(players or {r.me.participant_id: r})
    players.setdefault(r.me.participant_id, r)
    queue = QUEUES.get(r.queue_id, r.game_mode.title())
    result = '<span class="win">VICTORY</span>' if r.win else '<span class="loss">DEFEAT</span>'
    champ = _name(info, r.me.champion_id)
    role = ROLE_TITLE.get(r.me.role, r.me.role.title())
    top = (f"<div class='game'><h1>{result}</h1><div class='sub'>{escape(champ)} · {escape(role)} · {escape(queue)}"
           f" · {_clock(r.duration_s)} · {escape(r.created[:10])}</div></div>")
    objective_rows = "".join(
        f"<tr><td class='n'>{_clock(o.time)}</td><td>{escape(_objective_label(o))}</td>"
        f"<td class='{'ours' if o.ours else 'theirs'}'>{'Your team' if o.ours else 'Enemy'}</td>"
        f"<td class='sub'>{'you took part' if o.involved else ''}</td></tr>" for o in r.objectives)

    most = max([ln.damage for ln in r.allies + r.enemies] or [1]) or 1

    def team(lines, title):
        body = "".join(
            f'<tr class="teamrow"><td><a href="#p{ln.participant_id}">{_icon(info, ln.champion_id)}'
            f"{escape(_name(info, ln.champion_id))}</a>"
            f"<div class='sub'>{escape(players[ln.participant_id].name) if ln.participant_id in players else ''}</div></td>"
            f"<td>{escape(ROLE_TITLE.get(ln.role, ln.role.title()))}</td><td class='n'>{ln.kills}/{ln.deaths}/{ln.assists}</td>"
            f"<td class='n'>{ln.cs}</td><td class='n'>{ln.damage / 1000:.1f}k"
            f"<span class='dmg' style='width:{max(4, round(ln.damage / most * 100))}%'></span></td>"
            f"<td class='n'>{ln.vision}</td></tr>"
            for ln in lines)
        return (f"<div class='box'><h2>{title}</h2><table><tr><th>Champion · click for their notes</th><th>Role</th>"
                f"<th class='n'>KDA</th><th class='n'>CS</th><th class='n'>Damage</th><th class='n'>Vision</th></tr>{body}</table></div>")

    sections = "".join(_player_section(players[pid], info) for pid in sorted(players))
    verdict = ""
    if getattr(r, "verdict", None):
        v = r.verdict

        def who(pid, label, why, css):
            if pid not in players:
                return ""
            ln = players[pid].me
            return (f"<div class='box {css}'><div class='sub'>{label}</div><a href='#p{pid}'>{_icon(info, ln.champion_id)}"
                    f"<b>{escape(_name(info, ln.champion_id))}</b></a> <span class='sub'>{ln.kills}/{ln.deaths}/{ln.assists}"
                    f"</span><p>{escape(why)}</p></div>")

        verdict = ("<h2>Claude's verdict</h2>"
                   + (f"<div class='box review'><b>{escape(v.headline)}</b></div>" if v.headline else "")
                   + f"<div class='cols verdict'>{who(v.carried, 'Carried', v.carried_why, 'went')}"
                     f"{who(v.fed, 'Fed', v.fed_why, 'work')}</div>")
    default = (f".player {{ display:none; }} .player:target {{ display:block; }} "
               f"main:not(:has(.player:target)) #p{r.me.participant_id} {{ display:block; }}")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{escape(champ)} {'win' if r.win else 'loss'} · Feeder.io</title>"
            f"<style>{CSS}{default}</style></head><body><main>"
            f"{top}{verdict}<div class='cols' id=\"teams\">{team(r.allies, 'Your team')}{team(r.enemies, 'Enemy team')}</div>"
            f"{sections}"
            f"<h2>Team gold difference</h2><div class='box'>{_gold_chart(r)}</div>"
            f"<h2>Objectives</h2><div class='box'><table><tr><th>Time</th><th>Objective</th><th>Taken by</th>"
            f"<th></th></tr>{objective_rows}</table></div>"
            f"</main></body></html>")

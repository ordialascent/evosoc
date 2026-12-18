"""Render the evosoc site from the results data.

    python site/build.py [--data data] [--out _site]

Reads data/contestants/*.json and data/matches/*.json and writes static HTML.
No dependencies beyond the standard library.
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from evosoc.world import make_world  # noqa: E402

# The show moves on (a team turn or a match day) every morning at this time; the site counts
# down to it and shows "on air now" until the next change lands on main.
UPDATE_HOUR = 5
UPDATE_TZ = "Europe/Berlin"
UPDATE_MAX_HOURS = 12  # after this long without a change, count down to the next one

PREVIEW_SEED = 7  # a training map, shown before the first match
TEAMS = {
    "centralizers": "The Control Room",
    "decentralizers": "The Free Agents",
}
# "Meet the teams": who each team is, in the host's words, and the line they live by.
TEAM_INFO = {
    "centralizers": {
        "intro": ("The Control Room has a government. It hears from every citizen, every single day, "
                  "and writes the law: where to go, when to have kids, who pays tax and who gets help. "
                  "One law for all with no exceptions. They believe a nation "
                  "survives when somebody looks after the whole."),
        "quote": "Left alone, everybody grabs. Somebody has to plan.",
    },
    "decentralizers": {
        "intro": ("The Free Agents have no government at all. Every creature carries its own little "
                  "rulebook in its genes, looks out for itself and changes its mind when it wants to. "
                  "Kids inherit their parents' habits, but never quite exactly. They believe a nation "
                  "survives when nobody has to wait for permission."),
        "quote": "Nobody knows enough to run everybody. So nobody does.",
    },
}
TICKER_IDLE = [
    "Season 1 is coming",
    "The sugar is growing",
    "The world always ends",
    "Last nation standing wins",
    "Stick around",
]
TICKER_ENTRANTS = [
    "Round 1 is coming",
    "A challenger has entered",
    "The world always ends",
    "Last nation standing wins",
    "Stick around",
]


def load_dir(path: Path) -> list[dict]:
    if not path.is_dir():
        return []
    return [json.loads(p.read_text()) for p in sorted(path.glob("*.json"))]


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def bold(text: str) -> str:
    """Turn **text** into <strong>text</strong> in already-escaped text."""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def contestant_card(c: dict) -> str:
    team = c.get("team", "")
    cry = f'<p class="cry">“{esc(c["battle_cry"])}”</p>' if c.get("battle_cry") else ""
    return (
        f'<article class="card {esc(team)}" id="{esc(c["id"])}">'
        f'<p class="team">{esc(TEAMS.get(team, team))}</p>'
        f'<h3>{esc(c["name"])} <span class="ver">v{esc(c["version"])}</span></h3>'
        f'<p>{esc(c["idea"])}</p>{cry}</article>'
    )


TEAM_ORDER = ("centralizers", "decentralizers")
LOGS = {"centralizers": "control-room.html", "decentralizers": "free-agents.html"}


def sides(m: dict, teams: dict[str, str]) -> dict[str, str]:
    """side ("a"/"b") -> team, for a match record."""
    return {side: teams.get(cid, "") for side, cid in m["contestants"].items()}


def pct(x) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def costs(m: dict, side: str) -> dict:
    """Averages over the maps a nation played: what its way of life cost."""
    rows = [r for r in (m.get("summary") or {}).get(side, []) if r.get("survived") is not None]
    get = lambda k: mean(r.get(k) for r in rows)  # noqa: E731
    return {"survived": get("survived"), "creature_ticks": get("creature_ticks"),
            "peak_population": get("peak_population"), "lasted": get("lasted"),
            "births": get("births"), "mean_lifespan": get("mean_lifespan"),
            "starved_share": get("starved_share"), "hungry_share": get("hungry_share"),
            "peak_treasury": get("peak_treasury"), "peak_piles": get("peak_piles")}


def last_deaths(m: dict, side: str) -> list:
    """Per map, the tick the nation's last member died (shown, not scored; since rules 2.3)."""
    return [r.get("lasted") for r in (m.get("summary") or {}).get(side, [])]


def has_cutoff(m: dict) -> bool:
    """Scored under rules 2.3 or later: a nation counts only while it can still have children."""
    return any(v is not None for s in "ab" for v in last_deaths(m, s))


CUTOFF_NOTE = ("Dashed line: the nation can no longer have children, and its score stops there. "
               "Grey: members still alive after that, not scored.")


def num(x, digits=0) -> str:
    return "–" if x is None else f"{x:,.{digits}f}"


def cost_panel(m: dict, names: dict, side_team: dict) -> str:
    c = {side: costs(m, side) for side in ("a", "b")}
    if not any(c["a"].values()):
        return ""
    rows = [("Ticks survived", "survived", num)]
    if has_cutoff(m):
        rows = [("Ticks able to have children (the score)", "survived", num),
                ("Last member died (tick, not scored)", "lasted", num)]
    rows += [("Lives lived (creature-ticks)", "creature_ticks", num),
            ("Biggest population", "peak_population", num),
            ("Children born", "births", num), ("Average lifespan", "mean_lifespan", num),
            ("Deaths by hunger", "starved_share", pct), ("Hungry creature-ticks", "hungry_share", pct)]
    if any(side_team[s] == "centralizers" for s in "ab") and c["a"]["peak_treasury"] is not None:
        rows.append(("Biggest treasury", "peak_treasury", num))
    if any(c[s]["peak_piles"] is not None for s in "ab"):  # rules 3.0: sugar lying on the land
        rows.append(("Most sugar lying in piles", "peak_piles", num))
    head = "".join(f'<th class="{esc(side_team[s])}">{esc(names[s])}</th>' for s in "ab")
    body = "".join(
        f"<tr><th>{label}</th>" + "".join(
            f"<td>{fmt(c[s][key]) if not (key == 'peak_treasury' and side_team[s] != 'centralizers') else '–'}</td>"
            for s in "ab") + "</tr>"
        for label, key, fmt in rows)
    return (f'<details class="fold costs"><summary>The cost (average per map)</summary>'
            f'<table><thead><tr><th></th>{head}</tr></thead><tbody>{body}</tbody></table></details>')


def race_chart(m: dict, side_team: dict) -> str:
    """Every map as a pair of bars: how long each nation lasted."""
    maps = m.get("maps") or []
    if not maps:
        return ""
    last = {s: last_deaths(m, s) for s in "ab"}
    top = max([max(x["a"], x["b"]) for x in maps] + [v or 0 for s in "ab" for v in last[s]]) or 1
    n, w, h = len(maps), 10, 60
    bars, after = [], False
    for i, x in enumerate(maps):
        for j, s in enumerate("ab"):
            v = max(0, x[s])
            bh = h * v / top
            win = " win" if x["winner"] == s else ""
            end = last[s][i] if i < len(last[s]) else None
            tip = (f"map {i + 1}: could have children for {v:,} ticks; last member died at tick {end:,}"
                   if end is not None else f"map {i + 1}: {v:,} ticks")
            bars.append(f'<rect class="{esc(side_team[s])}{win}" x="{i * w + 1 + j * 4}" '
                        f'y="{h - bh:.1f}" width="4" height="{bh:.1f}"><title>{tip}</title></rect>')
            if end is not None and end > v:  # still alive, but no longer scored
                eh = h * (end - v) / top
                after = True
                bars.append(f'<rect class="after" x="{i * w + 1 + j * 4}" y="{h - bh - eh:.1f}" '
                            f'width="4" height="{eh:.1f}"><title>{tip} (not scored)</title></rect>')
    note = ('<p class="racenote">Bright bars: how long each nation could still have children. '
            'Grey tips: members still alive after that, not scored.</p>' if after else "")
    return (f'<svg class="race" viewBox="0 0 {n * w} {h + 1}" preserveAspectRatio="none" role="img" '
            f'aria-label="Ticks survived on each of the {n} maps, side by side">{"".join(bars)}'
            f'<line x1="0" x2="{n * w}" y1="{h + .5}" y2="{h + .5}"/></svg>{note}')


def moment(m: dict, names: dict, rep: dict | None) -> tuple[str, int] | None:
    """The moment of the match, found automatically in the photo-finish replay:
    its line and its tick."""
    pf = m.get("photo_finish")
    if not pf:
        return None
    where = f"Map {pf['map']}"
    if rep:
        crash = None  # the biggest fall in 50 ticks, if it is a big share of the nation's peak
        for s in "ab":
            pop = rep[s]["series"]["population"]
            peak = max(pop, default=0)
            for t in range(50, len(pop)):
                drop = pop[t - 50] - pop[t]
                if drop >= 0.4 * peak and (crash is None or drop > crash[0]):
                    crash = (drop, s, t, pop[t - 50], pop[t])
        if crash:
            drop, s, t, before, after = crash
            return (f"{where}, tick {t:,}: {names[s]} went from {before:,} to {after:,} "
                    f"creatures in 50 ticks."), t
        pa, pb = rep["a"]["series"]["population"], rep["b"]["series"]["population"]
        lead, last = None, None
        for t in range(min(len(pa), len(pb))):
            now = "a" if pa[t] > pb[t] else "b" if pb[t] > pa[t] else lead
            if lead and now != lead:
                last = (t, now)
            lead = now
        if last and last[0] > 0:
            t, s = last
            return f"{where}, tick {t:,}: {names[s]} took the lead in numbers and never gave it back.", t
    if pf["winner"]:
        w = pf["winner"]
        lose = "b" if w == "a" else "a"
        if has_cutoff(m):
            return (f"{where}, tick {pf[lose]:,}: {names[lose]} could no longer have children. "
                    f"{names[w]} could for {pf['margin']:,} ticks more."), pf[lose]
        return (f"{where}, tick {pf[lose]:,}: the last of {names[lose]} died. "
                f"{names[w]} held on for {pf['margin']:,} more."), pf[lose]
    return f"{where}: both nations died out at tick {pf['a']:,}.", pf["a"]


def photo(m: dict, names: dict) -> str:
    pf = m.get("photo_finish")
    if not pf:
        return ""
    ticks = f"{pf['margin']:,} tick{'s' if pf['margin'] != 1 else ''}"
    if not has_cutoff(m):
        if pf["winner"]:
            w = pf["winner"]
            return f"Map {pf['map']}: {names[w]} outlasted {names['b' if w == 'a' else 'a']} by {ticks}."
        return f"Map {pf['map']}: dead heat at tick {pf['a']:,}."
    if pf["winner"]:
        w = pf["winner"]
        line = (f"Map {pf['map']}: {names[w]} could still have children {ticks} longer than "
                f"{names['b' if w == 'a' else 'a']}.")
    else:
        line = f"Map {pf['map']}: dead heat, both could no longer have children at tick {pf['a']:,}."
    ends = [last_deaths(m, s)[pf["map"] - 1] if len(last_deaths(m, s)) >= pf["map"] else None
            for s in "ab"]
    if None not in ends:
        line += (f" Their last members died at tick {ends[0]:,} ({names['a']}) and {ends[1]:,} "
                 f"({names['b']}), but that part isn't scored.")
    return line


def pop_chart(rep: dict, side_team: dict, mark: int | None = None, finish: bool = False) -> str:
    """Population of both nations on the photo-finish map. `finish` marks where each
    nation died and shades the gap; `mark` draws a line at one tick."""
    pa, pb = rep["a"]["series"]["population"], rep["b"]["series"]["population"]
    n = max(len(pa), len(pb)) or 1
    top = max(pa + pb + [1])
    W, H = 300, 60
    x = lambda t: W * t / n  # noqa: E731
    parts = []
    # where each nation's score stops: its last tick able to have children (rules 2.3), else
    # its last tick alive; the population after that is drawn grey, not scored
    stop = {s: max(0, (rep[s]["survived"] if "lasted" in rep[s] else len(rep[s]["series"]["population"])) - 1)
            for s in "ab"}
    if finish:
        ends = sorted(stop.values())
        parts.append(f'<rect class="gap" x="{x(ends[0]):.1f}" y="0" width="{max(1, x(ends[1]) - x(ends[0])):.1f}" '
                     f'height="{H}"/>')
    for s, pop in (("a", pa), ("b", pb)):
        pts = [f"{x(t):.1f},{H - H * v / top:.1f}" for t, v in enumerate(pop)]
        parts.append(f'<polyline class="{esc(side_team[s])}" points="{" ".join(pts[:stop[s] + 1])}"/>')
        if len(pts) > stop[s] + 1:
            parts.append(f'<polyline class="after" points="{" ".join(pts[stop[s]:])}"/>')
        if finish:
            parts.append(f'<line class="end {esc(side_team[s])}" x1="{x(stop[s]):.1f}" '
                         f'x2="{x(stop[s]):.1f}" y1="0" y2="{H}"/>')
    if mark is not None:
        parts.append(f'<line class="mark" x1="{x(mark):.1f}" x2="{x(mark):.1f}" y1="0" y2="{H}"/>')
    return (f'<svg class="popchart" viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" '
            f'aria-label="Population of both nations on map {rep["map"]}, tick by tick">{"".join(parts)}</svg>')


def fold(title: str, body: str, cls: str = "") -> str:
    return f'<details class="fold {cls}"><summary>{esc(title)}</summary>{body}</details>'


def match_card(m: dict, display: dict[str, str] | None = None, teams: dict[str, str] | None = None,
               rep: dict | None = None) -> str:
    display, teams = display or {}, teams or {}
    names = {role: display.get(cid, cid) for role, cid in m["contestants"].items()}
    side_team = sides(m, teams)
    team_of = lambda s: TEAMS.get(side_team[s], "")  # noqa: E731
    winner = m.get("winner")
    if winner:
        loser = "b" if winner == "a" else "a"
        result = (f'<p class="owner {esc(side_team[winner])}">{esc(team_of(winner))}</p>'
                  f'<p class="winner {esc(side_team[winner])}">{esc(names[winner])} wins</p>'
                  f'<p class="loser">over <strong class="{esc(side_team[loser][:1])}">{esc(names[loser])}</strong>'
                  f' of {esc(team_of(loser))}</p>')
    else:
        result = (f'<p class="winner">Draw</p><p class="loser">'
                  f'<strong class="{esc(side_team["a"][:1])}">{esc(names["a"])}</strong> of {esc(team_of("a"))} vs '
                  f'<strong class="{esc(side_team["b"][:1])}">{esc(names["b"])}</strong> of {esc(team_of("b"))}</p>')
    replay = ""
    if rep:
        replay = (f'<div class="replay" data-src="replays/{m["match"]:03d}.json" '
                  f'data-a="{esc(side_team["a"])}" data-b="{esc(side_team["b"])}" '
                  f'data-na="{esc(names["a"])}" data-nb="{esc(names["b"])}">'
                  f'<p class="replay-wait">Loading the replay of map {rep["map"]}…</p></div>')
    folds = []
    if m.get("takeaway") or m.get("lesson"):
        story_body = f'<p>{esc(m["takeaway"])}</p>' if m.get("takeaway") else ""
        if m.get("lesson"):
            story_body += f'<p class="lesson"><span class="tag">What it tells us</span> {esc(m["lesson"])}</p>'
        folds.append(fold("The story", story_body))
    if m.get("decided_by") == "forfeit":
        folds.append(fold("Forfeit", f'<p>{esc(", ".join(names[s] for s in m.get("fouls", {})))} broke the rules.</p>'))
    pf = photo(m, names)
    if pf:
        chart = pop_chart(rep, side_team, finish=True) if rep else ""
        if chart and "lasted" in rep["a"]:
            chart += f'<p class="chartnote">{esc(CUTOFF_NOTE)}</p>'
        folds.append(fold("Photo finish", f"<p>{esc(pf)}</p>" + chart))
    # "Did you notice?": the host's hand-written quirk of the match, else the automatic moment.
    mo = moment(m, names, rep)
    if m.get("quirk"):
        mo = (m["quirk"], m.get("quirk_tick", mo[1] if mo else None))
    if mo:
        folds.append(fold("Did you notice?",
                          f"<p>{esc(mo[0])}</p>" + (pop_chart(rep, side_team, mark=mo[1]) if rep else "")))
    cost = cost_panel(m, names, side_team)
    if cost:
        folds.append(cost)
    how = m.get("hardship") or {}
    story = how.get("story") or how.get("name")
    ending = (f'<p class="ending"><span class="label">How the world ends:</span> '
              f'{esc(story[:1].upper() + story[1:])}.</p>' if story else "")
    for ruling in rulings(m):
        ending += (f'<p class="ending ruling"><span class="label">The House answers '
                   f'{esc(owner(TEAMS.get(ruling.get("team"), "a")))} {esc(ruling.get("on", "protest"))}:</span> '
                   f'{bold(esc(ruling["text"]))}</p>')
    teaser = f'<p class="teaser">{esc(m["teaser"])}</p>' if m.get("teaser") else ""
    if m.get("note"):  # the House's short notice on a card, e.g. a match replayed under new rules
        teaser = f'<p class="cardnote">{esc(m["note"])}</p>' + teaser
    details = (f'<p class="details-link"><a href="matches.html#match-{esc(m["match"])}">'
               f'All the numbers for match {esc(m["match"])} →</a></p>')
    return (
        f'<article class="card match" id="match-{esc(m["match"])}">'
        f'<h3 class="match-no">Match {esc(m["match"])}</h3>'
        f'{result}<p class="mapscore">maps {esc(m.get("score", ""))}</p>'
        f'{race_chart(m, side_team)}{ending}{replay}{teaser}<div class="folds">{"".join(folds)}</div>{details}</article>'
    )


SHADES = {1: "#4a3d16", 2: "#7d651c", 3: "#b8911f", 4: "#ffd23f"}   # sugar capacity 1-4


def preview_map(seed: int = PREVIEW_SEED) -> str:
    """The sugar landscape of a training map as a small SVG: yellow is sugar."""
    world = make_world(seed)
    n = world.size
    rects = []
    for i, level in enumerate(world.capacity):
        if level:
            rects.append(f'<rect x="{i % n}" y="{i // n}" width="1" height="1" '
                         f'fill="{SHADES[int(level)]}"/>')
    dots = "".join(f'<circle cx="{b.x + .5}" cy="{b.y + .5}" r=".38" fill="#f4efe6"/>'
                   for b in world.creatures)
    return (f'<svg class="map" viewBox="0 0 {n} {n}" role="img" '
            f'aria-label="A sugar map: bright yellow cells hold the most sugar">'
            f'<rect width="{n}" height="{n}" fill="#0b0a12"/>{"".join(rects)}{dots}</svg>')


def land(world, x0: int, y0: int) -> str:
    """A world's land (and its first creatures) drawn at one unit per cell from (x0, y0):
    one stroked path per sugar level, a line along each run of a row, so that even a
    100 x 100 map stays small."""
    n = world.size
    out = [f'<rect x="{x0}" y="{y0}" width="{n}" height="{n}" fill="#0b0a12"/>']
    for level, color in SHADES.items():
        runs = []
        for y in range(n):
            x = 0
            while x < n:
                if world.capacity[y * n + x] == level:
                    start = x
                    while x < n and world.capacity[y * n + x] == level:
                        x += 1
                    runs.append(f"M{x0 + start} {y0 + y}.5h{x - start}")
                else:
                    x += 1
        out.append(f'<path stroke="{color}" d="{"".join(runs)}"/>')
    dots = "".join(f"M{x0 + b.x}.2 {y0 + b.y}.5h.6" for b in world.creatures)
    out.append(f'<path stroke="#f4efe6" stroke-width=".6" d="{dots}"/>')
    return "".join(out)


WORLDS_SEEDS = (99, 24, 66)   # training maps of 63 x 63, 80 x 80 and 100 x 100 (rules 4.0)


def worlds_diagram() -> str:
    """Before and after "no two worlds alike", drawn to scale: until match 6 every map was the
    same 50 x 50 world; from match 7 each draws its own, here three real training maps."""
    classic = make_world(PREVIEW_SEED, rules="3.0")
    worlds = [make_world(seed) for seed in WORLDS_SEEDS]
    base = 118                     # the maps stand on one line, to show their true sizes
    parts = ['<text x="0" y="10">Until match 6</text>', land(classic, 0, base - classic.size),
             '<text class="small" x="0" y="128">50 × 50</text>',
             '<text class="small" x="0" y="138">250 creatures</text>',
             '<text x="66" y="10">From match 7: each map its own world</text>']
    x = 66
    for w in worlds:
        parts.append(land(w, x, base - w.size))
        parts.append(f'<text class="small" x="{x}" y="128">{w.size} × {w.size}</text>')
        parts.append(f'<text class="small" x="{x}" y="138">{len(w.creatures):,} creatures</text>')
        x += w.size + 6
    sizes = ", ".join(f"{w.size} by {w.size} with {len(w.creatures):,} creatures" for w in worlds)
    return (f'<svg class="worlds" viewBox="0 0 {x - 6} 140" role="img" aria-label="Until match 6 every '
            f'map was the same 50 by 50 world with 250 creatures. From match 7 every map draws its own '
            f'world, drawn here to scale: {sizes}.">{"".join(parts)}</svg>')


def meet_the_teams() -> str:
    """Two team buttons and one box: click a team to open it, the other to swap, again to close."""
    buttons, panels = [], []
    for team, info in TEAM_INFO.items():
        buttons.append(
            f'<button type="button" class="team-pick {team}" aria-expanded="false" '
            f'aria-controls="team-{team}">{esc(TEAMS[team])}</button>')
        panels.append(
            f'<div class="team-panel {team}" id="team-{team}" hidden>'
            f'<p>{esc(info["intro"])}</p>'
            f'<p class="motto">“{esc(info["quote"])}”</p></div>')
    return f'<div class="team-picks">{"".join(buttons)}</div>{"".join(panels)}'


def score(matches: list[dict], teams: dict[str, str]) -> dict[str, int]:
    total = {"centralizers": 0, "decentralizers": 0}
    for m in matches:
        w = m.get("winner")
        if w and teams.get(m["contestants"][w]) in total:
            total[teams[m["contestants"][w]]] += 1
    return total


def load_replays(data: Path) -> dict[int, dict]:
    path = data / "replays"
    if not path.is_dir():
        return {}
    out = {}
    for p in sorted(path.glob("*.json")):
        rep = json.loads(p.read_text())
        out[rep["match"]] = rep
    return out


def premiere() -> str:
    world = make_world(PREVIEW_SEED)
    return (
        '<p class="kicker">Coming up: Season 1</p>'
        '<h2 class="headline">This is the world</h2>'
        f'{preview_map()}'
        f"<p>{world.size} by {world.size} fields of sugar. The bright ones are the richest. "
        f"{len(world.creatures):,} creatures wake up on it, hungry. Then the world starts to end, "
        "and nobody is told how.</p>"
        "<p>Both teams are in the garage building their first nation.</p>"
    )


# Verbs for each team name ("The Control Room brings", "The Free Agents bring").
VERB = {"centralizers": {"s": "s", "is": "is"}, "decentralizers": {"s": "", "is": "are"}}
DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def day(stamp: str) -> str:
    """'2026-11-30T12:10:00Z' -> 'MON 30 NOV 2026' (the date only, UTC)."""
    try:
        d = datetime.date.fromisoformat(stamp[:10])
    except (TypeError, ValueError):
        return ""
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def events(contestants: list[dict], matches: list[dict], protests: list[dict],
           notices: list[dict] | None = None) -> list[dict]:
    """Everything that happened, oldest first: arrivals, matches, protests and the House's
    notices (a new complication, say)."""
    out = [{"kind": "contestant", "when": c.get("arrived", ""), "c": c}
           for c in contestants if c.get("team") in TEAMS]
    out += [{"kind": "match", "when": m.get("date", ""), "m": m} for m in matches]
    out += [{"kind": "protest", "when": p.get("date", ""), "p": p}
            for p in protests if p.get("team") in TEAMS]
    out += [{"kind": "notice", "when": n.get("date", ""), "n": n} for n in notices or []]
    rank = {"contestant": 0, "protest": 1, "notice": 2, "match": 3}
    out.sort(key=lambda e: (e["when"], rank[e["kind"]]))
    return out


def entry_title(e: dict, round_teams: set[str]) -> str:
    """The headline of a log entry. `round_teams`: teams that entered earlier in the
    same round (since the last match)."""
    if e["kind"] == "match":
        return f'Match {e["m"]["match"]}'
    if e["kind"] == "notice":
        return e["n"].get("headline") or e["n"].get("title", "The House")
    if e["kind"] == "protest":
        t = e["p"]["team"]
        return f'Protest! {TEAMS[t]} cr{"ies" if VERB[t]["s"] else "y"} foul'
    c, t = e["c"], e["c"]["team"]
    who = f'{c["name"]} v{c["version"]}'
    act = f'{TEAMS[t]} bring{VERB[t]["s"]} {who}' if c["version"] == 1 else \
        f'{TEAMS[t]} {VERB[t]["is"]} back with {who}'
    if t in round_teams:
        return f"{TEAMS[t]} also enter{VERB[t]['s']} {who}"
    if round_teams:
        return f"Both nations are in! {act}"
    return f"First challenger: {act}" if c["version"] == 1 else act


def owner(name: str) -> str:
    """The possessive: The Free Agents\u2019, The Control Room\u2019s."""
    return name + ("\u2019" if name.endswith("s") else "\u2019s")


def rulings(m: dict) -> list[dict]:
    """The House's answers on a match card: one ruling, or a list of them (one per team)."""
    r = m.get("ruling") or []
    return [x for x in (r if isinstance(r, list) else [r]) if x.get("text")]


def protest_card(p: dict, matches: list[dict]) -> str:
    t, n = p["team"], p.get("after_match", 0) + 1
    answered = any(m["match"] == n and any(r.get("team") == t for r in rulings(m)) for m in matches)
    note = (f'<a href="#match-{n}">The House answered it in match {n}.</a>' if answered
            else f"The House reads it before match {n}.")
    return (f'<article class="card protest {esc(t)}"><p class="team">{esc(TEAMS[t])} protest</p>'
            f'<p class="quote">“{esc(p.get("text", ""))}”</p><p class="loser">{note}</p></article>')


def place_diagram() -> str:
    """Before and after "sugar has a place", as a loop: the treasury's sugar vanishes on one
    side of the map and appears on the other; then a creature carries sugar onto a pile and
    leaves it, and another walks onto the pile and picks it up."""
    def grid(x0):
        return "".join(f'<rect class="cell" x="{x0 + 8 * i}" y="{32 + 8 * j}" width="7" height="7"/>'
                       for i in range(15) for j in range(5))
    return (
        '<svg class="place" viewBox="0 0 280 104" role="img" aria-label="Before: sugar vanishes '
        'from one creature and appears with another across the map in the same tick. After: a '
        'creature carries sugar onto a pile and leaves it there; another creature walks onto the '
        'pile and picks it up.">'
        '<text x="2" y="12">Until match 4</text>'
        f'{grid(0)}<rect class="c" x="0" y="48" width="7" height="7"/><rect class="c" x="112" y="48" width="7" height="7"/>'
        '<path class="arc" d="M4 47 C 30 16, 90 16, 115 47"/><text class="small poof" x="50" y="21">poof!</text>'
        '<rect class="sug tele" x="2" y="50" width="3" height="3"/>'
        '<text class="small" x="0" y="84">the treasury: sugar jumps</text>'
        '<text class="small" x="0" y="94">across the map</text>'
        '<text x="152" y="12">From match 5</text>'
        f'{grid(152)}<rect class="pile" x="208" y="48" width="7" height="7"/>'
        '<rect class="sug full" x="210" y="50" width="3" height="3"/>'
        '<rect class="any wa" x="256" y="64" width="7" height="7"/><rect class="sug da" x="258" y="66" width="3" height="3"/>'
        '<rect class="any wb" x="208" y="32" width="7" height="7"/><rect class="sug db" x="210" y="34" width="3" height="3"/>'
        '<text class="small" x="152" y="84">a pile: whoever stands on it</text>'
        '<text class="small" x="152" y="94">can drop or pick up sugar</text>'
        '</svg>')


def notice_card(n: dict) -> str:
    """The House's notice in the log: small like the other non-match entries, with a button
    that opens the full explainer (text, the animated diagram, the rules) in a pop-up."""
    paras = "".join(f"<p>{bold(esc(t))}</p>" for t in n.get("text", []))
    items = "".join(f"<li>{bold(esc(t))}</li>" for t in n.get("rules", []))
    after = "".join(f"<p>{bold(esc(t))}</p>" for t in n.get("after", []))
    visual = {"place": place_diagram, "worlds": worlds_diagram}.get(n.get("visual"), str)()
    link = (f'<p class="details-link"><a href="{esc(n["link"])}">{esc(n.get("link_text", "The rules"))} →</a></p>'
            if n.get("link") else "")
    kicker = f'<p class="team">{esc(n["kicker"])}</p>' if n.get("kicker") else ""
    summary = n.get("summary") or (n.get("text") or [""])[0]
    title = esc(n.get("title", ""))
    full = (f'<dialog class="explainer" aria-label="{title}" onclick="if(event.target===this)this.close()">'
            f'<div class="explainer-body">{kicker}<h3 tabindex="-1" autofocus>{title}</h3>{paras}{visual}'
            f'{f"<ul>{items}</ul>" if items else ""}{after}{link}'
            '<form method="dialog"><button class="see close">Close</button></form></div></dialog>')
    return (f'<article class="card notice">{kicker}<h3>{title}</h3><p>{bold(esc(summary))}</p>'
            '<button class="see" type="button" onclick="this.nextElementSibling.showModal()">'
            f'See details</button>{full}</article>')


def garage(contestants: list[dict], matches: list[dict]) -> tuple[dict | None, int, list[str]]:
    """The last match, the number of the next one, and the teams still in the garage."""
    last = max(matches, key=lambda m: m["match"], default=None)
    n = last["match"] + 1 if last else 1
    since = last.get("date", "") if last else ""
    ready = {c["team"] for c in contestants if c.get("team") in TEAMS and c.get("arrived", "") > since}
    return last, n, [t for t in TEAM_ORDER if t not in ready]


def up_next(contestants: list[dict], matches: list[dict]) -> str:
    """What the show is waiting for: the next match, and who is still in the garage."""
    last, n, waiting = garage(contestants, matches)
    if not waiting:
        what = f"Match {n}: both nations are ready. The House decides how the world ends."
        wait = ""
    else:
        what = (f"Match {n}, as soon as both nations are back from the garage." if last
                else f"Match {n}, as soon as both nations have entered.")
        wait = ('<p class="wait">Still in the garage: ' +
                " · ".join(f'<strong class="{t[0]}">{esc(TEAMS[t])}</strong>' for t in waiting) + "</p>")
    return (f'<div class="upnext"><p class="label">Coming up next</p><p>{what}</p>{wait}'
            f'<a class="jump" href="#beginning">↓ Back to the beginning</a></div>')


def show_log(contestants: list[dict], matches: list[dict], protests: list[dict],
             replays: dict[int, dict], notices: list[dict] | None = None) -> str:
    """The running log of the show, newest on top."""
    evs = events(contestants, matches, protests, notices)
    if not evs:
        return f'<section class="entry" id="beginning">{premiere()}</section>'
    teams = {c["id"]: c.get("team") for c in contestants}
    display = {c["id"]: f'{c["name"]} v{c["version"]}' for c in contestants}
    parts, round_teams = [], set()
    for i, e in enumerate(evs):
        title = entry_title(e, round_teams)
        if e["kind"] == "match":
            body = match_card(e["m"], display, teams, replays.get(e["m"]["match"]))
            round_teams = set()
        elif e["kind"] == "protest":
            body = protest_card(e["p"], matches)
        elif e["kind"] == "notice":
            body = notice_card(e["n"])
        else:
            body = contestant_card(e["c"])
            round_teams.add(e["c"]["team"])
        anchor = ' id="beginning"' if i == 0 else ""
        when = day(e["when"])
        parts.append(f'<section class="entry"{anchor}><div class="entry-head">'
                     f'{f"<time>{when}</time>" if when else ""}<h2>{esc(title)}</h2></div>{body}</section>')
    return "\n".join(reversed(parts))


def render(data: Path, replays: dict[int, dict] | None = None) -> str:
    contestants = load_dir(data / "contestants")
    matches = sorted(load_dir(data / "matches"), key=lambda m: m["match"], reverse=True)
    protests = load_dir(data / "protests")
    replays = load_replays(data) if replays is None else replays
    teams = {c["id"]: c.get("team") for c in contestants}
    total = score(matches, teams)
    entrants = [c for c in contestants if c.get("team") in TEAMS]

    if matches:
        latest = matches[0]
        ticker = [f"Match {latest['match']}: maps {latest.get('score', '')}",
                  f"{TEAMS['centralizers']} {total['centralizers']}, "
                  f"{TEAMS['decentralizers']} {total['decentralizers']}",
                  "Both teams are back in the garage", "Stick around"]
        news = [n["ticker"] for n in load_dir(data / "notices")
                if n.get("ticker") and n.get("date", "") > latest.get("date", "")]
        ticker[2:2] = news
    elif entrants:
        ticker = TICKER_ENTRANTS
    else:
        ticker = TICKER_IDLE
    ticker_html = "".join(f"<span>{esc(t)}</span>" for t in ticker * 2)

    page = (HERE / "template.html").read_text()
    for key, value in {
        "team_c": esc(TEAMS["centralizers"]),
        "team_d": esc(TEAMS["decentralizers"]),
        "score_c": str(total["centralizers"]),
        "score_d": str(total["decentralizers"]),
        "ticker": ticker_html,
        "teams": meet_the_teams(),
        "upnext": up_next(entrants, matches),
        "log": show_log(entrants, matches, protests, replays, load_dir(data / "notices")),
    }.items():
        page = page.replace("{{" + key + "}}", value)
    return page


LOG_SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · evosoc</title>
<link rel="stylesheet" href="style.css">
</head>
<body class="log">
<nav class="lognav"><a href="index.html">evosoc</a> · <a href="control-room.html">Control Room log</a> · <a href="free-agents.html">Free Agents log</a> · <a href="matches.html">Match log</a></nav>
<h1 class="logtitle">{title}</h1>
{body}
</body>
</html>
"""


def table(head: list[str], rows: list[list], cls: str = "") -> str:
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="data {cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def f3(x) -> str:
    return "–" if x is None else f"{x:.3f}"


def inside_run(team: str, m: dict, rep: dict, side: str, genes: dict | None) -> str:
    """What happened inside one nation on the photo-finish map: the Control Room's law
    changes, or the drift of the Free Agents' genes (mean ± spread)."""
    ser = rep[side]["series"]
    pop = ser["population"]
    n = max(len(rep[s]["series"]["population"]) for s in "ab") or 1
    W, H = 300, 40
    x = lambda t: W * t / n  # noqa: E731
    top = max(pop + [1])
    pts = " ".join(f"{x(t):.1f},{H - H * v / top:.1f}" for t, v in enumerate(pop))
    head = (f'<h3 id="match-{m["match"]}-inside">Match {m["match"]}, map {rep["map"]} (photo finish, '
            f'seed {rep["seed"]}): {esc(m["contestants"][side])}, {len(pop):,} ticks'
            + (f' (scored {rep[side]["survived"]:,}: able to reproduce)' if "lasted" in rep[side] else "")
            + '</h3>')
    popline = (f'<svg class="popchart inside" viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" '
               f'aria-label="Population, tick by tick"><polyline class="{esc(team)}" points="{pts}"/></svg>')
    if team == "centralizers":
        laws = ser.get("laws")
        if laws is None:
            return head + '<p class="empty">No law record for this match.</p>'
        bars = "".join(f'<rect x="{x(a):.2f}" y="0" width="{max(0.4, x(b + 1) - x(a)):.2f}" height="8"/>'
                       for a, b, _ in laws)
        strip = (f'<svg class="lawstrip" viewBox="0 0 {W} 8" preserveAspectRatio="none" role="img" '
                 f'aria-label="Ticks on which a new law came into force">{bars}</svg>')
        changes = sum(b - a + 1 for a, b, _ in laws)
        kinds = sorted({k for *_, k in laws})
        quiet = [laws[i + 1][0] - laws[i][1] - 1 for i in range(len(laws) - 1)] + [len(pop) - 1 - laws[-1][1]]
        rows = [["new laws in force", f"{changes:,} (on {changes / max(1, len(pop)):.0%} of ticks)"],
                ["first / last change", f"tick {laws[0][0]:,} / tick {laws[-1][1]:,}"],
                ["longest stretch without a change", f"{max(quiet):,} ticks"],
                ["law types", ", ".join(kinds)]]
        return (head + popline + strip + '<p class="axis"><span>tick 0</span><span>tick '
                f'{n - 1:,}</span></p>' + table(["", ""], rows, "facts")
                + '<p class="note">Top: population. Bottom: a mark on every tick on which the government '
                  'put a different law in force (it may keep a law for as long as it likes).</p>')
    log = ser.get("genes")
    if not log:
        return head + '<p class="empty">No gene record for this match.</p>'
    cells = []
    for g in [k for k in log[0] if k != "tick"]:
        lo, hi = (genes or {}).get(g, {}).get("lo"), (genes or {}).get(g, {}).get("hi")
        means = [e[g][0] for e in log]
        sds = [e[g][1] for e in log]
        if lo is None or hi is None or hi <= lo:
            lo, hi = min(mu - sd for mu, sd in zip(means, sds)), max(mu + sd for mu, sd in zip(means, sds))
            hi = hi if hi > lo else lo + 1
        y = lambda v: 30 - 30 * (min(hi, max(lo, v)) - lo) / (hi - lo)  # noqa: E731
        up = [f"{x(e['tick']):.1f},{y(mu + sd):.1f}" for e, mu, sd in zip(log, means, sds)]
        down = [f"{x(e['tick']):.1f},{y(mu - sd):.1f}" for e, mu, sd in zip(log, means, sds)][::-1]
        line = " ".join(f"{x(e['tick']):.1f},{y(mu):.1f}" for e, mu in zip(log, means))
        cells.append(f'<figure class="gene"><figcaption><b>{esc(g)}</b> {means[0]:.3g} → {means[-1]:.3g}'
                     f' <span>± {sds[-1]:.2g}</span></figcaption><svg viewBox="0 0 {W} 30" preserveAspectRatio="none" '
                     f'role="img" aria-label="{esc(g)}: mean and spread over time, scale {lo:g} to {hi:g}">'
                     f'<polygon points="{" ".join(up + down)}"/><polyline points="{line}"/></svg>'
                     f'<p class="axis"><span>{lo:g}</span><span>{hi:g}</span></p></figure>')
    return (head + popline + f'<p class="axis"><span>tick 0</span><span>tick {n - 1:,}</span></p>'
            + f'<div class="genes">{"".join(cells)}</div>'
            + '<p class="note">Top: population. Then one chart per gene, over the same ticks: the mean '
              'value among living creatures (line) ± one standard deviation (band), every 50 ticks, '
              'on the gene\'s full range (lo to hi, printed under each chart). Title: mean at the first '
              'and last record, and the last spread.</p>')


def team_log(team: str, contestants: list[dict], matches: list[dict], teams: dict,
             replays: dict[int, dict] | None = None) -> str:
    mine = [c for c in contestants if c.get("team") == team]
    parts = ["<h2>Versions</h2>"]
    if not mine:
        parts.append('<p class="empty">No versions yet.</p>')
    for c in mine:
        parts.append(f'<h3 id="{esc(c["id"])}">{esc(c["id"])}: {esc(c["name"])} v{esc(c["version"])}</h3>'
                     f'<p>{esc(c["idea"])}</p>')
        if c.get("genes"):
            parts.append(table(["gene", "lo", "hi", "start"],
                               [[k, g["lo"], g["hi"], g["start"]] for k, g in c["genes"].items()]))
    rows = []
    for m in sorted(matches, key=lambda m: m["match"]):
        st = sides(m, teams)
        side = next((s for s in "ab" if st[s] == team), None)
        if side is None:
            continue
        other = "b" if side == "a" else "a"
        won = sum(1 for x in m.get("maps", []) if x["winner"] == side)
        lost = sum(1 for x in m.get("maps", []) if x["winner"] == other)
        res = "draw" if not m.get("winner") else "won" if m["winner"] == side else "lost"
        c = costs(m, side)
        rows.append([m["match"], m["contestants"][side], m["contestants"][other],
                     (m.get("hardship") or {}).get("name", ""), res, f"{won}–{lost}",
                     num(c["survived"]), num(c["peak_population"]), num(c["births"]),
                     num(c["mean_lifespan"], 1), f3(c["starved_share"]), f3(c["hungry_share"])]
                    + [num(c["peak_piles"] if c["peak_piles"] is not None else
                           c["peak_treasury"] if team == "centralizers" else None)])
    parts.append("<h2>Matches</h2>")
    head = ["match", "version", "opponent", "hardship", "result", "maps", "ticks", "peak pop",
            "births", "lifespan", "starved", "hungry", "stores"]
    parts.append(table(head, rows) if rows else '<p class="empty">No matches yet.</p>')
    parts.append('<p class="note">Per-match columns are means over the maps: ticks survived (scored; since '
                 'rules 2.3, ticks able to reproduce), peak population, '
                 'children born, mean lifespan, share of deaths by starvation, share of creature-ticks '
                 'spent hungry, and stores: the peak sugar lying in piles on the land (rules 3.0'
                 + ('; under rules 2.x, the peak treasury' if team == "centralizers" else "") + ").</p>")
    inside = []
    genes = {c["id"]: c.get("genes") for c in contestants}
    for m in sorted(matches, key=lambda m: m["match"], reverse=True):
        rep = (replays or {}).get(m["match"])
        side = next((s for s in "ab" if sides(m, teams)[s] == team), None)
        if rep and side and side in rep:
            inside.append(inside_run(team, m, rep, side, genes.get(m["contestants"][side])))
    parts.append("<h2>" + ("Laws in force" if team == "centralizers" else "Gene drift") + "</h2>")
    parts.extend(inside or ['<p class="empty">No matches yet.</p>'])
    return "\n".join(parts)


def match_log(matches: list[dict]) -> str:
    if not matches:
        return '<p class="empty">No matches yet.</p>'
    parts = []
    for m in sorted(matches, key=lambda m: m["match"], reverse=True):
        a, b = m["contestants"]["a"], m["contestants"]["b"]
        h = m.get("hardship") or {}
        params = ", ".join(f"{k}={v}" for k, v in h.items() if k not in ("name", "story"))
        pf = m.get("photo_finish") or {}
        parts.append(f'<h2 id="match-{esc(m["match"])}">Match {esc(m["match"])}: A {esc(a)} vs B {esc(b)}</h2>')
        cut = has_cutoff(m)
        facts = [["winner", {"a": f"A {a}", "b": f"B {b}"}.get(m.get("winner"), "draw")],
                 ["decided by", m.get("decided_by", "")], ["maps", m.get("score", "")],
                 ["scored", f"rules {m.get('rules', '2.2')}: " + (
                     "ticks at whose end two members could still have a child (both aged <= 50, "
                     "ages <= 38 apart)" if cut else "ticks at whose end a member was alive")],
                 ["hardship", f'{h.get("name", "")} ({params})' if params else h.get("name", "")],
                 ["fouls", "; ".join(f"{k}: {v}" for k, v in (m.get("fouls") or {}).items()) or "none"],
                 ["photo finish", f'map {pf["map"]}, seed {pf["seed"]}, margin {pf["margin"]}' if pf else "–"]]
        parts.append(table(["", ""], facts, "facts"))
        summ = m.get("summary") or {}
        rows = []
        sheets = any((r or {}).get("world") for r in summ.get("a") or [])   # rules 4.0: public afterwards
        for i, x in enumerate(m.get("maps", []), 1):
            sa, sb = (summ.get(s)[i - 1] if len(summ.get(s) or []) >= i else {} for s in "ab")
            w = sa.get("world") or {}
            rows.append([i, x["seed"]]
                        + ([f'{w["size"]}×{w["size"]}, {w["creatures"]:,} creatures, {w["mountains"]} mountains, '
                            f'regrowth ×{w["regrowth"]:g}, clock {w["cap"]:,}' if w else "–"] if sheets else [])
                        + [x["a"], x["b"]]
                        + ([sa.get("lasted", "–"), sb.get("lasted", "–")] if cut else [])
                        + [(x["winner"] or "tie").upper(),
                         sa.get("peak_population", "–"), sb.get("peak_population", "–"),
                         sa.get("mean_lifespan", "–"), sb.get("mean_lifespan", "–"),
                         sa.get("starved_share", "–"), sb.get("starved_share", "–")])
        parts.append(table(["map", "seed"] + (["world"] if sheets else []) + ["ticks A", "ticks B"]
                           + (["last death A", "last death B"] if cut else [])
                           + ["won", "peak A", "peak B", "life A", "life B", "starved A", "starved B"], rows))
        if cut:
            parts.append('<p class="note">ticks = scored ticks (able to reproduce); last death = the tick '
                         'the last member died (shown, not scored).</p>')
    return "\n".join(parts)


def render_logs(data: Path, replays: dict[int, dict] | None = None) -> dict[str, str]:
    contestants = load_dir(data / "contestants")
    matches = load_dir(data / "matches")
    teams = {c["id"]: c.get("team") for c in contestants}
    replays = load_replays(data) if replays is None else replays
    pages = {LOGS[t]: LOG_SHELL.format(title=f"{TEAMS[t]} log",
                                       body=team_log(t, contestants, matches, teams, replays))
             for t in TEAM_ORDER}
    pages["matches.html"] = LOG_SHELL.format(title="Match log", body=match_log(matches))
    return pages


def last_change(repo: Path) -> str | None:
    """When the current commit landed (its commit time, ISO 8601), or None outside git."""
    try:
        out = subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%cI"],
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return out or None


def on_air(updated: str | None, contestants: list[dict], matches: list[dict]) -> dict:
    """What the LIVE bug says: what comes next (counting down to it), and what is
    happening while it is on air. Team-neutral: it never names the team that is up."""
    _, n, waiting = garage(contestants, matches)
    if not waiting:
        soon, now, short = f"Match {n}", f"Match {n} is being played", f"Match {n} in play"
    else:
        soon = "first team update" if len(waiting) == len(TEAMS) else "last team update"
        now, short = "a team is building its new contestant", "a team is in the garage"
    return {"updated": updated, "hour": UPDATE_HOUR, "tz": UPDATE_TZ,
            "max_hours": UPDATE_MAX_HOURS, "soon": soon, "now": now, "now_short": short}


def build(data: Path, out: Path, updated: str | None = None) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    replays = load_replays(data)
    (out / "index.html").write_text(render(data, replays))
    for name, page in render_logs(data, replays).items():
        (out / name).write_text(page)
    if replays:
        (out / "replays").mkdir()
        for n in replays:
            shutil.copy(data / "replays" / f"{n:03d}.json", out / "replays" / f"{n:03d}.json")
    stamp = on_air(updated or last_change(HERE.parent), load_dir(data / "contestants"),
                   load_dir(data / "matches"))
    (out / "onair.json").write_text(json.dumps(stamp) + "\n")
    for asset in ("style.css", "replay.js", "onair.js"):
        shutil.copy(HERE / asset, out / asset)
    (out / ".nojekyll").write_text("")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("_site"))
    args = parser.parse_args(argv)
    build(args.data, args.out)
    print(f"site written to {args.out}/")


if __name__ == "__main__":
    main()

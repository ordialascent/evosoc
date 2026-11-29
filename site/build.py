"""Render the evosoc site from the results data.

    python site/build.py [--data data] [--out _site]

Reads data/contestants/*.json and data/matches/*.json and writes static HTML.
No dependencies beyond the standard library.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from evosoc.world import SIZE, make_world  # noqa: E402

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
                  "One law for all, no exceptions. The citizens don't argue. They believe a nation "
                  "survives when somebody looks after the whole."),
        "quote": "Left alone, everybody grabs. Somebody has to plan.",
    },
    "decentralizers": {
        "intro": ("The Free Agents have no government at all. Every creature carries its own little "
                  "rulebook in its genes, looks out for itself and changes its mind when it wants to. "
                  "Kids inherit their parents' habits, never quite exactly. They believe a nation "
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
HARDSHIP = {
    "fading_growth": "the sugar stopped growing back",
    "shrinking_land": "the land shrank",
    "rising_hunger": "everybody got hungrier",
    "drought": "the fields dried up one by one",
}


def load_dir(path: Path) -> list[dict]:
    if not path.is_dir():
        return []
    return [json.loads(p.read_text()) for p in sorted(path.glob("*.json"))]


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def contestant_card(c: dict, stage: bool = False) -> str:
    team = c.get("team", "")
    cry = f'<p class="cry">“{esc(c["battle_cry"])}”</p>' if c.get("battle_cry") else ""
    anchor = "" if stage else f' id="{esc(c["id"])}"'
    return (
        f'<article class="card {esc(team)}"{anchor}>'
        f'<p class="team">{esc(TEAMS.get(team, team))}</p>'
        f'<h3>{esc(c["name"])} <span class="ver">v{esc(c["version"])}</span></h3>'
        f'<p>{esc(c["idea"])}</p>{cry}</article>'
    )


def match_card(m: dict, display: dict[str, str] | None = None) -> str:
    display = display or {}
    names = {role: display.get(cid, cid) for role, cid in m["contestants"].items()}
    winner = m.get("winner")
    if winner:
        loser = "b" if winner == "a" else "a"
        result = (f'<p class="winner">{esc(names[winner])} wins</p>'
                  f'<p class="loser">over {esc(names[loser])}</p>')
    else:
        result = f'<p class="winner">Draw</p><p class="loser">{esc(names["a"])} vs {esc(names["b"])}</p>'
    how = m.get("hardship") or {}
    twist = (f'<p class="loser">The twist: {esc(HARDSHIP.get(how.get("family"), how.get("family")))}.</p>'
             if how else "")
    takeaway = f'<p class="takeaway">{esc(m["takeaway"])}</p>' if m.get("takeaway") else ""
    return (
        f'<article class="card match" id="match-{esc(m["match"])}">'
        f'<p class="team">Match {esc(m["match"])} · maps {esc(m.get("score", ""))}</p>'
        f'{result}{twist}{takeaway}</article>'
    )


def preview_map(seed: int = PREVIEW_SEED) -> str:
    """The sugar landscape of a training map as a small SVG: yellow is sugar."""
    world = make_world(seed)
    shades = {1: "#4a3d16", 2: "#7d651c", 3: "#b8911f", 4: "#ffd23f"}
    rects = []
    for i, level in enumerate(world.capacity):
        if level:
            rects.append(f'<rect x="{i % SIZE}" y="{i // SIZE}" width="1" height="1" '
                         f'fill="{shades[int(level)]}"/>')
    dots = "".join(f'<circle cx="{b.x + .5}" cy="{b.y + .5}" r=".38" fill="{"#ff6b2c" if k % 2 else "#1fd1b9"}"/>'
                   for k, b in enumerate(world.creatures[:60]))
    return (f'<svg class="map" viewBox="0 0 {SIZE} {SIZE}" role="img" '
            f'aria-label="A sugar map: bright yellow cells hold the most sugar">'
            f'<rect width="{SIZE}" height="{SIZE}" fill="#0b0a12"/>{"".join(rects)}{dots}</svg>')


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


def challengers(entrants: list[dict]) -> str:
    """The stage before the first match: every team contestant entered so far."""
    waiting = [t for t in TEAMS if not any(c["team"] == t for c in entrants)]
    cards = "".join(contestant_card(c, stage=True) for c in entrants)
    if waiting:
        names = " and ".join(f'<strong class="{t[0]}">{esc(TEAMS[t])}</strong>' for t in waiting)
        later = (f"<p>{names} {'is' if len(waiting) == 1 else 'are'} still in the garage. "
                 "Round 1 starts the moment both nations are ready.</p>")
    else:
        later = "<p>Both nations are ready. Round 1 is next: same world, same dice, one twist nobody knows.</p>"
    return ('<p class="kicker">Round 1</p>'
            '<h2 class="headline">New challenger!</h2>'
            f"{cards}{later}")


def premiere() -> str:
    return (
        '<p class="kicker">Coming up: Season 1</p>'
        '<h2 class="headline">This is the world</h2>'
        f'{preview_map()}'
        "<p>Fifty by fifty fields of sugar. The bright ones are the richest. "
        "Two hundred and fifty creatures wake up on it, hungry. Then the world starts to end, "
        "and nobody is told how.</p>"
        "<p>Both teams are in the garage building their first nation.</p>"
    )


def render(data: Path) -> str:
    contestants = load_dir(data / "contestants")
    matches = sorted(load_dir(data / "matches"), key=lambda m: m["match"], reverse=True)
    teams = {c["id"]: c.get("team") for c in contestants}
    display = {c["id"]: f'{c["name"]} v{c["version"]}' for c in contestants}
    total = score(matches, teams)
    entrants = [c for c in contestants if c.get("team") in TEAMS]

    if matches:
        latest = matches[0]
        stage = f'<p class="kicker">Last time on evosoc</p>{match_card(latest, display)}'
        history = "\n".join(match_card(m, display) for m in matches)
        ticker = [f"Match {latest['match']}: maps {latest.get('score', '')}",
                  f"{TEAMS['centralizers']} {total['centralizers']}, "
                  f"{TEAMS['decentralizers']} {total['decentralizers']}",
                  "Both teams are back in the garage", "Stick around"]
    elif entrants:
        stage = challengers(entrants)
        history = '<p class="empty">No matches yet. The first one is close.</p>'
        ticker = TICKER_ENTRANTS
    else:
        stage = premiere()
        history = '<p class="empty">No matches yet. The sugar is still growing.</p>'
        ticker = TICKER_IDLE
    ticker_html = "".join(f"<span>{esc(t)}</span>" for t in ticker * 2)
    roster = "\n".join(contestant_card(c) for c in entrants) or \
        '<p class="empty">Nobody has entered yet.</p>'

    page = (HERE / "template.html").read_text()
    for key, value in {
        "team_c": esc(TEAMS["centralizers"]),
        "team_d": esc(TEAMS["decentralizers"]),
        "stage": stage,
        "score_c": str(total["centralizers"]),
        "score_d": str(total["decentralizers"]),
        "ticker": ticker_html,
        "teams": meet_the_teams(),
        "contestants": roster,
        "matches": history,
    }.items():
        page = page.replace("{{" + key + "}}", value)
    return page


def build(data: Path, out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / "index.html").write_text(render(data))
    shutil.copy(HERE / "style.css", out / "style.css")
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

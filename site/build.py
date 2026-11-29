"""Render the evosoc site from the results data.

    python site/build.py [--data data] [--out _site]

Reads data/contestants/*.json, data/matches/*.json and
data/tuning/baseline_v*.json and writes static HTML.
No dependencies beyond the standard library.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEAMS = {
    "centralizers": "The Control Room",
    "decentralizers": "The Free Agents",
    "neutral": "The House",
}
# "Meet the teams": who each team is, in the host's words, and the line they live by.
TEAM_INFO = {
    "centralizers": {
        "intro": ("The Control Room puts a small board in charge. The board reads every result, "
                  "looks at the whole country at once and tells everybody else what to do: who stays, "
                  "who pairs up with whom, where the budget goes. They believe a society does best "
                  "when somebody can see the big picture and plan for it."),
        "quote": "If you can see everything, you can plan everything.",
    },
    "decentralizers": {
        "intro": ("The Free Agents don't have a boss. Every member picks its own partner, makes its "
                  "own moves and keeps what it earns, going only on what it runs into and what the "
                  "public numbers say. They believe a society does best when nobody has to wait "
                  "for permission."),
        "quote": "Nobody knows enough to run everybody. So nobody does.",
    },
}
TICKER_IDLE = [
    "Round 0 is underway",
    "The Baseline is warming up",
    "No matches played yet",
    "Nobody has seen the map",
    "Every guess costs one unit",
    "Stick around",
]
TICKER_ROUND1 = [
    "Round 1 is coming",
    "A challenger has entered",
    "Nobody has seen the map",
    "Every guess costs one unit",
    "Stick around",
]
TICKER_TUNED = [
    "Round 0 is done",
    "The Baseline is ready",
    "Waiting on the first challengers",
    "Nobody has seen the map",
    "Every guess costs one unit",
    "Stick around",
]


def load_dir(path: Path) -> list[dict]:
    if not path.is_dir():
        return []
    return [json.loads(p.read_text()) for p in sorted(path.glob("*.json"))]


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def contestant_card(c: dict, stage: bool = False) -> str:
    team = c.get("team", "neutral")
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
    takeaway = f'<p class="takeaway">{esc(m["takeaway"])}</p>' if m.get("takeaway") else ""
    return (
        f'<article class="card match" id="match-{esc(m["match"])}">'
        f'<p class="team">Match {esc(m["match"])} · {esc(m.get("score", ""))}</p>'
        f'{result}{takeaway}</article>'
    )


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


def round0(tuning: dict) -> str:
    """The stage before the first match, once the Baseline is tuned."""
    final = tuning["final"]
    tried = tuning["method"]["screen_settings"]
    if "reference_settings" not in tuning["method"]:  # Rules 1.1, the tribe (Baseline v1)
        untuned = next(r for r in final if r["settings"]["population"] == 100
                       and r["settings"]["crossover"] == "order_crossover")
        sprint_old = untuned["events"]["sprint"]["mean_gap"]
        sprint_new = final[0]["events"]["sprint"]["mean_gap"]
        intro = (
            "<p>Before the teams play, they need something to beat. This is it: a by-the-book "
            "algorithm that belongs to nobody. Thirty trips, the two best are always kept, the rest are "
            "replaced every round by children of strong parents, and every child gets shaken up a little. "
            f"We tried {tried} ways to set it up on practice maps and kept the best. Out of the box it "
            f"finished a quick game {sprint_old:.0f}% off a good trip; tuned, it's {sprint_new:.0f}% off.</p>")
    else:  # Rules 1.2, the nation (Baseline v2)
        w = tuning["winner"]
        ref = next(r for r in final if r["settings"] == tuning["method"]["reference_settings"])
        big_old = ref["events"]["big"]["mean_gap"]
        big_new = final[0]["events"]["big"]["mean_gap"]
        kept = "nobody is safe" if w["elite"] == 0 else f"the best {w['elite']:,} are always kept"
        intro = (
            "<p>Before the teams play, they need something to beat. This is it: a by-the-book "
            f"algorithm that belongs to nobody, and it runs a whole nation: {w['population']:,} trips. "
            f"Every round {kept}, and everyone else is replaced by children of parents who beat "
            f"{w['contest_size'] - 1} rivals. "
            f"We tried {tried} ways to set it up on practice maps and kept the best. "
            f"On the 200-city Big Country, the old tribe recipe ended {big_old:.0f}% off a good trip; "
            f"the nation's own recipe ends {big_new:.0f}% off.</p>")
    return (
        '<p class="kicker">Round 0</p>'
        '<h2 class="headline">Meet the Baseline</h2>'
        + intro +
        "<p>Both teams now start from this exact copy. Next up: each one changes who gets to decide, "
        "and we find out whose way works.</p>"
        '<p><a href="https://github.com/ordialascent/evosoc/blob/main/docs/round0.md">'
        "Full tuning record</a></p>"
    )


def challengers(entrants: list[dict]) -> str:
    """The stage before the first match: every team contestant entered so far."""
    waiting = [t for t in ("centralizers", "decentralizers")
               if not any(c["team"] == t for c in entrants)]
    cards = "".join(contestant_card(c, stage=True) for c in entrants)
    if waiting:
        names = " and ".join(f'<strong class="{t[0]}">{esc(TEAMS[t])}</strong>' for t in waiting)
        later = (f"<p>{names} {'is' if len(waiting) == 1 else 'are'} still in the lab. "
                 "Round 1 starts the moment both teams have someone on stage.</p>")
    else:
        later = "<p>Both teams have entered. Round 1 is next: same maps, same budget, same dice.</p>"
    return ('<p class="kicker">Round 1</p>'
            '<h2 class="headline">New challenger!</h2>'
            f"{cards}{later}")


def render(data: Path) -> str:
    contestants = load_dir(data / "contestants")
    # Only the current version of the House is on stage; older ones stay in the logs.
    house = [c for c in contestants if c.get("team", "neutral") == "neutral"]
    if house:
        newest = max(house, key=lambda c: c["version"])
        contestants = [c for c in contestants if c.get("team", "neutral") != "neutral" or c is newest]
    # The newest Round 0 record is on stage (v2: the nation; v1: the tribe).
    tunings = sorted((data / "tuning").glob("baseline_v*.json"), key=lambda p: int(p.stem[10:]))
    tuning = json.loads(tunings[-1].read_text()) if tunings else None
    matches = sorted(load_dir(data / "matches"), key=lambda m: m["match"], reverse=True)
    teams = {c["id"]: c.get("team", "neutral") for c in contestants}
    display = {c["id"]: f'{c["name"]} v{c["version"]}' for c in load_dir(data / "contestants")}
    total = score(matches, teams)
    entrants = [c for c in contestants if c.get("team") in ("centralizers", "decentralizers")]

    if matches:
        latest = matches[0]
        stage = (f'<p class="kicker">Last time on evosoc</p>{match_card(latest, display)}')
        history = "\n".join(match_card(m, display) for m in matches)
        ticker = [f"Match {latest['match']}: {latest.get('score', '')}",
                  f"{TEAMS['centralizers']} {total['centralizers']}, {TEAMS['decentralizers']} {total['decentralizers']}",
                  "The losers are back in the lab" if latest.get("winner") else "Both teams are back in the lab",
                  "Stick around"]
    elif entrants:
        stage = challengers(entrants)
        history = '<p class="empty">No matches yet. The first one is close.</p>'
        ticker = TICKER_ROUND1
    elif tuning:
        stage = round0(tuning)
        history = '<p class="empty">No matches yet. The teams are in the lab.</p>'
        ticker = TICKER_TUNED
    else:
        stage = (
            '<p class="kicker">Tonight: Round 0</p>'
            '<h2 class="headline">Meet the House</h2>'
            '<p>Before the teams play, they need something to beat. The Baseline is a '
            'by-the-book algorithm that doesn\'t belong to either team. We\'re tuning it right now. '
            'Both teams start out as copies of it, then each one makes it their own.</p>'
        )
        history = '<p class="empty">No matches yet. Give it a minute.</p>'
        ticker = TICKER_IDLE
    ticker_html = "".join(f"<span>{esc(t)}</span>" for t in ticker * 2)

    page = (HERE / "template.html").read_text()
    for key, value in {
        "team_c": esc(TEAMS["centralizers"]),
        "team_d": esc(TEAMS["decentralizers"]),
        "stage": stage,
        "score_c": str(total["centralizers"]),
        "score_d": str(total["decentralizers"]),
        "ticker": ticker_html,
        "teams": meet_the_teams(),
        "contestants": "\n".join(contestant_card(c) for c in contestants),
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

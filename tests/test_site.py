import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("site_build", ROOT / "site" / "build.py")
site_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_build)


def test_builds_from_repo_data(tmp_path):
    site_build.build(ROOT / "data", tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "<h1>evosoc</h1>" in page and "The Control Room" in page and "The Free Agents" in page
    assert "{{" not in page
    assert (tmp_path / "out" / "style.css").exists()


def test_premiere_shows_the_world(tmp_path):
    (tmp_path / "data").mkdir()
    site_build.build(tmp_path / "data", tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "This is the world" in page and '<svg class="map"' in page


def test_escapes_and_lists_matches(tmp_path):
    data = tmp_path / "data"
    (data / "contestants").mkdir(parents=True)
    (data / "matches").mkdir()
    (data / "contestants" / "x_v1.json").write_text(json.dumps({
        "id": "x_v1", "name": "<X>", "version": 1, "team": "centralizers",
        "idea": "a & b", "battle_cry": "go"}))
    (data / "contestants" / "y_v1.json").write_text(json.dumps({
        "id": "y_v1", "name": "Y", "version": 1, "team": "decentralizers", "idea": "y"}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "First challenger: The Control Room brings &lt;X&gt; v1" in page and "a &amp; b" in page
    assert "Both nations are in! The Free Agents bring Y v1" in page
    (data / "matches" / "001.json").write_text(json.dumps({
        "match": 1, "contestants": {"a": "x_v1", "b": "y_v1"}, "winner": "a", "score": "12–9",
        "hardship": {"name": "drought", "story": "the fields dried up one by one"}}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert 'id="match-1"' in page and "&lt;X&gt; v1 wins" in page and 'Y v1</strong> of The Free Agents' in page
    assert "dried up" in page and ">1</span>" in page


def _match_data(tmp_path, with_replay=True):
    data = tmp_path / "data"
    (data / "contestants").mkdir(parents=True)
    (data / "matches").mkdir()
    for cid, team in (("gov_v1", "centralizers"), ("mind_v1", "decentralizers")):
        (data / "contestants" / f"{cid}.json").write_text(json.dumps({
            "id": cid, "name": cid[:-3].title(), "version": 1, "team": team, "idea": "i",
            **({"genes": {"g": {"lo": 0, "hi": 1, "start": .5}}} if team == "decentralizers" else {})}))
    maps = [{"seed": 1_001_001, "a": 300, "b": 280, "winner": "a"},
            {"seed": 1_001_002, "a": 250, "b": 400, "winner": "b"},
            {"seed": 1_001_003, "a": 500, "b": 490, "winner": "a"}]
    summ = {s: [{"seed": m["seed"], "survived": m[s], "peak_population": 300, "births": 900,
                 "mean_lifespan": 70.0, "starved_share": .1, "hungry_share": .02,
                 "peak_treasury": 50.0} for m in maps] for s in "ab"}
    (data / "matches" / "001.json").write_text(json.dumps({
        "match": 1, "contestants": {"a": "gov_v1", "b": "mind_v1"}, "winner": "a", "score": "2–1",
        "decided_by": "maps", "fouls": {}, "maps": maps, "summary": summ,
        "takeaway": "Gov held on.", "teaser": "Gov <wins> it!", "lesson": "Plans can work.",
        "hardship": {"name": "drought", "story": "the fields dried up", "end": 400},
        "photo_finish": {"map": 3, "seed": 1_001_003, "a": 500, "b": 490, "margin": 10, "winner": "a"}}))
    if with_replay:
        (data / "replays").mkdir()
        frame = {"tick": 0, "creatures": [[1, 2]], "sugar": "0" * 2500}
        pop_a = [200] * 100 + [40] * 100 + [10] * 300
        pop_b = [150] * 490
        (data / "replays" / "001.json").write_text(json.dumps({
            "match": 1, "map": 3, "seed": 1_001_003, "every": 5,
            "a": {"survived": 500, "frames": [frame] * 100, "series": {"population": pop_a, "laws": [[0, 0, "Law"], [5, 9, "Law"]]}},
            "b": {"survived": 490, "frames": [frame] * 98, "series": {"population": pop_b, "genes": [
                {"tick": 0, "g": [1.0, 0.5]}, {"tick": 50, "g": [1.5, 0.2]}]}}}))
    return data


def test_match_card_has_the_show(tmp_path):
    data = _match_data(tmp_path)
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "Photo finish" in page and "outlasted Mind v1 by 10 ticks" in page
    assert "Did you notice?" in page and "tick 100: Gov v1 went from 200 to 40" in page
    assert '<svg class="race"' in page and "The cost" in page and "Biggest treasury" in page
    assert 'data-src="replays/001.json"' in page and 'src="replay.js"' in page
    assert page.index('<svg class="race"') < page.index('class="replay"') < page.index("The story")
    assert page.count('<details class="fold') == 4 and page.count('<svg class="popchart"') == 2
    assert 'href="matches.html#match-1"' in page and "Running total" not in page
    assert page.index('class="replay"') < page.index('class="teaser">Gov &lt;wins&gt; it!') < page.index("The story")
    assert page.index("Gov held on.") < page.index("What it tells us") < page.index("Plans can work.") < page.index("Did you notice?")
    assert page.index('<svg class="race"') < page.index("How the world ends:</span> The fields dried up.") < page.index('class="replay"')
    assert "The twist" not in page
    assert (tmp_path / "out" / "replays" / "001.json").exists()
    assert (tmp_path / "out" / "replay.js").exists()


def test_moment_without_replay_is_the_last_death(tmp_path):
    data = _match_data(tmp_path, with_replay=False)
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "tick 490: the last of Mind v1 died" in page and "replays/" not in page


def test_detail_logs(tmp_path):
    data = _match_data(tmp_path)
    site_build.build(data, tmp_path / "out")
    cr = (tmp_path / "out" / "control-room.html").read_text()
    fa = (tmp_path / "out" / "free-agents.html").read_text()
    ml = (tmp_path / "out" / "matches.html").read_text()
    assert "gov_v1" in cr and ">won<" in cr and ">2–1<" in cr and "treasury" in cr
    assert ">lost<" in fa and ">1–2<" in fa and "<th>gene</th>" in fa and "treasury" not in fa
    assert "Laws in force" in cr and "new laws in force" in cr and 'class="lawstrip"' in cr
    assert "Gene drift" in fa and 'class="gene"' in fa
    assert "Match 1: A gov_v1 vs B mind_v1" in ml and "drought (end=400)" in ml and ">1001003<" in ml


def test_quirk_replaces_the_automatic_moment(tmp_path):
    data = _match_data(tmp_path)
    path = data / "matches" / "001.json"
    m = json.loads(path.read_text())
    m["quirk"], m["quirk_tick"] = "The loser had more people.", 50
    path.write_text(json.dumps(m))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "Did you notice?</summary><p>The loser had more people.</p>" in page
    assert "went from 200 to 40" not in page and 'class="mark" x1="30.0"' in page


def test_a_nation_that_can_no_longer_have_children_is_greyed(tmp_path):
    data = _match_data(tmp_path)
    path = data / "matches" / "001.json"
    m = json.loads(path.read_text())
    for s in "ab":
        for r in m["summary"][s]:
            r["lasted"] = r["survived"] + 40
    m["rules"], m["note"] = "2.3", "Replayed under rules 2.3."
    path.write_text(json.dumps(m))
    rp = data / "replays" / "001.json"
    rep = json.loads(rp.read_text())
    rep["a"]["survived"], rep["a"]["lasted"] = 450, 500
    rep["b"]["survived"], rep["b"]["lasted"] = 440, 490
    rp.write_text(json.dumps(rep))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert '<p class="cardnote">Replayed under rules 2.3.</p>' in page
    assert 'class="after"' in page and "Grey tips: members still alive after that, not scored." in page
    assert "Gov v1 could still have children 10 ticks longer than Mind v1." in page
    assert "Their last members died at tick 540 (Gov v1) and 530 (Mind v1)" in page
    assert "Ticks able to have children (the score)" in page and "can no longer have children" in page
    ml = (tmp_path / "out" / "matches.html").read_text()
    assert "last death A" in ml and "rules 2.3: ticks at whose end two members" in ml


def _log_data(tmp_path):
    data = tmp_path / "data"
    for d in ("contestants", "matches", "protests"):
        (data / d).mkdir(parents=True)
    def put(cid, team, v, arrived):
        (data / "contestants" / f"{cid}.json").write_text(json.dumps({
            "id": cid, "name": cid.split("_")[0].title(), "version": v, "team": team,
            "idea": "i", "battle_cry": "c", "arrived": arrived}))
    put("gov_v1", "centralizers", 1, "2026-11-30T10:00:00Z")
    put("mind_v1", "decentralizers", 1, "2026-11-30T11:00:00Z")
    (data / "matches" / "001.json").write_text(json.dumps({
        "match": 1, "date": "2026-11-30T12:00:00Z", "contestants": {"a": "gov_v1", "b": "mind_v1"},
        "winner": "a", "score": "21–0", "hardship": {"story": "the fields dried up"}}))
    return data, put


def test_the_log_runs_newest_first_and_says_what_is_next(tmp_path):
    data, put = _log_data(tmp_path)
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "The nations" not in page and "Previously on evosoc" not in page
    assert page.index("Coming up next") < page.index("<h2>Match 1</h2>") \
        < page.index("Both nations are in! The Free Agents bring Mind v1") \
        < page.index('id="beginning"><div class="entry-head"><time>MON 30 NOV 2026</time>'
                     '<h2>First challenger: The Control Room brings Gov v1')
    assert "Match 2, as soon as both nations are back from the garage." in page
    assert 'href="#beginning"' in page and 'href="#top"' in page and 'id="top"' in page

    put("gov_v2", "centralizers", 2, "2026-12-01T09:00:00Z")
    (data / "protests" / "001-decentralizers.json").write_text(json.dumps({
        "team": "decentralizers", "after_match": 1, "date": "2026-12-01T10:00:00Z", "text": "Rot <it>!"}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert page.index("Protest! The Free Agents cry foul") < page.index("The Control Room is back with Gov v2") \
        < page.index("<h2>Match 1</h2>")
    assert "Rot &lt;it&gt;!" in page and "The House reads it before match 2." in page
    assert '<p class="wait">Still in the garage: <strong class="d">The Free Agents</strong></p>' in page

    put("mind_v2", "decentralizers", 2, "2026-12-01T11:00:00Z")
    (data / "matches" / "002.json").write_text(json.dumps({
        "match": 2, "date": "2026-12-01T12:00:00Z", "contestants": {"a": "gov_v2", "b": "mind_v2"},
        "winner": "b", "score": "11–10", "hardship": {"story": "the sugar rotted"},
        "ruling": {"team": "decentralizers", "text": "Stored sugar now rots."}}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "Both nations are in! The Free Agents are back with Mind v2" in page
    assert "The House answers The Free Agents\u2019 protest:</span> Stored sugar now rots." in page
    assert '<a href="#match-2">The House answered it in match 2.</a>' in page

    # Several answers on one card, one per team, each naming what it answers.
    (data / "matches" / "002.json").write_text(json.dumps({
        "match": 2, "date": "2026-12-01T12:00:00Z", "contestants": {"a": "gov_v2", "b": "mind_v2"},
        "winner": "b", "score": "11–10", "hardship": {"story": "the sugar rotted"},
        "ruling": [{"team": "decentralizers", "on": "objection", "text": "Upheld."},
                   {"team": "centralizers", "text": "Not upheld."}]}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "The House answers The Free Agents\u2019 objection:</span> Upheld." in page
    assert "The House answers The Control Room\u2019s protest:</span> Not upheld." in page
    assert "Match 3, as soon as both nations are back from the garage." in page


def test_match_day_is_next_when_both_are_in(tmp_path):
    data, put = _log_data(tmp_path)
    (data / "matches" / "001.json").unlink()
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "Match 1: both nations are ready. The House decides how the world ends." in page


def test_on_air_stamp_and_countdown(tmp_path):
    out = tmp_path / "out"
    site_build.build(ROOT / "data", out, updated="2026-12-04T07:15:44+01:00")
    stamp = json.loads((out / "onair.json").read_text())
    assert stamp["updated"] == "2026-12-04T07:15:44+01:00"
    assert (stamp["hour"], stamp["tz"], stamp["max_hours"]) == (5, "Europe/Berlin", 12)
    page = (out / "index.html").read_text()
    assert 'id="onair"' in page and "onair.js" in page
    assert (out / "onair.js").exists()


def test_on_air_says_what_comes_next_without_naming_a_team():
    c = lambda team, arrived: {"id": team, "team": team, "arrived": arrived}  # noqa: E731
    m = [{"match": 3, "date": "2026-12-03T08:00:00Z"}]
    both = site_build.on_air(None, [c("centralizers", "2026-12-01"), c("decentralizers", "2026-12-01")], m)
    one = site_build.on_air(None, [c("centralizers", "2026-12-01"), c("decentralizers", "2026-12-04")], m)
    none = site_build.on_air(None, [c("centralizers", "2026-12-05"), c("decentralizers", "2026-12-04")], m)
    assert both["soon"] == "first team update"
    assert one["soon"] == "last team update"
    assert none["soon"] == "Match 4" and none["now"] == "Match 4 is being played"
    for s in (both, one):
        assert "Control Room" not in s["now"] + s["now_short"] and "Free Agents" not in s["now"]


def test_notice_card_sits_in_the_log_by_date(tmp_path):
    data = _match_data(tmp_path)
    m = json.loads((data / "matches" / "001.json").read_text())
    m["date"] = "2026-12-01T09:00:00Z"
    (data / "matches" / "001.json").write_text(json.dumps(m))
    (data / "notices").mkdir()
    (data / "notices" / "x.json").write_text(json.dumps({
        "date": "2026-12-02T09:00:00Z", "headline": "A new rule: <piles>", "title": "Piles",
        "text": ["From match 2, **no** teleports."], "rules": ["Drop & pick."], "visual": "place",
        "ticker": "From match 2: piles"}))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "A new rule: &lt;piles&gt;" in page and "<strong>no</strong> teleports" in page
    assert "Drop &amp; pick." in page and '<svg class="place"' in page and "From match 2: piles" in page
    assert "See details" in page and '<dialog class="explainer"' in page   # small card, full explainer in a pop-up
    assert page.index("A new rule") < page.index('id="match-1"')   # newest on top


def test_cost_panel_shows_piles_under_rules_3(tmp_path):
    data = _match_data(tmp_path)
    m = json.loads((data / "matches" / "001.json").read_text())
    for rs in m["summary"].values():
        for r in rs:
            r.pop("peak_treasury")
            r["peak_piles"] = 120.0
    m["rules"] = "3.0"
    (data / "matches" / "001.json").write_text(json.dumps(m))
    site_build.build(data, tmp_path / "out")
    page = (tmp_path / "out" / "index.html").read_text()
    assert "Most sugar lying in piles" in page and "Biggest treasury" not in page
    assert "120" in (tmp_path / "out" / "free-agents.html").read_text()


def test_no_two_worlds_alike_on_the_site(tmp_path):
    # the notice draws real 4.0 worlds to scale next to the classic one
    svg = site_build.worlds_diagram()
    assert svg.startswith('<svg class="worlds"') and "50 × 50" in svg and "100 × 100" in svg
    assert len(svg) < 100_000
    notice = json.loads((ROOT / "data" / "notices" / "2026-12-12-no-two-worlds-alike.json").read_text())
    assert notice["rules_version"] == "4.0" and notice["visual"] == "worlds"
    # after the match every map's world sheet is public, in the match log
    data = _match_data(tmp_path)
    m = json.loads((data / "matches" / "001.json").read_text())
    for rs in m["summary"].values():
        for r in rs:
            r["world"] = {"size": 80, "creatures": 611, "mountains": 9, "regrowth": 0.83, "cap": 6273}
    (data / "matches" / "001.json").write_text(json.dumps(m))
    site_build.build(data, tmp_path / "out")
    ml = (tmp_path / "out" / "matches.html").read_text()
    assert "<th>world</th>" in ml and "80×80, 611 creatures, 9 mountains, regrowth ×0.83, clock 6,273" in ml

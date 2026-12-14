import functools
import json
import sys
from pathlib import Path

import pytest

from evosoc import engine, referee
from evosoc.engine import DomainError

from . import examples


SOURCE = """from tests import examples
NAME, IDEA, BATTLE_CRY = {name!r}, "an idea", "a cry"
{cls} = examples.{example}
"""


@pytest.fixture
def entrants(monkeypatch, tmp_path):
    files = {
        ("centralizers", "gov_v1"): ("Government", "PlainGovernment"),
        ("decentralizers", "mind_v1"): ("Mind", "PlainMind"),
        ("decentralizers", "sub/cheat_v1"): ("Mind", "PlainGovernment"),
        ("centralizers", "taxer_v2"): ("Government", "TaxingGovernment"),
        ("decentralizers", "crash_v1"): ("Mind", "CrashingMind"),
        ("decentralizers", "fifty_v1"): ("Mind", "FiftyMind"),
    }
    pkg = f"teamroot_{tmp_path.name}"
    _forget_teams()
    for team in ("centralizers", "decentralizers"):
        (tmp_path / pkg / team).mkdir(parents=True)
        (tmp_path / pkg / team / "__init__.py").write_text("")
    for (team, path), (cls, example) in files.items():
        f = tmp_path / pkg / team / f"{path}.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(SOURCE.format(name=Path(path).name.title(), cls=cls, example=example))
    monkeypatch.setattr(referee, "ROOT", tmp_path / pkg)
    monkeypatch.syspath_prepend(str(tmp_path / pkg))
    monkeypatch.setattr(referee, "run", functools.partial(engine.run, max_ticks=60))
    monkeypatch.setattr(referee, "MAPS", 3)
    yield
    _forget_teams()


def _forget_teams():
    for name in [m for m in sys.modules if m.split(".")[0] in ("centralizers", "decentralizers")]:
        sys.modules.pop(name)


def test_seeds_and_directories(entrants):
    assert referee.map_seeds(2)[:2] == [1_002_001, 1_002_002]
    assert len(referee.map_seeds(1)) % 2 == 1
    assert referee.contestant_ids()["cheat_v1"] == "decentralizers"   # subfolders count


def test_declaration_and_team_domain(entrants):
    d = referee.declaration("mind_v1")
    assert d["team"] == "decentralizers" and d["version"] == 1 and "threshold" in d["genes"]
    with pytest.raises(DomainError, match="must define class Mind"):
        referee.load("cheat_v1")


def test_check_passes_fair_contestants(entrants):
    assert referee.check("gov_v1") == []
    assert referee.check("cheat_v1") != []


def test_check_spans_every_world_size(entrants):
    from evosoc.world import SHEET_SIZE, draw_sheet
    assert sorted(draw_sheet(s).size for s in referee.CHECK_SEEDS) == list(SHEET_SIZE)
    assert any("IndexError: 100" in p for p in referee.check("fifty_v1"))
    assert referee.check("fifty_v1", rules="3.0") == []    # runnable under its own rules


def test_a_crash_is_a_foul_not_a_halt(entrants):
    assert any(p.startswith("Crash: KeyError") for p in referee.check("crash_v1"))
    record = referee.match(1, "gov_v1", "crash_v1", "rot", workers=1)
    assert record["decided_by"] == "forfeit" and record["winner"] == "a"


def test_match_and_record(entrants, tmp_path):
    rec = referee.match(1, "gov_v1", "mind_v1", "rising_hunger", workers=1)
    assert rec["decided_by"] == "maps" and not rec["fouls"]
    assert len(rec["maps"]) == 3
    assert all(m["a"] == m["b"] == 60 for m in rec["maps"])  # nobody dies in 60 ticks: all tied
    assert rec["winner"] is None
    path = referee.save(rec, tmp_path)
    compact = json.loads(path.read_text())
    assert compact["hardship"]["name"] == "rising_hunger"
    assert "results" not in compact and len(compact["summary"]["a"]) == 3
    # rules 4.0: after the match every map's world sheet is public
    world = compact["summary"]["a"][0]["world"]
    assert set(world) == {"size", "creatures", "mountains", "regrowth", "cap"}
    assert world == compact["summary"]["b"][0]["world"]   # both nations get the same world
    assert (tmp_path / "runs" / "001.json").exists()


def test_replay_sugar_is_packed():
    cells = "0" * 120 + "8888" + "12" + "9" * 5
    assert referee.pack_sugar(cells) == "0*120,888812" + "9*5,"
    assert referee.unpack_sugar(referee.pack_sugar(cells)) == cells
    assert referee.unpack_sugar("0123") == "0123"   # replays before rules 4.0 are not packed


def test_score_maps():
    s = referee.score_maps([{"seed": 1, "survived": 10}, {"seed": 2, "survived": 5}],
                           [{"seed": 1, "survived": 9}, {"seed": 2, "survived": 5}])
    assert (s["a"], s["b"], s["tied"]) == (1, 0, 1)


def test_photo_finish_is_the_closest_map_the_winner_won():
    maps = [{"seed": 1, "a": 10, "b": 30, "winner": "b"}, {"seed": 2, "a": 20, "b": 18, "winner": "a"},
            {"seed": 3, "a": 40, "b": 39, "winner": "a"}]
    assert referee.photo_finish(maps, "b")["map"] == 1
    assert referee.photo_finish(maps, "a") == {"map": 3, "seed": 3, "a": 40, "b": 39, "margin": 1, "winner": "a"}
    assert referee.photo_finish(maps, None)["map"] == 3


def test_replay_matches_the_match(entrants, tmp_path):
    rec = referee.match(1, "gov_v1", "mind_v1", "rising_hunger", workers=1)
    rep = referee.replay(rec, workers=1)
    pf = rec["photo_finish"]
    assert rep["map"] == pf["map"] and rep["a"]["survived"] == pf["a"] and rep["b"]["survived"] == pf["b"]
    assert rep["a"]["frames"] and len(referee.unpack_sugar(rep["a"]["frames"][0]["sugar"])) == rep["size"] ** 2
    assert rec["results"]["a"][pf["map"] - 1]["world"]["size"] == rep["size"]
    assert rec["rules"] == referee.RULES and all(rep[s]["lasted"] >= rep[s]["survived"] for s in "ab")
    assert all("lasted" in r["summary"] for rs in rec["results"].values() for r in rs)
    assert referee.save_replay(rep, tmp_path).exists()
    laws, genes = rep["a"]["series"]["laws"], rep["b"]["series"]["genes"]
    assert laws[0][0] == 0 and all(a <= b < c for (a, b, _), (c, _, _) in zip(laws, laws[1:]))
    assert genes and genes[0]["tick"] == 0


def test_arrival_is_kept_and_protests_are_written(monkeypatch, tmp_path):
    monkeypatch.setattr(referee, "contestant_ids", lambda: {"gov_v1": "centralizers"})
    monkeypatch.setattr(referee, "declaration", lambda cid: {"id": cid, "team": "centralizers"})
    monkeypatch.setattr(referee, "now", lambda: "2026-12-01T09:00:00Z")
    referee.write_contestants(tmp_path)
    monkeypatch.setattr(referee, "now", lambda: "2026-12-02T09:00:00Z")
    referee.write_contestants(tmp_path)
    assert json.loads((tmp_path / "contestants" / "gov_v1.json").read_text())["arrived"] == "2026-12-01T09:00:00Z"
    path = referee.write_protest("decentralizers", 1, "Unfair!", tmp_path)
    p = json.loads(path.read_text())
    assert path.name == "001-decentralizers.json" and p["after_match"] == 1 and p["date"] == "2026-12-02T09:00:00Z"
    with pytest.raises(SystemExit):
        referee.write_protest("referees", 1, "x", tmp_path)

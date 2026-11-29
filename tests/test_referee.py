import functools
import json
import sys
import types

import pytest

from evosoc import engine, referee
from evosoc.engine import DomainError

from . import examples


def _module(team, cid, **attrs):
    m = types.ModuleType(f"evosoc.teams.{team}.{cid}")
    m.NAME, m.IDEA, m.BATTLE_CRY = cid.title(), "an idea", "a cry"
    m.__dict__.update(attrs)
    sys.modules[m.__name__] = m
    return m


@pytest.fixture
def entrants(monkeypatch):
    _module("centralizers", "gov_v1", Government=examples.PlainGovernment)
    _module("decentralizers", "mind_v1", Mind=examples.PlainMind)
    _module("decentralizers", "cheat_v1", Mind=examples.PlainGovernment)
    _module("centralizers", "taxer_v2", Government=examples.TaxingGovernment)
    ids = {"gov_v1": "centralizers", "mind_v1": "decentralizers",
           "cheat_v1": "decentralizers", "taxer_v2": "centralizers"}
    monkeypatch.setattr(referee, "contestant_ids", lambda: ids)
    monkeypatch.setattr(referee, "run", functools.partial(engine.run, max_ticks=60))
    monkeypatch.setattr(referee, "MAPS", 3)
    yield ids
    for team, cid in [(t, c) for c, t in ids.items()]:
        sys.modules.pop(f"evosoc.teams.{team}.{cid}", None)


def test_seeds():
    assert referee.map_seeds(2)[:2] == [1_002_001, 1_002_002]
    assert len(referee.map_seeds(1)) % 2 == 1
    assert referee.hardship_seed(2) == 1_002_000


def test_declaration_and_team_domain(entrants):
    d = referee.declaration("mind_v1")
    assert d["team"] == "decentralizers" and d["version"] == 1 and "threshold" in d["genes"]
    with pytest.raises(DomainError, match="must define class Mind"):
        referee.load("cheat_v1")


def test_check_passes_fair_contestants(entrants):
    assert referee.check("gov_v1") == []
    assert referee.check("cheat_v1") != []


def test_match_and_record(entrants, tmp_path):
    rec = referee.match(1, "gov_v1", "mind_v1", workers=1)
    assert rec["decided_by"] == "maps" and not rec["fouls"]
    assert len(rec["maps"]) == 3
    assert all(m["a"] == m["b"] == 60 for m in rec["maps"])  # nobody dies in 60 ticks: all tied
    assert rec["winner"] is None
    path = referee.save(rec, tmp_path)
    compact = json.loads(path.read_text())
    assert "results" not in compact and len(compact["summary"]["a"]) == 3
    assert (tmp_path / "runs" / "001.json").exists()


def test_score_maps():
    s = referee.score_maps([{"seed": 1, "survived": 10}, {"seed": 2, "survived": 5}],
                           [{"seed": 1, "survived": 9}, {"seed": 2, "survived": 5}])
    assert (s["a"], s["b"], s["tied"]) == (1, 0, 1)

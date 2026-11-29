from dataclasses import asdict

import pytest

from evosoc.api import Act, Gene, Government, Law, Mind
from evosoc.engine import DomainError, run
from evosoc.world import FAMILIES, FIRST_CREATURES, SIZE, Hardship, make_world

from .examples import LearningMind, PlainGovernment, PlainMind, TaxingGovernment

SHORT = 150


def test_world_is_a_pure_function_of_the_seed():
    a, b, c = make_world(5), make_world(5), make_world(6)
    assert a.capacity == b.capacity and a.creatures == b.creatures and a.hardship == b.hardship
    assert a.capacity != c.capacity
    assert len(a.capacity) == SIZE * SIZE and len(a.creatures) == FIRST_CREATURES
    assert len({(x.x, x.y) for x in a.creatures}) == FIRST_CREATURES
    # a match draws one hardship for all its maps
    assert make_world(7, 99).hardship == make_world(8, 99).hardship


def test_every_hardship_family_appears_and_ends_the_world():
    seen = {make_world(s).hardship.family for s in range(40)}
    assert seen == set(FAMILIES)
    for family, params in [("fading_growth", {"end": 10}), ("shrinking_land", {"end": 10}),
                           ("drought", {"end": 10})]:
        h = Hardship(family, params, list(range(SIZE * SIZE)))
        assert h.growth(10) * h.capacity(10) == 0 or h.barren(10) == SIZE * SIZE
    assert Hardship("rising_hunger", {"every": 10}).extra_hunger(35) == 3


@pytest.mark.parametrize("team", [PlainGovernment, TaxingGovernment, PlainMind, LearningMind])
def test_runs_are_repeatable(team):
    w = make_world(3)
    a, b = run(w, team, max_ticks=SHORT), run(w, team, max_ticks=SHORT)
    a.compute_seconds = b.compute_seconds = 0
    assert asdict(a) == asdict(b)
    assert a.survived == SHORT and a.summary["births"] > 0


def test_nations_die_out_on_a_harsh_world():
    w = make_world(1)
    w.hardship = Hardship("fading_growth", {"end": 50})
    r = run(w, PlainGovernment)
    assert 50 < r.survived < 1000
    assert r.series["population"][-1] == 0


def test_treasury_holds_taxes():
    r = run(make_world(2), TaxingGovernment, max_ticks=SHORT)
    assert max(r.series["treasury"]) > 0


def test_minds_inherit_with_copying_error():
    r = run(make_world(4), PlainMind, max_ticks=SHORT)
    first, last = r.series["genes"][0], r.series["genes"][-1]
    assert first["endow"] == [0.5, 0.0]       # everyone starts on the team's values
    assert last["endow"][1] > 0               # children are imperfect copies


def _bad_mind(**methods):
    return type("Bad", (PlainMind,), {k: staticmethod(v) for k, v in methods.items()})


def test_domain_checks():
    w = make_world(1)
    # a Mind may not tax
    with pytest.raises(DomainError, match="tax"):
        run(w, _bad_mind(social=lambda me, v: Act(tax=1.0)), max_ticks=5)
    # a Mind may not change its menu
    with pytest.raises(DomainError, match="menu"):
        run(w, _bad_mind(move=lambda me, v: me.genome.update(extra=1.0)), max_ticks=5)
    # a Mind class may not hold shared state
    class Shared(PlainMind):
        seen = []

        @staticmethod
        def move(me, view):
            Shared.seen = Shared.seen + [1]
            return None
    with pytest.raises(DomainError, match="must not change"):
        run(w, Shared, max_ticks=5)
    # memory has a practical limit
    with pytest.raises(DomainError, match="memory"):
        run(w, _bad_mind(move=lambda me, v: me.memory.update(x="y" * 5000)), max_ticks=5)
    # moves only to visible free cells
    with pytest.raises(DomainError, match="visible"):
        run(w, _bad_mind(move=lambda me, v: (20, 20)), max_ticks=5)

    # a Law may not change while in force
    class Drifting(Law):
        def __init__(self):
            self.n = 0

        def move(self, view):
            self.n += 1
            return None

    class Gov(Government):
        def legislate(self, census):
            return Drifting() if census.tick == 0 else None
    with pytest.raises(DomainError, match="Law must not change"):
        run(w, Gov, max_ticks=5)
    # legislate must return a Law
    class Wrong(Government):
        def legislate(self, census):
            return "decree"
    with pytest.raises(DomainError, match="Law or None"):
        run(w, Wrong, max_ticks=5)


def test_government_sees_every_member():
    seen = []

    class Watcher(Government):
        def legislate(self, census):
            seen.append(len(census.reports))
            return None

    run(make_world(1), Watcher, max_ticks=3)
    assert seen[0] == FIRST_CREATURES

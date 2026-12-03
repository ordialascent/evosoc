from dataclasses import asdict

import pytest

from evosoc.api import Act, Gene, Government, Law, Mind
from evosoc.engine import DomainError, can_reproduce, run
from evosoc import hardships
from evosoc.world import FIRST_CREATURES, MAX_TICKS, SIZE, make_world

from . import examples
from .examples import Forage, LearningMind, PlainGovernment, PlainMind, TaxingGovernment

SHORT = 150


def test_world_is_a_pure_function_of_the_seed():
    a, b, c = make_world(5), make_world(5), make_world(6)
    assert a.capacity == b.capacity and a.creatures == b.creatures and a.hardship.public() == b.hardship.public()
    assert a.capacity != c.capacity
    assert len(a.capacity) == SIZE * SIZE and len(a.creatures) == FIRST_CREATURES
    assert len({(x.x, x.y) for x in a.creatures}) == FIRST_CREATURES
    # on match day the House names the hardship; the seed only fills in details
    assert make_world(7, "drought").hardship.name == make_world(8, "drought").hardship.name


def test_every_hardship_in_the_library_is_played_and_ends_the_world():
    seen = {make_world(s).hardship.name for s in range(40)}
    assert seen == set(hardships.LIBRARY)
    cells = SIZE * SIZE
    base = [4.0] * cells
    for name in hardships.LIBRARY:
        for seed in range(5):
            h = hardships.make(name, seed, cells)
            t = MAX_TICKS // 2
            caps = h.capacity(t, base) or base
            assert h.growth(t) == 0 or max(caps) == 0 or h.extra_hunger(t) >= 5, name
    assert make_world(5, "drought").hardship.public()["name"] == "drought"


@pytest.mark.parametrize("team", [PlainGovernment, TaxingGovernment, PlainMind, LearningMind])
def test_runs_are_repeatable(team):
    w = make_world(3)
    a, b = run(w, team, max_ticks=SHORT), run(w, team, max_ticks=SHORT)
    a.compute_seconds = b.compute_seconds = 0
    assert asdict(a) == asdict(b)
    assert a.survived == SHORT and a.summary["births"] > 0


def test_nations_die_out_on_a_harsh_world():
    w = make_world(1)
    w.hardship = hardships.make("fading_growth", 0, SIZE * SIZE)
    w.hardship.params["end"] = 50
    r = run(w, PlainGovernment)
    assert 50 < r.survived < 1000
    assert r.series["population"][-1] == 0


def test_able_to_reproduce_means_a_pair_that_could_still_have_a_child():
    assert can_reproduce([50, 12]) and can_reproduce([0, 38]) and can_reproduce([90, 30, 5])
    assert not can_reproduce([50, 11])      # 39 apart: the elder is past 50 before the younger is 12
    assert not can_reproduce([0, 39]) and not can_reproduce([51, 40]) and not can_reproduce([20])
    assert not can_reproduce([])


def test_score_stops_when_a_nation_can_no_longer_reproduce():
    w = make_world(1)
    w.hardship = hardships.make("fading_growth", 0, SIZE * SIZE)
    w.hardship.params["end"] = 50
    r = run(w, PlainGovernment)
    # the world runs on to the last death, which is shown, not scored
    assert 0 < r.survived <= r.summary["lasted"] == len(r.series["population"]) - 1
    assert r.series["population"][r.summary["lasted"] - 1] > 0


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
    with pytest.raises(DomainError, match="brain"):
        run(w, _bad_mind(move=lambda me, v: me.memory.update(x="y" * 20_000)), max_ticks=5)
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


def test_ids_parents_and_wills():
    seen = {}

    class Registrar(Government):
        def legislate(self, census):
            seen[census.tick] = [(r.id, r.parents) for r in census.reports]
            return Forage() if census.tick == 0 else None

    run(make_world(3), Registrar, max_ticks=SHORT)
    first = seen[0]
    assert sorted(i for i, _ in first) == list(range(FIRST_CREATURES))
    assert all(p == () for _, p in first)
    children = [(i, p) for i, p in seen[SHORT - 1] if p]
    assert children and all(len(p) == 2 and max(p) < i for i, p in children)

    # leaving sugar to an heir keeps it in the nation
    w = make_world(3)
    plain = run(w, examples.PlainGovernment, max_ticks=SHORT)
    heirs = run(w, examples.Heirs, max_ticks=SHORT)
    assert sum(heirs.series["mean_sugar"]) != sum(plain.series["mean_sugar"])


def test_a_will_names_an_id():
    with pytest.raises(DomainError, match="will"):
        run(make_world(1), _bad_mind(social=lambda me, v: Act(will="my son")), max_ticks=5)


def test_rot_wears_down_stored_sugar_after_the_drought():
    h = hardships.make("rot", 1, SIZE * SIZE)
    assert 0.005 <= h.spoilage(0) <= 0.02 and h.spoilage(0) == h.spoilage(MAX_TICKS)
    # even the largest stock a map can grow feeds one light eater for less time than
    # is left after the last field has dried up
    stock, t = 2500 * 2000 * 4.0, 2000
    while stock > 0 and t < MAX_TICKS:
        stock = stock * (1 - 0.005) - 1
        t += 1
    assert t < MAX_TICKS

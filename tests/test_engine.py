from dataclasses import asdict

import pytest

from evosoc.api import Act, Gene, Government, Law, Mind
import hashlib
import json

from evosoc.api import Census, View
from evosoc.engine import COMPUTE_SECONDS, DomainError, can_reproduce, compute_limit, run
from evosoc import hardships
from evosoc.world import FIRST_CREATURES, MAX_TICKS, MIN_TICKS, SIZE, Sheet, draw_sheet, make_world

from . import examples
from .examples import Forage, LearningMind, PlainGovernment, PlainMind, TaxingGovernment

SHORT = 150


def test_world_is_a_pure_function_of_the_seed():
    a, b, c = make_world(5), make_world(5), make_world(6)
    assert a.capacity == b.capacity and a.creatures == b.creatures and a.hardship.public() == b.hardship.public()
    assert a.sheet == b.sheet and a.capacity != c.capacity
    assert len(a.capacity) == a.size ** 2 and len(a.creatures) == a.sheet.creatures
    assert len({(x.x, x.y) for x in a.creatures}) == a.sheet.creatures
    assert all(0 <= x.x < a.size and 0 <= x.y < a.size for x in a.creatures)
    # on match day the House names the hardship; the seed only fills in details
    assert make_world(7, "drought").hardship.name == make_world(8, "drought").hardship.name


def test_every_hardship_in_the_library_is_played_and_ends_the_world():
    seen = {make_world(s).hardship.name for s in range(40)}
    assert seen == set(hardships.LIBRARY)
    # by tick 2,000 the land feeds nobody (no growth, no land, or hunger beyond the richest
    # cell), on every size of map, at least 1,000 ticks before the shortest clock (rules 4.0)
    t = MIN_TICKS - 1000
    for side in (SIZE, 73, 100):
        cells = side * side
        base = [4.0] * cells
        for name in hardships.LIBRARY:
            for seed in range(5):
                h = hardships.make(name, seed, cells)
                caps = h.capacity(t, base) or base
                assert h.growth(t) == 0 or max(caps) == 0 or h.extra_hunger(t) >= 5, (name, side)
    assert make_world(5, "drought").hardship.public()["name"] == "drought"


def test_locusts_strip_the_land_and_eat_the_stores_where_they_pass():
    w = make_world(9, "locusts")
    h = w.hardship
    side, cells = w.size, w.size ** 2
    assert h.eaten(h.params["arrive"] - 1) is None
    where, share = h.eaten(h.params["arrive"] + 10)
    assert 0 < len(where) < cells and share == h.params["bite"]
    caps = h.capacity(h.params["arrive"] + 10, list(w.capacity))
    assert all(caps[i] == 0 for i in where)
    assert len(h.eaten(h.params["end"])[0]) == cells == side * side   # the sky goes black


def test_the_flood_rises_from_the_plains_and_drowns_the_peaks_last():
    w = make_world(12, "flood")
    h = w.hardship
    base = list(w.capacity)
    a, e = h.params["arrive"], h.params["end"]
    assert h.capacity(a - 1, base) is None and h.eaten(a - 1) is None
    mid = (a + e) // 2
    caps = h.capacity(mid, base)
    where, share = h.eaten(mid)
    assert 0 < len(where) < len(base) and share == h.params["wash"]
    assert all(caps[i] == 0 for i in where)
    dry = [base[i] for i in range(len(base)) if i not in where]
    wet = [base[i] for i in where]
    assert sum(dry) / len(dry) > sum(wet) / len(wet)   # the high ground stays dry longest
    h.capacity(e, base)
    assert len(h.eaten(e)[0]) == len(base)              # the last peak goes under

@pytest.mark.parametrize("team", [PlainGovernment, TaxingGovernment, PlainMind, LearningMind])
def test_runs_are_repeatable(team):
    w = make_world(3)
    a, b = run(w, team, max_ticks=SHORT), run(w, team, max_ticks=SHORT)
    a.compute_seconds = b.compute_seconds = 0
    assert asdict(a) == asdict(b)
    assert a.survived == SHORT and a.summary["births"] > 0


def test_nations_die_out_on_a_harsh_world():
    w = make_world(1)
    w.hardship = hardships.make("fading_growth", 0, w.size ** 2)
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
    w.hardship = hardships.make("fading_growth", 0, w.size ** 2)
    w.hardship.params["end"] = 50
    r = run(w, PlainGovernment)
    # the world runs on to the last death, which is shown, not scored
    assert 0 < r.survived <= r.summary["lasted"] == len(r.series["population"]) - 1
    assert r.series["population"][r.summary["lasted"] - 1] > 0


def test_treasury_holds_taxes_under_old_rules():
    r = run(make_world(2, rules="2.3"), TaxingGovernment, max_ticks=SHORT)
    assert max(r.series["treasury"]) > 0 and "piles" not in r.series
    assert "peak_treasury" in r.summary


def test_old_rules_have_no_piles():
    w = make_world(1)
    with pytest.raises(DomainError, match="rules 3.0"):
        run(w, _bad_mind(social=lambda me, v: Act(drop=1.0)), max_ticks=5, rules="2.3")
    r = run(w, examples.Heirs, max_ticks=SHORT, rules="2.3")
    assert r.series["treasury"] and not any(f.get("piles") for f in r.frames)


class DropAll(Government):
    """Tick 0: everyone drops its whole pocket and stays. Tick 1: everyone picks it all up again."""

    class Drop(Law):
        def social(self, view):
            return Act(drop=view.sugar)

    class Pick(Law):
        def social(self, view):
            return Act(pick=1e9)

    def __init__(self):
        self.dropped = 0.0
        self.seen = {}

    def legislate(self, census):
        self.seen[census.tick] = dict(census.piles)
        if census.tick == 0:
            self.dropped = sum(r.sugar for r in census.reports)
            return self.Drop()
        return self.Pick() if census.tick == 1 else Forage()


def test_sugar_has_a_place():
    # rules 3.0: dropped sugar lies on the cell, unrotted under a drought, and can be picked up again
    gov = {}

    class Spy(DropAll):
        def __init__(self):
            super().__init__()
            gov["g"] = self

    r = run(make_world(2, "drought"), Spy, max_ticks=3, frames_every=1)
    g = gov["g"]
    assert "treasury" not in r.series and "peak_piles" in r.summary
    assert abs(r.series["piles"][0] - g.dropped) < 0.01
    # the government sees the piles its members see, and old code's treasury is their sum
    assert g.seen[0] == {} and 0 < sum(g.seen[1].values()) <= g.dropped + 1e-6
    # piles are drawn in the replay: [x, y, sugar]
    assert r.frames[0]["piles"] and all(len(p) == 3 for p in r.frames[0]["piles"])
    # picked up again (only creatures that starved at tick 0 left theirs behind)
    assert r.series["piles"][1] < r.series["piles"][0]


def test_piles_rot_like_any_store():
    gov = {}

    class Spy(DropAll):
        def __init__(self):
            super().__init__()
            gov["g"] = self

    w = make_world(2, "rot")
    rot = w.hardship.spoilage(1)
    r = run(w, Spy, max_ticks=1)
    assert 0.005 <= rot <= 0.02
    assert abs(r.series["piles"][0] - gov["g"].dropped * (1 - rot)) < 0.01


def test_old_tax_and_grant_fall_back_to_drop_and_pick():
    # rules 3.0: an old law's tax is a drop onto the member's own cell, its grant a pick from it
    r = run(make_world(2), TaxingGovernment, max_ticks=SHORT)
    assert max(r.series["piles"]) > 0 and r.survived == SHORT


def test_a_will_reaches_only_a_nearby_heir():
    # under 2.x the old leave their sugar to their heir anywhere; under 3.0 only to an heir on
    # the same or a neighbouring cell, else it falls where they died. Without a will it falls too.
    w = make_world(3)
    old = run(w, examples.Heirs, max_ticks=SHORT, rules="2.3")
    new = run(w, examples.Heirs, max_ticks=SHORT)
    plain = run(w, PlainGovernment, max_ticks=SHORT)
    near = run(w, NearHeirs, max_ticks=SHORT)
    assert sum(old.series["old_age"]) > 0
    assert max(new.series["piles"]) > 0 and max(plain.series["piles"]) > 0
    # an heir next door does inherit: less sugar falls to the land
    assert sum(near.series["piles"]) < sum(plain.series["piles"])


class NearHeirs(PlainGovernment):
    """Everyone names a neighbour as its heir, if it has one."""

    class Rule(Forage):
        def social(self, view):
            a = super().social(view) or Act()
            if view.neighbours:
                a.will = next(iter(view.neighbours.values())).id
            return a

    def legislate(self, census):
        return self.Rule() if census.tick == 0 else None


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
    assert seen[0] == make_world(1).sheet.creatures


def test_ids_parents_and_wills():
    seen = {}

    class Registrar(Government):
        def legislate(self, census):
            seen[census.tick] = [(r.id, r.parents) for r in census.reports]
            return Forage() if census.tick == 0 else None

    run(make_world(3), Registrar, max_ticks=SHORT)
    first = seen[0]
    assert sorted(i for i, _ in first) == list(range(make_world(3).sheet.creatures))
    assert all(p == () for _, p in first)
    children = [(i, p) for i, p in seen[SHORT - 1] if p]
    assert children and all(len(p) == 2 and max(p) < i for i, p in children)

    # leaving sugar to an heir keeps it in the nation
    w = make_world(3)
    plain = run(w, examples.PlainGovernment, max_ticks=SHORT, rules="2.3")
    heirs = run(w, examples.Heirs, max_ticks=SHORT, rules="2.3")
    assert sum(heirs.series["mean_sugar"]) != sum(plain.series["mean_sugar"])


def test_a_will_names_an_id():
    with pytest.raises(DomainError, match="will"):
        run(make_world(1), _bad_mind(social=lambda me, v: Act(will="my son")), max_ticks=5)


def test_rot_wears_down_stored_sugar_after_the_drought():
    h = hardships.make("rot", 1, SIZE * SIZE)   # stocks below: the classic 50 x 50 world
    assert 0.005 <= h.spoilage(0) <= 0.02 and h.spoilage(0) == h.spoilage(MAX_TICKS)
    # even the largest stock a map can grow feeds one light eater for less time than
    # is left after the last field has dried up
    stock, t = 2500 * 2000 * 4.0, 2000
    while stock > 0 and t < MAX_TICKS:
        stock = stock * (1 - 0.005) - 1
        t += 1
    assert t < MAX_TICKS


def test_each_match_keeps_its_own_rules():
    # rules 2.2 scored a nation while any member lived; 2.3 while it could still have children
    w = make_world(1)
    w.hardship = hardships.make("fading_growth", 0, w.size ** 2)
    w.hardship.params["end"] = 50
    old = run(w, PlainGovernment, rules="2.2")
    new = run(w, PlainGovernment, rules="2.3")
    assert old.survived == old.summary["lasted"] >= new.survived
    assert old.series["population"] == new.series["population"]


def test_every_contestant_still_runs_under_the_new_rules():
    from evosoc import referee
    # a 4.0 world (its own creatures, mountains, regrowth and clock) that happens to be 50 x 50:
    # code that takes the size from the view runs anywhere; code that assumes 50 x 50 is its
    # team's business
    w = make_world(65, "rot")
    assert w.size == SIZE and w.sheet.regrowth != 1.0 and w.sheet.creatures != FIRST_CREATURES
    for cid in referee.contestant_ids():
        _, _, cls = referee.load(cid)
        r = run(w, cls, cid, max_ticks=40)
        assert r.summary["lasted"] == 40 and "piles" in r.series


# Rules 4.0: no two worlds alike.

def test_every_map_draws_its_own_world_sheet():
    sheets = [draw_sheet(s) for s in list(range(1, 400)) + [1_007_000 + i for i in range(1, 22)]]
    assert len({s.size for s in sheets}) > 30 and len({s.cap for s in sheets}) > 300
    for s in sheets:
        area = s.size ** 2
        assert 50 <= s.size <= 100 and 3000 <= s.cap <= 8000 and 0.5 <= s.regrowth <= 2.0
        assert round(0.07 * area) <= s.creatures <= round(0.13 * area)
        assert round(2 * area / 2500) <= s.mountains <= round(4 * area / 2500)
    assert draw_sheet(9) == draw_sheet(9) and draw_sheet(9) != draw_sheet(10)
    w = make_world(5)
    assert w.sheet == draw_sheet(5) and w.rules == "4.0"


def test_old_rules_keep_the_classic_world():
    for rules in ("2.2", "2.3", "3.0"):
        w = make_world(1_006_001, "freeze", rules=rules)
        assert draw_sheet(1_006_001, rules) is None
        assert (w.size, w.sheet.creatures, w.sheet.regrowth, w.sheet.cap) == (SIZE, FIRST_CREATURES, 1.0, MAX_TICKS)
        assert 2 <= w.sheet.mountains <= 4 and len(w.capacity) == 2500
    assert compute_limit(SIZE) == COMPUTE_SECONDS == 600 and compute_limit(100) == 2400


def _digest(r):
    d = {"seed": r.seed, "survived": r.survived, "hardship": r.hardship, "series": r.series,
         "summary": r.summary, "frames": r.frames}
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


@pytest.mark.parametrize("seed, hardship, team, rules, ticks, survived, digest", [
    # computed before rules 4.0 existed: whole maps, run to the end, with replay frames
    (1_006_003, "freeze", PlainMind, "3.0", None, 655, "172676b1d4847f51"),
    (1_006_011, "freeze", PlainGovernment, "3.0", None, 667, "0d8c0962aeff6433"),
    (1_004_002, "rot", TaxingGovernment, "2.3", None, 525, "7a89062a33157226"),
    (7, None, PlainMind, "3.0", 300, 300, "b5031bacac53020a"),
])
def test_old_rules_play_exactly_as_before(seed, hardship, team, rules, ticks, survived, digest):
    kw = {"max_ticks": ticks} if ticks else {}
    r = run(make_world(seed, hardship, rules=rules), team, frames_every=25, **kw)
    assert (r.survived, _digest(r)) == (survived, digest)
    assert r.world == {"size": 50, "creatures": 250, "mountains": r.world["mountains"],
                       "regrowth": 1.0, "cap": 5000}


def test_teams_are_told_the_size_and_nothing_else():
    sizes = {}

    class Surveyor(Government):
        def legislate(self, census):
            sizes["census"] = census.size
            sizes["views"] = {v.size for v in census.reports}
            return Forage() if census.tick == 0 else None

    w = make_world(2)
    run(w, Surveyor, max_ticks=2)
    assert sizes == {"census": w.size, "views": {w.size}} and w.size != SIZE
    run(make_world(2, rules="3.0"), Surveyor, max_ticks=2)
    assert sizes["census"] == SIZE
    # the rest of the sheet is nowhere in what a team gets
    assert "size" in View.__slots__ and "size" in Census.__slots__
    for hidden in ("cap", "regrowth", "mountains", "creatures"):
        assert hidden not in View.__slots__ and hidden not in Census.__slots__


def test_the_world_sheet_shapes_the_run():
    w = make_world(15)            # a 74 x 74 rot map, regrowth 0.53
    r = run(w, PlainMind, max_ticks=3, frames_every=1)
    assert len(r.frames[0]["sugar"]) == w.size ** 2 and r.world == w.sheet.public()
    assert all(0 <= x < w.size and 0 <= y < w.size for x, y in r.frames[0]["creatures"])
    # the clock: a map stops at its own cap
    short = Sheet(w.size, w.sheet.creatures, w.sheet.mountains, w.sheet.regrowth, 20)
    w.sheet = short
    assert len(run(w, PlainMind).series["population"]) <= 20
    # regrowth: half as fast as the classic world on the same land
    slow, fast = make_world(5), make_world(5)
    slow.sheet = Sheet(slow.size, slow.sheet.creatures, slow.sheet.mountains, 0.5, 100)
    fast.sheet = Sheet(fast.size, fast.sheet.creatures, fast.sheet.mountains, 1.0, 100)
    a, b = run(slow, PlainMind, max_ticks=1, frames_every=1), run(fast, PlainMind, max_ticks=1, frames_every=1)
    assert sum(map(int, a.frames[0]["sugar"])) < sum(map(int, b.frames[0]["sugar"]))

"""Run one nation on one map, tick by tick, and enforce the House's domain rules.

    run(world, contestant) -> Result

A contestant is a Government subclass (Centralizers) or a Mind subclass
(Decentralizers). The engine owns the physics; the team only answers the two
questions every creature faces each tick: what to do with its neighbours, and
where to go.
"""

from __future__ import annotations

import pickle
import random
import time
from dataclasses import dataclass, field

from .api import DIRS, Act, Census, Government, Law, Me, Mind, Neighbour, View
from .world import FERTILE, RULES, SIZE, World, version  # noqa: F401 (RULES: the current version)

GENE_ERROR = 0.01            # copying error: sd as a share of a gene's range
# Practical limits, equal between the teams: a government's brain is as big as
# the brains of a nation of 1,000 creatures (about the largest a nation gets).
BRAIN_BYTES = 16 * 1024                     # a creature: genes + memory, pickled
MAX_GENES = 1024
GOVERNMENT_BRAIN_BYTES = 1000 * BRAIN_BYTES  # a government: its memory + the law in force
COMPUTE_SECONDS = 600.0      # practical: team code time per map on the classic 50 x 50 world
                             # (rules 4.0: it grows with the map's area)


def compute_limit(size: int) -> float:
    """Practical team code time on a map of this side length: 600 s per 2,500 cells."""
    return COMPUTE_SECONDS * size * size / (SIZE * SIZE)


def has_place(rules: str) -> bool:
    """Rules 3.0, "sugar has a place": no sugar is teleported. It grows on a cell, is
    carried in a pocket or lies in a pile on a cell, and there is no treasury."""
    return version(rules) >= (3, 0)


class DomainError(Exception):
    """A team acted outside its domain or broke an action rule. Fair-play fail."""


class ComputeLimit(Exception):
    """A team used more than the practical compute limit on one map."""


class Creature:
    __slots__ = ("id", "x", "y", "sugar", "age", "vision", "metabolism", "max_age",
                 "signal", "me", "born", "alive", "parents", "will")

    def __init__(self, cid, x, y, sugar, vision, metabolism, max_age, me, born, parents=()):
        self.id = cid
        self.x = x
        self.y = y
        self.sugar = sugar
        self.age = 0
        self.vision = vision
        self.metabolism = metabolism
        self.max_age = max_age
        self.signal = 0.0
        self.me = me
        self.born = born
        self.alive = True
        self.parents = parents
        self.will = None


@dataclass
class Result:
    seed: int
    contestant: str
    survived: int                 # scored: ticks at whose end the nation could still reproduce
    hardship: dict
    series: dict = field(default_factory=dict)   # per tick: population, births, ...
    summary: dict = field(default_factory=dict)
    frames: list = field(default_factory=list)   # optional replay frames
    compute_seconds: float = 0.0
    world: dict = field(default_factory=dict)    # the map's world sheet (public after the match)


def can_reproduce(ages) -> bool:
    """Rules 2.3: a nation survives as long as it is still able to reproduce. Today's test:
    two living members could still have a child together, now or later, i.e. both are no
    older than the end of fertility and their ages differ by at most its span (bodies last
    at least 60 ticks, past fertility, so age alone decides)."""
    lo, hi = FERTILE
    young = sorted(a for a in ages if a <= hi)
    return any(b - a <= hi - lo for a, b in zip(young, young[1:]))


def _near(a: Creature, b: Creature, size: int) -> bool:
    """On the same or a neighbouring cell (sharing an edge), on a torus of this side length."""
    dx, dy = abs(a.x - b.x) % size, abs(a.y - b.y) % size
    return min(dx, size - dx) + min(dy, size - dy) <= 1


def kind_of(contestant) -> str:
    if isinstance(contestant, type) and issubclass(contestant, Mind):
        return "mind"
    if isinstance(contestant, type) and issubclass(contestant, Government):
        return "government"
    raise DomainError(f"{contestant!r} is neither a Government nor a Mind subclass")


def _class_state(cls) -> bytes:
    """Everything on a Mind class that is not a function: must not change."""
    state = {}
    for klass in cls.__mro__:
        if klass is object:
            continue
        for k, v in vars(klass).items():
            if k.startswith("__") or callable(v) or isinstance(v, (staticmethod, classmethod, property)):
                continue
            state[f"{klass.__qualname__}.{k}"] = v
    return pickle.dumps(state)


def _state(obj) -> bytes:
    """A snapshot of an object's attributes, to see whether it changed."""
    try:
        return pickle.dumps(vars(obj) if hasattr(obj, "__dict__") else obj)
    except Exception as e:  # noqa: BLE001
        raise DomainError(f"{type(obj).__name__} must hold only picklable data: {e}") from e


def _check_genes(cls):
    genes = cls.GENES
    if not isinstance(genes, dict) or len(genes) > MAX_GENES:
        raise DomainError(f"GENES must be a dict of at most {MAX_GENES} genes")
    for name, g in genes.items():
        if not (g.lo <= g.start <= g.hi) or not g.lo < g.hi:
            raise DomainError(f"gene {name}: need lo < hi and lo <= start <= hi")


def _num(value, what) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise DomainError(f"{what} must be a number, got {value!r}")
    return float(value)


def run(world: World, contestant, name: str = "", frames_every: int = 0,
        max_ticks: int | None = None, compute_seconds: float | None = None,
        rules: str | None = None) -> Result:
    """Play one nation on one map. By default under the rules the world was drawn under,
    until the world's own clock stops (its sheet's cap), with the practical compute limit
    for its size."""
    rules = world.rules if rules is None else rules
    sheet = world.sheet
    size = sheet.size     # this world's side length (rules 4.0: every map has its own)
    max_ticks = sheet.cap if max_ticks is None else max_ticks
    compute_seconds = compute_limit(size) if compute_seconds is None else compute_seconds
    regrowth = sheet.regrowth
    kind = kind_of(contestant)
    placed = has_place(rules)
    by_children = version(rules) >= (2, 3)   # rules 2.2 scored a nation while any member lived
    physics = random.Random(f"evosoc-physics-{world.seed}")
    dice = random.Random(f"evosoc-dice-{world.seed}")
    hardship = world.hardship
    capacity = list(world.capacity)
    sugar = list(capacity)
    cells = size * size
    pile = [0.0] * cells     # rules 3.0: sugar lying on each cell (not growing; anyone may pick it up)
    grid: list[Creature | None] = [None] * cells

    if kind == "mind":
        _check_genes(contestant)
        genes = contestant.GENES
        start = {k: float(g.start) for k, g in genes.items()}
        class_state = _class_state(contestant)
        social_fn, move_fn = contestant.social, contestant.move
        government = None
    else:
        government = contestant()
        law: Law | None = None
        law_state = b""

    creatures: list[Creature] = []
    next_id = 0
    for b in world.creatures:
        me = Me(dict(start), {}) if kind == "mind" else None
        c = Creature(next_id, b.x, b.y, b.sugar, b.vision, b.metabolism, b.max_age, me, 0)
        next_id += 1
        creatures.append(c)
        grid[b.y * size + b.x] = c

    treasury = 0.0
    team_time = 0.0
    series = {k: [] for k in ("population", "births", "starved", "old_age", "mean_sugar",
                              "hungry", "piles" if placed else "treasury")}
    lifespans: list[int] = []
    frames = []
    gene_log = []  # Decentralizers: mean and sd of each gene every 50 ticks
    law_log = []   # Centralizers: [first, last, law class]: a different law came into force on
                   # every tick from first to last (runs of consecutive ticks, to stay small)
    births_last = deaths_last = 0
    survived = 0     # scored: ticks at whose end the nation could still reproduce
    lasted = 0       # shown: ticks at whose end any member was alive
    able = True
    fert_lo, fert_hi = FERTILE

    def fertile(c: Creature) -> bool:
        return fert_lo <= c.age <= fert_hi

    def view(c: Creature, t: int, extra: int) -> View:
        x, y = c.x, c.y
        seen = [(0, 0, sugar[y * size + x], False)]
        piles = [pile[y * size + x]]
        for dx, dy in DIRS.values():
            for d in range(1, c.vision + 1):
                cx, cy = (x + dx * d) % size, (y + dy * d) % size
                i = cy * size + cx
                seen.append((dx * d, dy * d, sugar[i], grid[i] is not None))
                piles.append(pile[i])
        nb = {}
        for k, (dx, dy) in DIRS.items():
            o = grid[((y + dy) % size) * size + (x + dx) % size]
            if o is not None:
                nb[k] = Neighbour(o.sugar, o.age, o.vision, o.metabolism, fertile(o), o.signal,
                                  o.id, o.parents)
        return View(t, x, y, c.sugar, c.age, c.vision, c.metabolism, c.metabolism + extra,
                    c.max_age, fertile(c), c.signal, tuple(seen), nb, dice.random(),
                    c.id, c.parents, c.will, tuple(piles), size)

    def neighbour_of(c: Creature, direction) -> Creature | None:
        if direction not in DIRS:
            raise DomainError(f"unknown direction {direction!r}")
        dx, dy = DIRS[direction]
        return grid[((c.y + dy) % size) * size + (c.x + dx) % size]

    def clamp_genome(c: Creature):
        g = c.me.genome
        if g.keys() != genes.keys():
            raise DomainError("a creature may change its gene values, not its menu")
        for k, spec in genes.items():
            v = _num(g[k], f"gene {k}")
            g[k] = spec.lo if v < spec.lo else spec.hi if v > spec.hi else v

    def team_call(fn, *args):
        nonlocal team_time
        t0 = time.perf_counter()
        out = fn(*args)
        team_time += time.perf_counter() - t0
        return out

    for t in range(max_ticks):
        living = [c for c in creatures if c.alive]
        if not living:
            break
        extra = hardship.extra_hunger(t)

        # 1. Look around. 2. The government (if any) legislates from its members' reports.
        views = [view(c, t, extra) for c in living]
        if government is not None:
            seen_piles = {}
            if placed:  # rules 3.0: the government knows the piles its members can see
                for v in views:
                    for (dx, dy, _, _), p in zip(v.cells, v.piles):
                        if p > 0:
                            seen_piles[((v.x + dx) % size, (v.y + dy) % size)] = p
                treasury = sum(seen_piles.values())
            new = team_call(government.legislate, Census(t, treasury, tuple(views),
                                                         births_last, deaths_last, seen_piles, size))
            if new is not None:
                if not isinstance(new, Law):
                    raise DomainError("legislate() must return a Law or None")
                law = new
            if law is None:
                law = Law()
            new_state = _state(law)
            cls_name = type(law).__name__
            if t == 0 or new_state != law_state or cls_name != law_log[-1][2]:
                if law_log and law_log[-1][1] == t - 1 and law_log[-1][2] == cls_name:
                    law_log[-1][1] = t
                else:
                    law_log.append([t, t, cls_name])
            law_state = new_state

        # 3. Social phase: everyone decides on the same snapshot.
        acts: list[Act | None] = []
        for c, v in zip(living, views):
            if kind == "mind":
                a = team_call(social_fn, c.me, v)
                clamp_genome(c)
            else:
                a = team_call(law.social, v)
            if a is not None and not isinstance(a, Act):
                raise DomainError("social() must return an Act or None")
            if a is not None and kind == "mind" and (a.tax or a.grant):
                raise DomainError("only a government's law can tax or grant")
            if a is not None and not placed and (a.drop or a.pick):
                raise DomainError(f"drop and pick need rules 3.0 (this run: rules {rules})")
            acts.append(a)

        births = 0
        if placed:
            # drops (rules 3.0): sugar leaves the pocket onto the creature's own cell. An old
            # law's tax is a drop (rules 3.0 fallback).
            for c, a in zip(living, acts):
                if a is not None and (a.drop or a.tax):
                    put = min(max(0.0, _num(a.drop, "drop")) + max(0.0, _num(a.tax, "tax")), c.sugar)
                    c.sugar -= put
                    pile[c.y * size + c.x] += put
        else:
            # taxes
            for c, a in zip(living, acts):
                if a is not None and a.tax:
                    pay = min(max(0.0, _num(a.tax, "tax")), c.sugar)
                    c.sugar -= pay
                    treasury += pay
        # gifts, in random order
        order = list(range(len(living)))
        physics.shuffle(order)
        for i in order:
            c, a = living[i], acts[i]
            if a is None or a.give is None:
                continue
            o = neighbour_of(c, a.give)
            if o is None:
                raise DomainError(f"gift to an empty cell ({a.give})")
            amount = min(max(0.0, _num(a.amount, "amount")), c.sugar)
            c.sugar -= amount
            o.sugar += amount
        # children: both parents must ask each other
        index = {c.id: i for i, c in enumerate(living)}
        pairs = []
        for i, (c, a) in enumerate(zip(living, acts)):
            if a is None or a.mate is None:
                continue
            o = neighbour_of(c, a.mate)
            if o is None:
                raise DomainError(f"mate request to an empty cell ({a.mate})")
            j = index.get(o.id)
            if j is None or j <= i:
                continue
            b = acts[j]
            if b is not None and b.mate is not None and neighbour_of(o, b.mate) is c:
                pairs.append((i, j))
        physics.shuffle(pairs)
        mated = set()
        for i, j in pairs:
            p, q = living[i], living[j]
            if i in mated or j in mated or not (fertile(p) and fertile(q)):
                continue
            free = []
            for parent in (p, q):
                for dx, dy in DIRS.values():
                    k = ((parent.y + dy) % size) * size + (parent.x + dx) % size
                    if grid[k] is None and k not in free:
                        free.append(k)
            if not free:
                continue
            ep = min(max(0.0, _num(acts[i].endow, "endow")), p.sugar)
            eq = min(max(0.0, _num(acts[j].endow, "endow")), q.sugar)
            p.sugar -= ep
            q.sugar -= eq
            k = physics.choice(free)
            pick = lambda a, b: a if physics.random() < 0.5 else b  # noqa: E731
            me = None
            if kind == "mind":
                genome = {}
                for name_, spec in genes.items():
                    v = pick(p.me.genome[name_], q.me.genome[name_])
                    v += physics.gauss(0.0, GENE_ERROR * (spec.hi - spec.lo))
                    genome[name_] = min(spec.hi, max(spec.lo, v))
                me = Me(genome, {})
            child = Creature(next_id, k % size, k // size, ep + eq, pick(p.vision, q.vision),
                             pick(p.metabolism, q.metabolism), pick(p.max_age, q.max_age), me, t,
                             (p.id, q.id))
            next_id += 1
            creatures.append(child)
            grid[k] = child
            mated.update((i, j))
            births += 1
        if placed:
            # picks (rules 3.0): sugar from the pile on the creature's own cell into its pocket.
            # An old law's grant is a pick (rules 3.0 fallback). One creature per cell.
            for c, a in zip(living, acts):
                if a is not None and (a.pick or a.grant):
                    i = c.y * size + c.x
                    take = min(max(0.0, _num(a.pick, "pick")) + max(0.0, _num(a.grant, "grant")), pile[i])
                    c.sugar += take
                    pile[i] -= take
                    if pile[i] < 1e-9:
                        pile[i] = 0.0
        # grants, paid pro rata if the treasury is short
        asks = [] if placed else [(c, max(0.0, _num(a.grant, "grant"))) for c, a in zip(living, acts)
                                  if a is not None and a.grant]
        total = sum(g for _, g in asks)
        if total > 0:
            share = min(1.0, treasury / total)
            for c, g in asks:
                c.sugar += g * share
            treasury = max(0.0, treasury - total * share)
        # signals and wills
        for c, a in zip(living, acts):
            if a is None:
                continue
            if a.signal is not None:
                c.signal = min(1.0, max(0.0, _num(a.signal, "signal")))
            if a.will is not None:
                if isinstance(a.will, bool) or not isinstance(a.will, int):
                    raise DomainError(f"a will names a creature id (an int), got {a.will!r}")
                c.will = None if a.will < 0 else a.will

        # 4. Move phase: one at a time in random order; each looks again first.
        physics.shuffle(living)
        for c in living:
            v = view(c, t, extra)
            if kind == "mind":
                m = team_call(move_fn, c.me, v)
                clamp_genome(c)
            else:
                m = team_call(law.move, v)
            if m is not None and tuple(m) != (0, 0):
                m = tuple(m)
                target = next((cell for cell in v.cells if (cell[0], cell[1]) == m), None)
                if target is None:
                    raise DomainError(f"move {m} is not to a visible cell")
                if target[3]:
                    raise DomainError(f"move {m} is to an occupied cell")
                grid[c.y * size + c.x] = None
                c.x, c.y = (c.x + m[0]) % size, (c.y + m[1]) % size
                grid[c.y * size + c.x] = c
            i = c.y * size + c.x
            c.sugar += sugar[i]
            sugar[i] = 0.0

        # 5. Eat, age, die.
        starved = old = hungry = 0
        estates = []
        for c in creatures:
            if not c.alive:
                continue
            need = c.metabolism + extra
            if c.sugar < need:
                hungry += 1
            c.sugar -= need
            c.age += 1
            if c.sugar < 0 or c.age > c.max_age:
                c.alive = False
                grid[c.y * size + c.x] = None
                lifespans.append(c.age)
                if c.sugar < 0:
                    starved += 1
                else:
                    old += 1
                if c.sugar > 0:  # only the old die with sugar; under rules 2.x only a will passes it on
                    estates.append((c, c.will, c.sugar))
        creatures = [c for c in creatures if c.alive]
        if estates:
            by_id = {c.id: c for c in creatures}
            for dead, heir, amount in estates:
                h = by_id.get(heir)
                if not placed:  # what the old leave behind goes to their heir, if the heir is alive
                    if h is not None:
                        h.sugar += amount
                elif h is not None and _near(dead, h, size):
                    h.sugar += amount     # rules 3.0: a will reaches an heir on this or a neighbouring cell
                else:
                    pile[dead.y * size + dead.x] += amount   # otherwise the pocket falls where it died

        # 6. Stored sugar rots (if the hardship says so), then the land regrows, as harsh
        # as the hardship allows.
        rot = hardship.spoilage(t + 1)
        if rot:
            keep = 1.0 - rot
            for c in creatures:
                if c.sugar > 0:
                    c.sugar *= keep
            treasury *= keep
            if placed:  # piles are stored sugar too
                for i in range(cells):
                    if pile[i]:
                        pile[i] *= keep
        eaten = hardship.eaten(t + 1)   # some hardships eat stores only where they strike
        if eaten:
            where, share = eaten
            keep = 1.0 - share
            for c in creatures:
                if c.sugar > 0 and c.y * size + c.x in where:
                    c.sugar *= keep
            if placed:
                for i in where:
                    if pile[i]:
                        pile[i] *= keep
        g = hardship.growth(t + 1) * regrowth   # rules 4.0: the world's own regrowth factor
        caps = hardship.capacity(t + 1, capacity) or capacity
        for i in range(cells):
            s = sugar[i] + g
            cap = caps[i]
            sugar[i] = cap if s > cap else s

        # 7. Checks and records.
        if kind == "mind":
            if _class_state(contestant) != class_state:
                raise DomainError("a Mind class must not change (no shared state between creatures)")
            if t % 50 == 0:
                for c in creatures:
                    if len(pickle.dumps((c.me.genome, c.me.memory))) > BRAIN_BYTES:
                        raise DomainError(f"a creature's brain (genes + memory) is over {BRAIN_BYTES} bytes")
        else:
            if _state(law) != law_state:
                raise DomainError("a Law must not change while in force; legislate a new one")
            if t % 50 == 0 and len(_state(government)) + len(law_state) > GOVERNMENT_BRAIN_BYTES:
                raise DomainError(f"the government's brain (memory + law) is over "
                                  f"{GOVERNMENT_BRAIN_BYTES} bytes")
        if team_time > compute_seconds:
            raise ComputeLimit(f"team code used {team_time:.0f} s on map {world.seed}")

        pop = len(creatures)
        series["population"].append(pop)
        series["births"].append(births)
        series["starved"].append(starved)
        series["old_age"].append(old)
        series["mean_sugar"].append(round(sum(c.sugar for c in creatures) / pop, 3) if pop else 0.0)
        series["hungry"].append(hungry)
        if placed:
            series["piles"].append(round(sum(pile), 3))
        else:
            series["treasury"].append(round(treasury, 3))
        births_last, deaths_last = births, starved + old
        if pop:
            lasted = t + 1
        if by_children:
            able = able and can_reproduce(c.age for c in creatures)  # once lost, never regained
        else:
            able = pop > 0
        if able:
            survived = t + 1
        if kind == "mind" and t % 50 == 0 and pop:
            stats = {}
            for k in genes:
                vals = [c.me.genome[k] for c in creatures]
                mean = sum(vals) / pop
                sd = (sum((v - mean) ** 2 for v in vals) / pop) ** 0.5
                stats[k] = [round(mean, 4), round(sd, 4)]
            gene_log.append({"tick": t, **stats})
        if frames_every and t % frames_every == 0:
            frame = {"tick": t, "creatures": [[c.x, c.y] for c in creatures],
                     "sugar": "".join(str(min(9, int(s * 2))) for s in sugar)}
            if placed:  # piles of at least one sugar: [x, y, sugar]
                frame["piles"] = [[i % size, i // size, round(p)] for i, p in enumerate(pile) if p >= 1]
            frames.append(frame)

    lived = len(lifespans) or 1
    creature_ticks = sum(series["population"]) or 1
    summary = {
        "lasted": lasted,
        "peak_population": max(series["population"], default=0),
        "creature_ticks": sum(series["population"]),
        "births": sum(series["births"]),
        "mean_lifespan": round(sum(lifespans) / lived, 2),
        "starved_share": round(sum(series["starved"]) / lived, 3),
        "hungry_share": round(sum(series["hungry"]) / creature_ticks, 3),
    }
    if placed:
        summary["peak_piles"] = max(series["piles"], default=0.0)
    else:
        summary["peak_treasury"] = max(series["treasury"], default=0.0)
    if kind == "mind":
        series["genes"] = gene_log
    else:
        series["laws"] = law_log
    return Result(world.seed, name, survived, hardship.public(), series, summary, frames,
                  round(team_time, 2), sheet.public())

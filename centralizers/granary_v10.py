"""The Patient Granary: a field that grows back is taken off the list of the dead.

The Nursery Granary kept a list of dead fields, and nothing ever came off it. Under the
cold that was right, because frozen land stays frozen. Under the locusts it was wrong: a
swarm strips a field only while it passes over, and the field grows back behind it. The
Nursery Granary wrote off most of its land within two hundred ticks of the first swarm,
sized its nation to fit the books rather than the land, and took down its signposts to
fields that were still growing.

The Patient Granary keeps the Nursery Granary's one law (rations by class, signposts on
every cell, children by licence at the hearth, never a name) and looks twice: a field
seen bare and later seen growing again comes off the list. Once enough fields have come
back, the government knows the blight moves on rather than stays; from then on the
nursery clause holds even while the blight bites its piles (which it measures like rot),
so the nation keeps having children to the very end.

Two citizens in the same situation, on the same cell, are always told the same thing.
"""

from __future__ import annotations

import math

from evosoc.api import Act, Government, Law

NAME = "The Patient Granary"
IDEA = ("The Nursery Granary's one law, with a second look: a field that grows back comes off "
        "the list of the dead, and a blight that moves on keeps the nursery open.")
BATTLE_CRY = "We wrote it off once. We were wrong. We look again."

ORDER = ("N", "E", "S", "W")
WORLD_END = 3000         # every hardship ends every world by then (rules 4.0: the clock is hidden)
TAIL = 300               # the stores carry the class this long after the last field dies
# Settings, chosen on training seeds.
RESERVE_TICKS = 4        # a citizen keeps this many ticks of hunger; the rest is put down
ENDOW = 6.0              # what each parent gives a child, on top of the hardship's extra hunger
PER_LIVE_CELL = 0.35     # the nation aims at this many citizens per field still alive
LIFESPAN = 80            # rough lifespan, to plan births
CROWD = 2                # a crowded idle citizen steps away, to make room for children
TREND_TICKS = 30         # how slowly the government smooths the stores' trend
MIN_COUPLES = 2          # licences for at least this many couples, so the nation renews
CORE = 2                 # the ration class holds at least this many
RELAY = 8.0              # one on a cairn hands a rationed neighbour up to this many ticks of hunger
FEED_MET = 1             # the ration class burns at most this much (or what its core burns)
BREED_MET = 1            # licensed bodies burn at most this much (or what the lightest few burn)
FED_TICKS = 2            # a rationed citizen is topped up to this many ticks of hunger
ROT_MIN = 0.001          # a measured rot above this counts as rot
IDLE = 1.0               # a citizen with no more than this in sight is idle
LEAD = 40                # under rot, births are planned for the land this many ticks ahead
YOUNG_AGE = 25           # citizens younger than this count as the nation's future
YOUNG_FLOOR = 12         # while fewer are young (no rot), license a share of the nation
YOUNG_SHARE = 0.5        # ...as couples per citizen, i.e. every able body
YOUNG_MIN = 6            # while fewer are young, at least one couple is licensed
LOAD_TICKS = 30          # a rationed citizen at a cairn picks up this many ticks of hunger
CHUNK = 8.0              # a surplus is put down only in chunks this big, or onto a cairn
MIN_CAIRN = 3.0          # smaller piles get no signpost
ARK_K = 1.0              # under rot, the class grows by what the stores lose to rot
FUTURE_AGE = 50          # up to this age a citizen can still have children
HOME = 3                 # an idle citizen with no field to go to stays this close to a cairn
MIN_FIELD = 1.0          # a field gets a signpost while it should hold at least this much
MEET = 5                 # this close to the hearth, a licensed citizen looks for company
REVIVED = 20             # this many written-off fields seen growing again: the blight moves on


def _dist(ax, ay, bx, by, n):
    dx = abs(ax - bx) % n
    dy = abs(ay - by) % n
    return min(dx, n - dx) + min(dy, n - dy)


def _toward(view, tx, ty):
    """The visible free cell that brings a citizen closest to (tx, ty) on the torus."""
    n = view.size
    best, best_d, best_s = (0, 0), _dist(view.x, view.y, tx, ty, n), view.cells[0][2]
    for dx, dy, sugar, occupied in view.cells[1:]:
        if occupied:
            continue
        d = _dist(view.x + dx, view.y + dy, tx, ty, n)
        if d < best_d or (d == best_d and sugar > best_s):
            best, best_d, best_s = (dx, dy), d, sugar
    return best


def _spread(view):
    """Out of a crowd: the richest free cell in sight, nearest first, even if no richer."""
    free = [(-s, abs(dx) + abs(dy), dx, dy) for dx, dy, s, occ in view.cells[1:] if not occ]
    if not free:
        return (0, 0)
    _, _, dx, dy = min(free)
    return (dx, dy)


def _company(view):
    """A free cell beside the nearest other citizen in sight (None if a neighbour is
    already there or nobody is in sight)."""
    if view.neighbours:
        return None
    free = {(dx, dy) for dx, dy, s, occ in view.cells[1:] if not occ}
    best, best_d = None, None
    for dx, dy, _, occ in view.cells[1:]:
        if not occ:
            continue
        sx = (dx > 0) - (dx < 0)
        sy = (dy > 0) - (dy < 0)
        tgt = (dx - sx, dy - sy)
        d = abs(dx) + abs(dy)
        if tgt in free and (best_d is None or d < best_d):
            best, best_d = tgt, d
    return best


def _endow(view):
    """A parent's share of a child's start: enough to outlive its first ticks at today's
    hunger, which the hardship may have raised for everyone alike."""
    return ENDOW + view.hunger - view.metabolism


def _keep(view, licensed, fed):
    ticks = LOAD_TICKS if fed else RESERVE_TICKS
    return view.hunger * ticks + (_endow(view) if licensed else 0.0)


def _want(view, licensed):
    return view.hunger * FED_TICKS + (_endow(view) if licensed else 0.0)


def _in_sight(view):
    return max((s for dx, dy, s, occ in view.cells if not occ or (dx, dy) == (0, 0)), default=0.0)


def _flood(n, targets):
    """The signposts: for every cell of the land, the nearest target (as a cell index,
    -1 if none) and the steps to it."""
    near = [-1] * (n * n)
    steps = [0] * (n * n)
    frontier = []
    for c in sorted(targets):
        i = c[1] * n + c[0]
        near[i] = i
        frontier.append(i)
    d = 0
    while frontier:
        d += 1
        nxt = []
        for i in frontier:
            x, y = i % n, i // n
            for j in (y * n + (x + 1) % n, y * n + (x - 1) % n,
                      ((y + 1) % n) * n + x, ((y - 1) % n) * n + x):
                if near[j] < 0:
                    near[j] = near[i]
                    steps[j] = d
                    nxt.append(j)
        frontier = nxt
    return tuple(near), tuple(steps)


class Decree(Law):
    """The one law, the same for every citizen.

    Licence: fertile, at least three ticks from the end of life, burning at most
    `breed_met`, carrying a child's share and two ticks of hunger, and with a body at or
    above the line `licence` (keener sight first, then youth). A licensed citizen shows
    it, has a child with the lightest-eating licensed neighbour, and with nobody licensed
    beside it walks to the hearth and to company there.

    Ration class: licensed, or burning at most the line's metabolism and below the line
    `ration` (less hunger first, then youth). A member of the class picks up a load from
    the cairn it stands on, hands the poorest member of the class beside it some food, and
    when it would run short before it got there, follows the signpost to the nearest cairn.

    Everyone keeps a few ticks of hunger (a load, in the class) and puts the rest down, in
    a chunk or onto a cairn; on the last day, everything. With nothing in sight, follow the
    signpost to the nearest living field, or stay near a cairn; else gather where sugar is
    richest.
    """

    def __init__(self, size, breed_met, licence, ration, cairn, cairn_steps, field,
                 field_steps, hearth):
        self.size = size
        self.breed_met = breed_met
        self.licence = licence           # (vision, -age): bodies at or above it are licensed
        self.ration = ration             # (hunger, age, metabolism): the ration class's line
        self.cairn = cairn               # cell index -> index of the nearest cairn (-1: none)
        self.cairn_steps = cairn_steps
        self.field = field               # cell index -> index of the nearest living field
        self.field_steps = field_steps
        self.hearth = hearth             # (x, y) of the biggest cairn, or None

    def licensed(self, v):
        return (v.fertile and v.age + 3 < v.max_age and v.metabolism <= self.breed_met
                and (v.vision, -v.age) >= self.licence and v.sugar >= _endow(v) + 2 * v.hunger)

    def in_class(self, metabolism, hunger, age):
        line_hunger, line_age, line_met = self.ration
        return metabolism <= line_met and (
            hunger < line_hunger or (hunger == line_hunger and age <= line_age))

    def rationed(self, v, licensed):
        return licensed or self.in_class(v.metabolism, v.hunger, v.age)

    def social(self, view):
        a = Act()
        if view.age >= view.max_age:
            a.drop = view.sugar           # the last day's sugar stays with the nation
            return a
        licensed = self.licensed(view)
        a.signal = 1.0 if licensed else 0.0
        mate = None
        if licensed:
            key = None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None or n.signal < 0.5 or not n.fertile or n.metabolism > self.breed_met:
                    continue
                k = (-n.metabolism, n.sugar)
                if key is None or k > key:
                    mate, key = d, k
        fed = self.rationed(view, licensed)
        keep = _keep(view, licensed, fed)
        left = view.sugar
        if left > keep and (left - keep >= CHUNK or view.pile > 0):
            a.drop = left - keep
            left = keep
        if mate is not None:
            a.mate = mate
            a.endow = min(_endow(view), left)
            left -= a.endow
        if fed and view.pile > 0:
            want = _want(view, licensed and mate is None)
            if left < want:
                a.pick = min(view.pile, keep - left)
            if RELAY:
                # The hand at the cairn: pass food to the poorest member of the class beside
                # it, and pick up again what was given.
                extra = view.hunger - view.metabolism
                low = None
                for d in ORDER:
                    n = view.neighbours.get(d)
                    if n is None or not self.in_class(n.metabolism, n.metabolism + extra, n.age):
                        continue
                    if low is None or n.sugar < low[0]:
                        low = (n.sugar, d)
                if low is not None:
                    gift = min(RELAY * view.hunger - low[0], left)
                    if gift > 0:
                        a.give, a.amount = low[1], gift
                        left -= gift
                        a.pick = min(view.pile, max(a.pick, keep - left))
        return a

    def _signpost(self, post, i):
        c = post[i]
        return None if c < 0 else (c % self.size, c // self.size)

    def move(self, view):
        i = view.y * self.size + view.x
        licensed = self.licensed(view)
        if view.pile <= 0 and self.cairn[i] >= 0 and self.rationed(view, licensed):
            trip = math.ceil(self.cairn_steps[i] / view.vision) + 1
            if view.sugar < _want(view, licensed) + view.hunger * trip:
                return _toward(view, *self._signpost(self.cairn, i))
        if licensed and not any(n.signal >= 0.5 for n in view.neighbours.values()):
            h = self.hearth
            if h is not None and _dist(view.x, view.y, h[0], h[1], self.size) > MEET:
                return _toward(view, *h)
            to = _company(view)
            if to is not None:
                return to
        if _in_sight(view) <= IDLE:
            field = self._signpost(self.field, i)
            if field is None and self.cairn[i] >= 0 and self.cairn_steps[i] > HOME:
                field = self._signpost(self.cairn, i)
            if field is not None:
                return _toward(view, *field)
        best = view.best_cell()
        if best == (0, 0) and len(view.neighbours) >= CROWD and not licensed:
            return _spread(view)
        return best


class Government(Government):
    """Measures the land, the cairns and the nation, and passes the law: the ration line,
    the licence line, the signposts and the hearth."""

    def __init__(self):
        self.rich = None         # cells that held sugar at the start (estimated)
        self.last = 0.0          # the stores a tick ago
        self.trend = 0.0         # smoothed change of the stores per tick
        self.rot = 0.0           # the share of stored sugar that rots per tick (measured)
        self.fields = {}         # (x, y) -> (sugar, tick) last seen there, for cells that grew sugar
        self.dead = set()        # cells that grew sugar once and were seen bare since
        self.cap = {}            # (x, y) -> the most sugar ever seen there
        self.ledger = {}         # (x, y) -> sugar believed to lie there (the cairns)
        self.quiet = {}          # cairns seen last tick with nobody on them: (x, y) -> sugar
        self.now = 0
        self.n = 50              # the map's side, told every tick
        self.revived = 0         # written-off fields later seen growing again

    def _survey(self, reports, piles):
        seen = {}
        for v in reports:
            for dx, dy, s, occ in v.cells:
                c = ((v.x + dx) % self.n, (v.y + dy) % self.n)
                seen[c] = seen.get(c, False) or occ
                if s > 0:
                    self.fields[c] = (s, self.now)
                    if s > self.cap.get(c, 0.0):
                        self.cap[c] = s
                    if c in self.dead:
                        # It grows again: the field was only passed over, not lost.
                        self.dead.discard(c)
                        self.revived += 1
                elif c in self.fields and c not in self.dead:
                    self.dead.add(c)
        # Rot, measured on cairns nobody stood on: what is left of them a tick later.
        ratios = sorted(piles[c] / p for c, p in self.quiet.items() if c in seen and c in piles)
        if len(ratios) >= 3:
            r = 1.0 - ratios[len(ratios) // 2]
            self.rot = r if ROT_MIN < r < 0.2 else 0.0
        keep = 1.0 - self.rot
        ledger = {c: p * keep for c, p in self.ledger.items() if c not in seen and p * keep >= 0.5}
        for c, p in piles.items():
            if p >= 0.5:
                ledger[c] = p
        self.ledger = ledger
        self.quiet = {c: p for c, p in piles.items() if p > 5 and not seen[c]}

    def legislate(self, census):
        reports = census.reports
        t = census.tick
        self.n = census.size
        if self.rich is None:
            seen = {}
            for v in reports:
                for dx, dy, s, _ in v.cells:
                    seen[((v.x + dx) % self.n, (v.y + dy) % self.n)] = s
            self.rich = sum(1 for s in seen.values() if s > 0) * self.n * self.n / max(1, len(seen))
        self.now = t
        self._survey(reports, census.piles)
        stores = sum(self.ledger.values())
        self.trend += (stores - self.last - self.trend) / TREND_TICKS
        self.last = stores

        # The live land: the share of known fields not yet seen dead.
        known = len(self.fields)
        alive_share = 1.0 - len(self.dead) / known if known else 1.0
        live = self.rich * alive_share
        dead_share = 1.0 - alive_share
        end = t / dead_share if dead_share > 0.03 and t > 50 else None

        # How many the cairns can carry: the cheapest and youngest first.
        ranked = sorted(reports, key=lambda v: (v.hunger, v.age))
        pop = len(reports)
        if self.rot:
            # Stores rot: nothing outlasts the clock, so the nation is sized by the live land.
            listed = ranked[:max(CORE, math.ceil(PER_LIVE_CELL * live))]
            # The ark: what rots anyway each tick may as well feed the young.
            budget = self.rot * stores * ARK_K - sum(v.hunger for v in listed)
            rest = sorted(ranked[len(listed):], key=lambda v: (v.age > FUTURE_AGE, v.hunger, v.age))
            for v in rest:
                if budget < v.hunger:
                    break
                listed.append(v)
                budget -= v.hunger
            ahead = live if end is None else self.rich * max(0.0, 1.0 - (t + LEAD) / end)
            target = max(CORE, PER_LIVE_CELL * ahead)
        else:
            # While the stores shrink: as many as they can feed until the end of time.
            shrinking = self.trend < 0 and t >= 100
            if shrinking:
                horizon = WORLD_END - t
                if end is not None:
                    horizon = min(horizon, max(0.0, end - t) + TAIL)
                budget = stores / max(1.0, horizon)
                listed, spent = [], 0.0
                for v in ranked:
                    spent += v.hunger
                    if spent > budget and len(listed) >= CORE:
                        break
                    listed.append(v)
            else:
                listed = ranked
            target = PER_LIVE_CELL * live
            if len(listed) < pop:
                target = min(target, len(listed))

        # Births, to replace the dead and grow towards the target: the licence line is drawn
        # so that about two citizens per couple wanted hold a licence.
        couples = math.ceil(pop / LIFESPAN + (target - pop) / 20)
        if not self.rot or self.revived >= REVIVED:
            # (A blight that moves on bites the piles it passes; the nursery stays open.)
            couples = max(MIN_COUPLES, couples)
            if sum(1 for v in reports if v.age < YOUNG_AGE) < YOUNG_FLOOR:
                couples = max(couples, math.ceil(pop * YOUNG_SHARE))
        elif sum(1 for v in reports if v.age < YOUNG_AGE) < YOUNG_MIN:
            couples = max(1, couples)
        able = [v for v in listed if v.fertile and v.age + 3 < v.max_age]
        mets = sorted(v.metabolism for v in able)
        breed_met = max(BREED_MET, mets[min(len(mets), 2 * MIN_COUPLES) - 1]) if mets else BREED_MET
        bodies = sorted(((v.vision, -v.age) for v in able
                         if v.metabolism <= breed_met and v.sugar >= _endow(v) + 2 * v.hunger),
                        reverse=True)
        if couples <= 0:
            licence = (99, 0)                    # nobody
        elif len(bodies) <= 2 * couples:
            licence = (0, -10 ** 9)              # every able body
        else:
            licence = bodies[2 * couples - 1]

        # The ration line: the licensed first, then the list in order while the cairns pay.
        probe = Decree(self.n, breed_met, licence, (0, -1, 0), (), (), (), (), None)
        feed_met = max(FEED_MET, listed[min(len(listed), CORE) - 1].metabolism) if listed else 0
        asks = 0.0
        others = []
        for v in ranked:
            if probe.licensed(v):
                asks += max(0.0, _want(v, True) - min(v.sugar, _keep(v, True, True)))
            else:
                others.append(v)
        on_list = set(map(id, listed))       # the reports themselves, not citizen ids
        line, cut = None, False
        for v in others:
            if id(v) not in on_list:
                cut = True
                break
            if v.metabolism > feed_met:
                continue
            ask = max(0.0, _want(v, False) - min(v.sugar, _keep(v, False, True)))
            if asks + ask > stores:
                cut = True
                continue
            asks += ask
            line = v
        if not cut:
            ration = (float("inf"), float("inf"), feed_met)
        elif line is not None:
            ration = (line.hunger, line.age, feed_met)
        else:
            ration = (0, -1, 0)                  # only the licensed

        # The signposts and the hearth.
        cairns = [c for c, p in self.ledger.items() if p >= MIN_CAIRN]
        cairn, cairn_steps = _flood(self.n, cairns)
        alive = []
        for c in self.fields:
            if c in self.dead:
                continue
            s, seen = self.fields[c]
            if min(self.cap[c], s + t - seen) >= MIN_FIELD:
                alive.append(c)
        field, field_steps = _flood(self.n, alive)
        hearth = max(cairns, key=lambda c: (self.ledger[c], c)) if cairns else None
        return Decree(self.n, breed_met, licence, ration, cairn, cairn_steps, field,
                      field_steps, hearth)

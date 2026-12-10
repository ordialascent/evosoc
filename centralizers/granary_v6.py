"""The Ark Granary: the Cairn Granary, which no longer lets its young starve beside full stores.

The Cairn Granary kept a ledger of every pile its citizens put down and sent whoever ran short
to the nearest one. Under rot it sized its ration list by the fields still alive, so when the
last fields died the list shrank to two, and the children born in the endgame starved within a
few ticks while thousands of sugar rotted in the cairns. Rotting sugar is lost anyway: here the
government feeds, on top of the list, as many citizens as what the stores lose to rot each tick
can feed, the youngest first (citizens past the age of children don't keep the nation alive),
and in the lean endgame it no longer cuts off citizens young enough to have children.
"""

from __future__ import annotations

import math

from evosoc.api import Act, Government, Law

NAME = "The Ark Granary"
IDEA = ("When stores rot, spend what rots each tick on feeding the young, so the children born "
        "at the end of the world don't starve beside full cairns.")
BATTLE_CRY = "What would rot feeds the children."

SIZE = 50
HORIZON = 5000           # the longest a map can last
# Settings, chosen on training seeds.
RESERVE_TICKS = 4        # a citizen keeps this many ticks of hunger; the rest is taxed
ENDOW = 6.0              # what each parent gives a child, on top of the hardship's extra hunger
PER_LIVE_CELL = 0.35     # the nation aims at this many citizens per field still alive
LIFESPAN = 80            # rough lifespan, to plan births
CROWD = 2                # a crowded idle citizen steps away, to make room for children
TREND_TICKS = 30         # how slowly the government smooths the stores' trend
MIN_COUPLES = 2          # couples planned at least, so the nation renews
CORE = 2                 # the granary always feeds at least this many
FEED_MET = 1             # only citizens who burn at most this much are fed
BREED_MET = 1            # only citizens who burn at most this much become parents
FED_TICKS = 2            # a fed citizen is topped up to this many ticks of hunger
ROT_MIN = 0.001          # a measured rot above this counts as rot
SEND = 40                # idle citizens sent to known fields per tick, at most
IDLE = 1.0               # a citizen with no more than this in sight is idle
LEAD = 40                # under rot, births are planned for the land this many ticks ahead
YOUNG_AGE = 25           # citizens younger than this count as the nation's future
LEAN_K = 1.0             # under rot, this many rot-lifetimes before the last field dies,
                         # only parents, the core and citizens with sugar in sight are fed
YOUNG_MIN = 6            # while fewer are young, at least one couple is planned
LOAD_TICKS = 12          # a citizen at a cairn picks up this many ticks of hunger
CHUNK = 8.0              # a surplus is put down only in chunks this big, or onto a cairn
MIN_CAIRN = 3.0          # smaller piles are not worth the walk
ARK_K = 1.0              # under rot, the young are fed up to this many times what the stores lose to rot
FUTURE_AGE = 50          # citizens up to this age can still have children: the ark feeds them first
HOME = 3                 # an idle citizen with no field to go to stays this close to a cairn


def _dist(ax, ay, bx, by):
    dx = abs(ax - bx) % SIZE
    dy = abs(ay - by) % SIZE
    return min(dx, SIZE - dx) + min(dy, SIZE - dy)


def _toward(view, tx, ty):
    """The visible free cell that brings a citizen closest to (tx, ty) on the torus."""
    best, best_d, best_s = (0, 0), _dist(view.x, view.y, tx, ty), view.cells[0][2]
    for dx, dy, sugar, occupied in view.cells[1:]:
        if occupied:
            continue
        d = _dist(view.x + dx, view.y + dy, tx, ty)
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


def _endow(view):
    """A parent's share of a child's start: enough for the child to outlive its first ticks
    at today's hunger, which the hardship may have raised for everyone alike."""
    return ENDOW + view.hunger - view.metabolism


def _keep(view, planned, fed):
    ticks = LOAD_TICKS if fed else RESERVE_TICKS
    return view.hunger * ticks + (_endow(view) if planned else 0.0)


def _want(view, planned):
    return view.hunger * FED_TICKS + (_endow(view) if planned else 0.0)


def _in_sight(view):
    return max((s for dx, dy, s, occ in view.cells if not occ or (dx, dy) == (0, 0)), default=0.0)


class Decree(Law):
    """The one law, the same for every citizen.

    Keep what you may and put the rest down, in a chunk or onto a cairn. If you are on the
    list of the fed and short, pick up a load from the cairn you stand on, or walk to the
    cairn the plan names. If the plan pairs you with a neighbour, have a child and give it
    your share; if it sends you to meet a partner, walk there. If nothing grows in sight and
    the plan names a field, walk to it. Otherwise gather where sugar is richest. On your last
    day, put everything down.

    pairs: citizen id -> direction of the neighbour it has a child with now.
    meet: citizen id -> (x, y) it walks to: its partner's cell, or its own to wait there.
    fed: the ids allowed to pick up from cairns this tick.
    go: citizen id -> (x, y) of a field it walks to when nothing grows in sight.
    draw: citizen id -> (x, y) of the cairn it walks to when it is short.
    """

    def __init__(self, pairs, meet, fed, go, draw):
        self.pairs = pairs
        self.meet = meet
        self.fed = fed
        self.go = go
        self.draw = draw

    def social(self, view):
        a = Act()
        if view.age >= view.max_age:
            a.drop = view.sugar           # the last day's sugar stays with the nation
            return a
        d = self.pairs.get(view.id)
        planned = d is not None or view.id in self.meet
        fed = view.id in self.fed
        keep = _keep(view, planned, fed)
        left = view.sugar
        if left > keep and (left - keep >= CHUNK or view.pile > 0):
            a.drop = left - keep
            left = keep
        if d is not None:
            a.mate = d
            a.endow = min(_endow(view), left)
            left -= a.endow
        if fed and view.pile > 0:
            want = _want(view, planned and d is None)
            if left < want:
                a.pick = min(view.pile, keep - left)
        return a

    def move(self, view):
        cairn = self.draw.get(view.id)
        if cairn is not None:
            return _toward(view, *cairn)
        target = self.meet.get(view.id)
        if target is not None:
            return _toward(view, *target)
        best = view.best_cell()
        field = self.go.get(view.id)
        if field is not None and _in_sight(view) <= IDLE:
            return _toward(view, *field)
        if best == (0, 0) and len(view.neighbours) >= CROWD and view.id not in self.pairs:
            return _spread(view)
        return best


class Government(Government):
    """Plans one law per tick from the census: the land, the cairns, the fed and the births."""

    def __init__(self):
        self.rich = None         # cells that held sugar at the start (estimated)
        self.last = 0.0          # the stores a tick ago
        self.engaged = {}        # citizen id -> id of the partner it is to have a child with
        self.trend = 0.0         # smoothed change of the stores per tick
        self.rot = 0.0           # the share of stored sugar that rots per tick (measured)
        self.fields = {}         # (x, y) -> sugar last seen there, for cells that grew sugar
        self.dead = set()        # cells that grew sugar once and were seen bare since
        self.go = {}             # citizen id -> field it is walking to
        self.cap = {}            # (x, y) -> the most sugar ever seen there
        self.ledger = {}         # (x, y) -> sugar believed to lie there (the cairns)
        self.quiet = {}          # cairns seen last tick with nobody on them: (x, y) -> sugar
        self.draw = {}           # citizen id -> cairn it is walking to
        self.home = {}           # idle citizen id -> the nearest cairn, to wait near
        self.now = 0

    def _survey(self, reports, piles):
        seen = {}
        for v in reports:
            for dx, dy, s, occ in v.cells:
                c = ((v.x + dx) % SIZE, (v.y + dy) % SIZE)
                seen[c] = seen.get(c, False) or occ
                if s > 0:
                    self.fields[c] = (s, self.now)
                    if s > self.cap.get(c, 0.0):
                        self.cap[c] = s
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
        if self.rich is None:
            seen = {}
            for v in reports:
                for dx, dy, s, _ in v.cells:
                    seen[((v.x + dx) % SIZE, (v.y + dy) % SIZE)] = s
            self.rich = sum(1 for s in seen.values() if s > 0) * SIZE * SIZE / max(1, len(seen))
        self.now = t
        self._survey(reports, census.piles)
        extra = max((v.hunger - v.metabolism for v in reports), default=0)
        stores = sum(self.ledger.values())
        self.trend += (stores - self.last - self.trend) / TREND_TICKS
        self.last = stores

        # The live land: the share of known fields not yet seen dead.
        known = len(self.fields)
        alive_share = 1.0 - len(self.dead) / known if known else 1.0
        live = self.rich * alive_share
        dead_share = 1.0 - alive_share
        end = t / dead_share if dead_share > 0.03 and t > 50 else None

        ranked = sorted(reports, key=lambda v: (v.hunger, v.age, v.id))
        pop = len(reports)
        if self.rot:
            # Stores rot: nothing outlasts the clock, so the nation is sized by the live land.
            listed = ranked[:max(CORE, math.ceil(PER_LIVE_CELL * live))]
            # The ark: what rots anyway each tick may as well feed the young.
            budget = self.rot * stores * ARK_K - sum(v.hunger for v in listed)
            on = {v.id for v in listed}
            for v in sorted(reports, key=lambda v: (v.age > FUTURE_AGE, v.hunger, v.age, v.id)):
                if budget < v.hunger:
                    break
                if v.id not in on:
                    listed.append(v)
                    budget -= v.hunger
            ahead = live if end is None else self.rich * max(0.0, 1.0 - (t + LEAD) / end)
            target = max(CORE, PER_LIVE_CELL * ahead)
        else:
            # The ration list: while the stores shrink, the cheapest and youngest citizens
            # they can feed until the end of time.
            shrinking = self.trend < 0 and t >= 100
            if shrinking:
                budget = stores / max(1, HORIZON - t)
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

        # Births from the list, to replace the dead and grow towards the target.
        wanted = math.ceil(pop / LIFESPAN + (target - pop) / 20)
        if not self.rot:
            wanted = max(MIN_COUPLES, wanted)
        elif sum(1 for v in reports if v.age < YOUNG_AGE) < YOUNG_MIN:
            wanted = max(1, wanted)
        pairs, meet = self._plan(listed, wanted, extra)
        parents = set(pairs) | set(meet)

        # The fed: parents first, then the list in order, while the cairns can pay.
        feed_met = max(FEED_MET, listed[min(len(listed), CORE) - 1].metabolism) if listed else 0
        lean = bool(self.rot) and end is not None and t > end - LEAN_K / self.rot
        core = {v.id for v in ranked[:CORE]}
        fed, asks = [], 0.0
        for v in sorted(listed, key=lambda v: v.id not in parents):
            planned = v.id in parents
            if lean and not planned and v.id not in core and _in_sight(v) <= IDLE \
                    and v.age > FUTURE_AGE:
                continue
            ask = max(0.0, _want(v, planned) - min(v.sugar, _keep(v, planned, True)))
            if not planned and (v.metabolism > feed_met or asks + ask > stores):
                continue
            fed.append(v.id)
            asks += ask
        fed = frozenset(fed)

        draw = self._route(reports, fed, parents)
        go = dict(self._send(reports, parents | set(draw)))
        for i, c in self.home.items():
            if i not in go and i not in parents:
                go[i] = c
        return Decree(pairs, meet, fed, go, draw)

    def _nearest(self, left):
        """For every cell of the land, the nearest cairn and the steps to it (a flood)."""
        near = [None] * (SIZE * SIZE)
        frontier = []
        for c in sorted(left):
            i = c[1] * SIZE + c[0]
            near[i] = (0, c)
            frontier.append(i)
        d = 0
        while frontier:
            d += 1
            nxt = []
            for i in frontier:
                c = near[i][1]
                x, y = i % SIZE, i // SIZE
                for j in (y * SIZE + (x + 1) % SIZE, y * SIZE + (x - 1) % SIZE,
                          ((y + 1) % SIZE) * SIZE + x, ((y - 1) % SIZE) * SIZE + x):
                    if near[j] is None:
                        near[j] = (d, c)
                        nxt.append(j)
            frontier = nxt
        return near

    def _route(self, reports, fed, parents):
        """Each fed citizen who will run short before it could reach a cairn walks to the
        nearest one that can still fill it; it keeps its cairn while the cairn lasts. An idle
        citizen with no field to go to waits near a cairn."""
        left = {c: p for c, p in self.ledger.items() if p >= MIN_CAIRN}
        self.home = {}
        draw = {}
        if not left:
            self.draw = draw
            return draw
        near = self._nearest(left)
        needy = []
        for v in reports:
            d, c = near[v.y * SIZE + v.x]
            if d > HOME and _in_sight(v) <= IDLE:
                self.home[v.id] = c
            if v.id not in fed or v.pile > 0:
                continue
            planned = v.id in parents
            trip = math.ceil(d / v.vision) + 1
            if v.sugar >= _want(v, planned) + v.hunger * trip:
                continue
            load = _keep(v, planned, True) - v.sugar
            c = self.draw.get(v.id)
            if c is not None and left.get(c, 0.0) > 0:
                draw[v.id] = c
                left[c] -= load
            else:
                needy.append((v, load))
        for v, load in needy:
            d, c = near[v.y * SIZE + v.x]
            if left[c] <= 0:
                best, best_d = None, None
                for c2, p in left.items():
                    if p <= 0:
                        continue
                    d2 = _dist(v.x, v.y, c2[0], c2[1])
                    if best_d is None or d2 < best_d or (d2 == best_d and c2 < best):
                        best, best_d = c2, d2
                if best is None:
                    break
                c = best
            draw[v.id] = c
            left[c] -= load
        self.draw = draw
        return draw

    def _send(self, reports, busy):
        """Idle citizens walk to the nearest field the census saw alive, one each."""
        by_id = {v.id: v for v in reports}
        alive = [c for c in self.fields if c not in self.dead]
        taken = set()
        go = {}
        for i, c in list(self.go.items()):
            v = by_id.get(i)
            if v is None or i in busy or c in self.dead or (v.x, v.y) == c:
                continue
            go[i] = c
            taken.add(c)
        if not alive:
            return go
        idle = [v for v in reports
                if v.id not in go and v.id not in busy and _in_sight(v) <= IDLE]
        idle.sort(key=lambda v: v.id)
        t = self.now
        # What each field should hold now: it regrows one a tick up to the most seen there.
        worth = []
        for c in alive:
            if c in taken:
                continue
            s, seen = self.fields[c]
            worth.append((c, min(self.cap[c], s + t - seen)))
        for v in idle[:SEND]:
            best, best_w = None, 0.0
            for c, w in worth:
                if c in taken:
                    continue
                trip = math.ceil(_dist(v.x, v.y, c[0], c[1]) / v.vision) + 1
                w = min(self.cap[c], w + trip) / trip
                if w > best_w or (w == best_w and c < best):
                    best, best_w = c, w
            if best is None:
                break
            go[v.id] = best
            taken.add(best)
        self.go = go
        return go

    def _plan(self, reports, wanted, extra):
        """Engaged couples who stand side by side have their child now; the others walk
        to each other. New couples are matched, nearest first, until the plan is full."""
        able = [v for v in reports if v.fertile and v.age + 3 < v.max_age]
        mets = sorted(v.metabolism for v in able)
        cap = max(BREED_MET, mets[min(len(mets), 2 * MIN_COUPLES) - 1]) if mets else BREED_MET
        ok = {v.id: v for v in able if v.metabolism <= cap}
        self.engaged = {a: b for a, b in self.engaged.items() if a in ok and b in ok}
        free = sorted((v for i, v in ok.items() if i not in self.engaged),
                      key=lambda v: (v.metabolism, -v.vision, v.id))
        couples = len(self.engaged) // 2
        while couples < wanted and len(free) >= 2:
            v = free.pop(0)
            o = min(free, key=lambda o: (_dist(v.x, v.y, o.x, o.y), o.id))
            free.remove(o)
            self.engaged[v.id], self.engaged[o.id] = o.id, v.id
            couples += 1
        pairs, meet = {}, {}
        need = 4 + extra + 1
        for a, b in self.engaged.items():
            va, vb = ok[a], ok[b]
            d = next((d for d, n in va.neighbours.items() if n.id == b), None)
            if d is not None and min(_endow(va), va.sugar) + min(_endow(vb), vb.sugar) >= need:
                pairs[a] = d
            elif d is not None:
                meet[a] = (va.x, va.y)        # side by side: wait for the top-up
            elif a < b:
                meet[a] = (vb.x, vb.y)        # the one walks, the other waits
            else:
                meet[a] = (va.x, va.y)
        return pairs, meet

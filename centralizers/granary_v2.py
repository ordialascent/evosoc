"""The Lean Granary: the Granary that feeds and breeds only its cheapest mouths."""

from __future__ import annotations

import math

from evosoc.api import Act, Government, Law

NAME = "The Lean Granary"
IDEA = ("Feed and breed only the cheapest mouths, so the nation becomes a people that "
        "needs almost nothing and the granary stretches further.")
BATTLE_CRY = "Less hunger per head, more heads at the end. The plan provides."

SIZE = 50
HORIZON = 5000           # the longest a map can last; the granary is budgeted to reach it
# Settings, chosen on training seeds.
RESERVE_TICKS = 4        # a citizen keeps this many ticks of hunger; the rest is taxed
ENDOW = 6.0              # what each parent gives a child
TARGET_PER_CELL = 0.2    # the nation aims at this many citizens per cell that grew sugar
LIFESPAN = 80            # rough lifespan, to plan births
CROWD = 2                # a citizen with this many neighbours and nothing better in sight
                         # steps away, to make room for children
TREND_TICKS = 30         # how slowly the government smooths the treasury's trend
MIN_COUPLES = 2          # always at least this many couples planned, so the nation renews
CORE = 4                 # the granary always feeds at least this many
FEED_MET = 1             # only citizens who burn at most this much are fed
BREED_MET = 1            # only citizens who burn at most this much become parents
FED_TICKS = 2            # a fed citizen is topped up to this many ticks of hunger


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


def _keep(view, planned):
    return view.hunger * RESERVE_TICKS + (ENDOW if planned else 0.0)


def _want(view, planned):
    return view.hunger * FED_TICKS + (ENDOW if planned else 0.0)


class Decree(Law):
    """The one law, the same for every citizen.

    Keep a small reserve and pay the rest in. If you are on the list of the fed and
    short, the granary tops you up. If the plan pairs you with a neighbour, have a
    child and give it your share; if it sends you to meet a partner, walk there.
    Otherwise gather where sugar is richest. On your last day, the nation inherits.

    pairs: citizen id -> direction of the neighbour it has a child with now.
    meet: citizen id -> (x, y) it walks to: its partner's cell, or its own to wait there.
    fed: the ids the granary tops up this tick.
    """

    def __init__(self, pairs, meet, fed):
        self.pairs = pairs
        self.meet = meet
        self.fed = fed

    def social(self, view):
        a = Act()
        if view.age >= view.max_age:
            a.tax = view.sugar            # death duty: the last day's sugar goes to the nation
            return a
        d = self.pairs.get(view.id)
        planned = d is not None or view.id in self.meet
        keep = _keep(view, planned)
        left = view.sugar
        if left > keep:
            a.tax = left - keep
            left = keep
        if d is not None:
            a.mate = d
            a.endow = min(ENDOW, left)
            left -= a.endow
        if view.id in self.fed:
            want = _want(view, planned and d is None)
            if left < want:
                a.grant = want - left
        return a

    def move(self, view):
        target = self.meet.get(view.id)
        if target is not None:
            return _toward(view, *target)
        best = view.best_cell()
        if best == (0, 0) and len(view.neighbours) >= CROWD and view.id not in self.pairs:
            return _spread(view)
        return best


class Government(Government):
    """Plans one law per tick from the census: the budget, the fed and the births."""

    def __init__(self):
        self.rich = None         # cells that held sugar at the start (estimated)
        self.last = 0.0          # the treasury a tick ago
        self.engaged = {}        # citizen id -> id of the partner it is to have a child with
        self.trend = 0.0         # smoothed change of the treasury per tick

    def legislate(self, census):
        reports = census.reports
        t = census.tick
        if self.rich is None:
            seen = {}
            for v in reports:
                for dx, dy, s, _ in v.cells:
                    seen[((v.x + dx) % SIZE, (v.y + dy) % SIZE)] = s
            self.rich = sum(1 for s in seen.values() if s > 0) * SIZE * SIZE / max(1, len(seen))
        extra = max((v.hunger - v.metabolism for v in reports), default=0)

        self.trend += (census.treasury - self.last - self.trend) / TREND_TICKS
        self.last = census.treasury

        # The ration list: while the granary shrinks, the cheapest and youngest citizens
        # it can feed until the end of time.
        shrinking = self.trend < 0 and t >= 100
        ranked = sorted(reports, key=lambda v: (v.hunger, v.age, v.id))
        if shrinking:
            budget = census.treasury / max(1, HORIZON - t)
            listed, spent = [], 0.0
            for v in ranked:
                spent += v.hunger
                if spent > budget and len(listed) >= CORE:
                    break
                listed.append(v)
        else:
            listed = ranked

        # Births from the list, to replace the dead and grow towards the target.
        pop = len(reports)
        target = TARGET_PER_CELL * self.rich
        if len(listed) < pop:
            target = min(target, len(listed))
        wanted = max(MIN_COUPLES, math.ceil(pop / LIFESPAN + (target - pop) / 20))
        pairs, meet = self._plan(listed, wanted, extra)
        parents = set(pairs) | set(meet)

        # The fed: parents first, then the list in order, while the granary can pay.
        # Only the cheapest are fed, but never fewer than the core.
        feed_met = max(FEED_MET, listed[min(len(listed), CORE) - 1].metabolism) if listed else 0
        fed, asks = [], 0.0
        for v in sorted(listed, key=lambda v: v.id not in parents):
            planned = v.id in parents
            ask = max(0.0, _want(v, planned) - min(v.sugar, _keep(v, planned)))
            if not planned and (v.metabolism > feed_met or asks + ask > census.treasury):
                continue
            fed.append(v.id)
            asks += ask
        return Decree(pairs, meet, frozenset(fed))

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
            if d is not None and min(ENDOW, va.sugar) + min(ENDOW, vb.sugar) >= need:
                pairs[a] = d
            elif d is not None:
                meet[a] = (va.x, va.y)        # side by side: wait for the top-up
            elif a < b:
                meet[a] = (vb.x, vb.y)        # the one walks, the other waits
            else:
                meet[a] = (va.x, va.y)
        return pairs, meet

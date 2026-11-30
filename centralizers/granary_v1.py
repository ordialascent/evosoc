"""The Granary: the nation pools its harvest in good years and lives on it in bad ones."""

from __future__ import annotations

import math

from evosoc.api import Act, Government, Law

NAME = "The Granary"
IDEA = ("Tax every surplus into one national granary, plan every child, and ration the "
        "granary so that it lasts until the end of time.")
BATTLE_CRY = "One harvest, one granary, one nation. Nobody starves while there is grain."

SIZE = 50
HORIZON = 5000           # the longest a map can last; the granary is budgeted to reach it
# Settings, chosen on training seeds.
RESERVE_TICKS = 4        # a citizen keeps this many ticks of hunger; the rest is taxed
ENDOW = 6.0              # what each parent gives a child
TARGET_PER_CELL = 0.2    # the nation aims at this many citizens per cell that grew sugar
LIFESPAN = 80            # rough lifespan, to plan births
TREND_TICKS = 30         # how slowly the government smooths the treasury's trend
MIN_COUPLES = 2          # always at least this many couples planned, so the nation renews
CORE = 8                 # the granary always feeds at least this many of the cheapest
BACK = {"N": "S", "S": "N", "E": "W", "W": "E"}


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


class Decree(Law):
    """The one law, the same for every citizen.

    Keep a small reserve and pay the rest in. If you are on the ration list and short,
    the granary tops you up. If the plan pairs you with a neighbour, have a child;
    if it sends you to meet a partner, walk there. Otherwise gather where sugar is richest.

    pairs: citizen id -> direction of the neighbour it has a child with now.
    meet: citizen id -> (x, y) it walks to: its partner's cell, or its own to wait there.
    ration: (hunger, age): citizens who burn less, or as much but are no older, are on the
        ration list. Cheap mouths first, then the young.
    """

    def __init__(self, pairs, meet, ration):
        self.pairs = pairs
        self.meet = meet
        self.ration = ration

    def social(self, view):
        a = Act()
        need = view.hunger
        if view.age >= view.max_age:
            a.tax = view.sugar            # death duty: the last day's sugar goes to the nation
            return a
        d = self.pairs.get(view.id)
        if d is not None:
            a.mate = d
            a.endow = ENDOW
        planned = d is not None or view.id in self.meet
        keep = need * RESERVE_TICKS + (ENDOW if planned else 0.0)
        if view.sugar > keep:
            a.tax = view.sugar - keep
        elif (need, view.age) <= self.ration:
            # top up to two days of food, and a child's share for planned parents
            want = need * 2 + (ENDOW if planned else 0.0)
            if view.sugar < want:
                a.grant = want - view.sugar
        return a

    def move(self, view):
        target = self.meet.get(view.id)
        if target is not None:
            return _toward(view, *target)
        return view.best_cell()


class Government(Government):
    """Plans one law per tick from the census: the budget, the ration list and the births."""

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

        self.trend += (census.treasury - self.last - self.trend) / TREND_TICKS
        self.last = census.treasury
        # The ration list: while the granary shrinks, the cheapest citizens it can feed
        # until the end of time.
        left = max(1, HORIZON - t)
        budget = census.treasury / left
        ranked = sorted((v.hunger, v.age) for v in reports)
        ration, spent = (0, 0), 0.0
        for i, (h, age) in enumerate(ranked):
            spent += h
            if spent > budget and i >= CORE:
                break
            ration = (h, age)
        if spent <= budget or self.trend >= 0 or t < 100:
            ration = (10 ** 9, 10 ** 9)   # everyone is fed while the granary allows it
        fed = sum(1 for r in ranked if r <= ration)

        # Births: replace the dead and grow towards the target, from those on the list.
        pop = len(reports)
        target = TARGET_PER_CELL * self.rich
        if ration[0] < 10 ** 9:
            target = min(target, fed)
        wanted = max(MIN_COUPLES, math.ceil(pop / LIFESPAN + (target - pop) / 20))
        pairs, meet = self._plan(reports, ration, wanted)
        return Decree(pairs, meet, ration)

    def _plan(self, reports, ration, wanted):
        """Engaged couples who stand side by side have their child now; the others walk
        to each other. New couples are matched, nearest first, until the plan is full."""
        ok = {v.id: v for v in reports
              if v.fertile and (v.hunger, v.age) <= ration and v.age + 3 < v.max_age}
        # keep the engagements whose partners are both still able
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
        for a, b in self.engaged.items():
            va, vb = ok[a], ok[b]
            d = next((d for d, n in va.neighbours.items() if n.id == b), None)
            if d is not None and va.sugar >= ENDOW + va.hunger and vb.sugar >= ENDOW + vb.hunger:
                pairs[a] = d
            elif a < b:
                meet[a] = (vb.x, vb.y)        # the one walks, the other waits
            else:
                meet[a] = (va.x, va.y)
        return pairs, meet

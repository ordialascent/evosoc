"""The Moving Larder: under a moving blight, the nation's stores ride in its pockets.

The Last Hearth lost the locusts by a few ticks a map, and a replay without the bites
showed why: the stores it held when the sky went black were a few thousand sugar where
they could have been a hundred thousand. Before the swarms came it put its surplus down in
hundreds of small piles all over the land, and nobody stays where nothing grows: the
swarms ate the unwatched piles, a few percent a tick, for a thousand ticks.

The Moving Larder keeps the Last Hearth's law, and once it has seen stripped fields grow
again (a blight that moves on, not land that is lost), it passes the law of the larder:
nothing is put down any more, every pile a citizen stands on is picked up, the old hand
their spare to the youngest beside them before they die, and the ration class feeds its
poorest neighbours from its own pockets. Whoever carries more than its keep and stands
near a stripped field walks away from it before anything else. Pockets go where sugar
grows, and sugar grows where the swarms are not. Under the black sky, the last days.

Two citizens in the same situation, on the same cell, are always told the same thing.
"""

from __future__ import annotations

import math

from evosoc.api import Act, Government, Law

NAME = "The Moving Larder"
IDEA = ("The Last Hearth's law, but once a moving blight is seen the stores ride in the "
        "citizens' pockets, away from the swarms: nothing is put down, every pile is picked "
        "up, and the old hand their spare to the young before they die.")
BATTLE_CRY = "A pile cannot run. A pocket can."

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
BLACK_SEEN = 100         # the black sky is called on at least this many known fields in sight
BLACK_SHARE = 0.98       # ...when at least this share of them is bare
BLACK_TICKS = 3          # ...this many ticks in a row
KEEPERS = 4              # under the black sky, this many bodies keep the nation's sugar
LAST_LOAD = 4            # a keeper carries this many ticks of hunger before mating
YOUTH = 50               # the nation lives on while two members are at most this old
                         # (under the black sky, children while the stores would outlast that)
LAST_ENDOW = 0.25        # under the black sky, a parent gives a child this share of its pocket
NURSE_LEAD = 15          # ...and only once the second-youngest keeper is this close to it
LAST_BITE = 0.04         # under the black sky, the share of the stores lost per tick (if unmeasured)
DROP_R = 5               # under the black sky, the others hand over this close to the hearth
GATHER_R = 10            # keepers gather piles this close to the hearth
REVIVED = 20             # this many written-off fields seen growing again: the blight moves on
SAFE = 3                 # stores are put down only this many steps from a stripped field
CARRY = 2.0              # a citizen carrying this much above its keep flees the swarm
RESCUE_MIN = 5.0         # an empty-handed citizen under a swarm fetches piles this big
LARDER_REVIVED = 10      # the larder opens once this many stripped fields grew again
POCKET = True            # once swarms are seen, the nation's stores ride in its pockets
POCKET_STORES = False    # ...and the government counts them as stores
ELDER = 3                # this close to the end of life, a citizen hands its spare to the youngest beside it
DEPOT_MIN = 20.0         # once swarms are seen, surplus is put down only on piles this big
NEW_DEPOT = 60.0         # ...or as a new depot, by one carrying this much above its keep
GUARD_MIN = 20.0         # one of the ration class stands guard on a pile this big
DODGE_COVER = 0.7        # the stores dodge the swarms while less than this share of the land is stripped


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
                 field_steps, hearth, swarm=None, locust=False):
        self.size = size
        self.locust = locust             # swarms have been seen: stores go to the depots only
        self.swarm = swarm               # cell index -> steps to the nearest field seen stripped
                                         # (None: no swarm in sight, or no land left to run to)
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

    def danger(self, view):
        """Steps from this cell to the nearest stripped field in sight (big if none)."""
        if self.swarm is None:
            return 10 ** 6
        return self.swarm[view.y * self.size + view.x]

    def _youngest(self, view):
        best = None
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is not None and (best is None or n.age < best[0]):
                best = (n.age, d)
        return None if best is None else best[1]

    def social(self, view):
        a = Act()
        pocket = self.locust and POCKET
        if view.age >= view.max_age:
            heir = self._youngest(view) if pocket else None
            if heir is not None:
                a.give, a.amount = heir, view.sugar   # the last day's sugar to the young
            else:
                a.drop = view.sugar           # the last day's sugar stays with the nation
            return a
        danger = self.danger(view)
        if pocket:
            if view.pile > 0:
                a.pick = view.pile            # nothing is left lying under the sky
            if view.age + ELDER >= view.max_age:
                heir = self._youngest(view)
                spare = view.sugar - view.hunger * (view.max_age - view.age + 1)
                if heir is not None and spare > 0:
                    a.give, a.amount = heir, spare
                    return a
        if danger == 0 and view.pile > 0:
            # A store under the swarm: whoever stands on it carries it all out.
            a.pick = view.pile
            a.signal = 0.0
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
        if pocket:
            put = False
        elif self.locust:
            put = danger >= SAFE and (view.pile >= DEPOT_MIN or left - keep >= NEW_DEPOT)
        else:
            put = left - keep >= CHUNK or view.pile > 0
        if left > keep and put:
            a.drop = left - keep
            left = keep
        if mate is not None:
            a.mate = mate
            a.endow = min(_endow(view), left)
            left -= a.endow
        if pocket and fed and RELAY and a.give is None:
            extra = view.hunger - view.metabolism
            low = None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None or not self.in_class(n.metabolism, n.metabolism + extra, n.age):
                    continue
                if low is None or n.sugar < low[0]:
                    low = (n.sugar, d)
            if low is not None:
                gift = min(RELAY * view.hunger - low[0], left - keep)
                if gift > 0:
                    a.give, a.amount = low[1], gift
        elif fed and view.pile > 0:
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

    def _flee(self, view):
        """The visible free cell farthest from the swarm (up to SAFE), nearest first."""
        n = self.size
        best, key = (0, 0), (min(SAFE, self.danger(view)), 0)
        for dx, dy, s, occ in view.cells[1:]:
            if occ:
                continue
            j = ((view.y + dy) % n) * n + (view.x + dx) % n
            k = (min(SAFE, self.swarm[j]), -(abs(dx) + abs(dy)))
            if k > key:
                best, key = (dx, dy), k
        return best

    def move(self, view):
        i = view.y * self.size + view.x
        licensed = self.licensed(view)
        danger = self.danger(view)
        fed = self.rationed(view, licensed)
        if (self.locust and not POCKET and fed and not licensed and danger >= SAFE and view.pile >= GUARD_MIN):
            return (0, 0)                 # one of the class stands guard on a depot
        if danger < SAFE:
            if view.sugar > _keep(view, licensed, fed) + CARRY:
                # Carrying the nation's stores: out from under the swarm before putting down.
                return self._flee(view)
            if danger == 0 and view.sugar <= view.hunger * RESERVE_TICKS:
                # Empty-handed under the swarm: to the biggest store in sight under it.
                n = self.size
                best, key = None, None
                for (dx, dy, s, occ), p in zip(view.cells[1:], view.piles[1:]):
                    if occ or p < RESCUE_MIN:
                        continue
                    if self.swarm[((view.y + dy) % n) * n + (view.x + dx) % n] != 0:
                        continue
                    k = (p, -(abs(dx) + abs(dy)))
                    if key is None or k > key:
                        best, key = (dx, dy), k
                if best is not None:
                    return best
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


class LastDays(Law):
    """The law under the black sky, the same for every citizen.

    Keepers: bodies at or below the line `line` (less hunger first, then youth). A keeper
    picks up the pile it stands on and gathers the piles in sight near the hearth; once
    the nursery is open and it carries a child's share and a load, it has a child with a
    keeper beside it. Everyone else walks to the hearth and there hands all it carries to
    the poorest keeper beside it, or puts it down: the last sugar feeds the fewest mouths.
    """

    def __init__(self, size, line, hearth, nursery):
        self.size = size
        self.line = line
        self.hearth = hearth
        self.nursery = nursery

    def keeper(self, hunger, age):
        return age <= YOUTH and (hunger, age) <= self.line

    def near(self, view, r):
        h = self.hearth
        return h is None or _dist(view.x, view.y, h[0], h[1], self.size) <= r

    def licensed(self, v):
        return (self.nursery and v.fertile and v.age + 3 < v.max_age
                and self.keeper(v.hunger, v.age) and v.sugar >= _endow(v) + LAST_LOAD * v.hunger)

    def social(self, view):
        a = Act()
        extra = view.hunger - view.metabolism
        if not self.keeper(view.hunger, view.age):
            low = None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is not None and self.keeper(n.metabolism + extra, n.age):
                    if low is None or n.sugar < low[0]:
                        low = (n.sugar, d)
            if low is not None:
                a.give, a.amount = low[1], view.sugar
            elif self.near(view, DROP_R) or view.age >= view.max_age:
                a.drop = view.sugar
            return a
        if view.pile > 0:
            a.pick = view.pile
        licensed = self.licensed(view)
        a.signal = 1.0 if licensed else 0.0
        left = view.sugar
        if licensed:
            for d in ORDER:
                n = view.neighbours.get(d)
                if (n is not None and n.signal >= 0.5 and n.fertile
                        and self.keeper(n.metabolism + extra, n.age)):
                    a.mate = d
                    a.endow = max(_endow(view), LAST_ENDOW * left)
                    left -= a.endow
                    break
        # Keepers share: the poorest keeper beside it gets half the difference.
        low = None
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is not None and self.keeper(n.metabolism + extra, n.age):
                if low is None or n.sugar < low[0]:
                    low = (n.sugar, d)
        if low is not None and left - low[0] > 2 * view.hunger:
            a.give, a.amount = low[1], (left - low[0]) / 2
        return a

    def move(self, view):
        h = self.hearth
        if not self.keeper(view.hunger, view.age):
            if self.near(view, DROP_R):
                return (0, 0)
            return _toward(view, *h)
        best, key = None, None
        for (dx, dy, s, occ), p in zip(view.cells[1:], view.piles[1:]):
            if occ or p <= 0:
                continue
            if h is not None and _dist(view.x + dx, view.y + dy, h[0], h[1], self.size) > GATHER_R:
                continue
            k = (p, -(abs(dx) + abs(dy)))
            if key is None or k > key:
                best, key = (dx, dy), k
        if best is not None:
            return best
        if not self.near(view, DROP_R):
            return _toward(view, *h)
        if self.licensed(view) and not any(n.signal >= 0.5 for n in view.neighbours.values()):
            to = _company(view)
            if to is not None:
                return to
            if h is not None:
                return _toward(view, *h)      # the licensed meet at the hearth itself
        return (0, 0)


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
        self.black_ticks = 0     # ticks in a row with every known field in sight bare
        self.black = False       # the sky has gone black: nothing will ever grow again
        self.keep_line = None    # ((hunger, age), tick): the keepers' line on that day
        self.last_hearth = None  # the hearth under the black sky
        self.locust = False      # a moving blight has been seen

    def _survey(self, reports, piles):
        seen = {}
        fields_seen = bare_seen = 0
        stripped = self.stripped = set()
        for v in reports:
            for dx, dy, s, occ in v.cells:
                c = ((v.x + dx) % self.n, (v.y + dy) % self.n)
                if c not in seen and c in self.cap:
                    fields_seen += 1
                    bare_seen += s <= 0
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
                if s <= 0 and c in self.cap:
                    stripped.add(c)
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
        # The black sky: every known field in sight is bare, tick after tick.
        if fields_seen >= BLACK_SEEN and bare_seen >= BLACK_SHARE * fields_seen:
            self.black_ticks += 1
        else:
            self.black_ticks = 0
        if self.black_ticks >= BLACK_TICKS and (self.rot > 0 or self.revived >= REVIVED):
            # (Only stores that something eats call for the last days: frozen or shrunken
            # land with sound stores is better rationed for as long as they last.)
            self.black = True
        elif self.black and bare_seen < fields_seen:
            # A field in sight grows: the sky was only dark here, not black everywhere.
            self.black, self.keep_line = False, None
        self.cover = bare_seen / fields_seen if fields_seen else 0.0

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
        if self.locust and POCKET and POCKET_STORES:
            # The stores ride in the pockets: count what the nation carries above its keep.
            stores += sum(max(0.0, v.sugar - v.hunger * RESERVE_TICKS) for v in reports)
        if self.black:
            return self._last_days(reports)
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
        swarm = None
        if self.revived >= LARDER_REVIVED:
            self.locust = True       # stripped fields grow again: a blight that moves
        if self.locust and self.stripped and self.cover < DODGE_COVER:
            swarm = _flood(self.n, self.stripped)[1]
        return Decree(self.n, breed_met, licence, ration, cairn, cairn_steps, field,
                      field_steps, hearth, swarm, self.locust)

    def _last_days(self, reports):
        """The black sky: the keepers' line is drawn once, under the KEEPERS cheapest and
        youngest bodies, and grows older with them, so a keeper stays a keeper and its
        children (if cheap) are born keepers. The hearth is the biggest cairn on that day."""
        t = self.now
        if self.keep_line is None:
            ranked = sorted((v.hunger, v.age) for v in reports)
            self.keep_line = (ranked[min(len(ranked), KEEPERS) - 1] if ranked else (0, -1), t)
            cairns = [c for c, p in self.ledger.items() if p >= MIN_CAIRN]
            if cairns:
                self.last_hearth = max(cairns, key=lambda c: (self.ledger[c], c))
        (h, a), t0 = self.keep_line
        line = (h, a + t - t0)
        keepers = [v for v in reports if v.age <= YOUTH and (v.hunger, v.age) <= line]
        ages = sorted(v.age for v in keepers)
        # Children, once the stores would outlast the keepers' youth: the stores shrink by
        # the bite and by the keepers' hunger, and run dry after `lasts` ticks.
        stores = sum(self.ledger.values()) + sum(v.sugar for v in keepers)
        mouths = max(1, sum(v.hunger for v in keepers))
        bite = self.rot if self.rot > 0 else LAST_BITE
        lasts = math.log(1.0 + bite * stores / mouths) / bite
        nursery = len(ages) < 2 or lasts > YOUTH - ages[1] <= NURSE_LEAD
        return LastDays(self.n, line, self.last_hearth, nursery)

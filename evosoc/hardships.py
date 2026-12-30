"""How the world ends. The House's library of hardships.

Every match has one hardship. The House picks it on match day, or invents a
new one and adds it here in the match PR, after both contestants are final,
so no team can know it in advance. Once played, it is public and teams can
train on it. The map's hardship seed only fills in the details (when, where,
how fast).

A hardship must end every world: before the shortest clock a world can have
(world.MIN_TICKS, 3,000 ticks since rules 4.0; 5,000 before) no nation can
survive it, not even on stored sugar (a hardship that stops new sugar must also
wear the stores down). It must do so on every map the world sheet can draw,
from 50 x 50 to 100 x 100 and with any regrowth: in practice, by tick 2,000 the
land feeds nobody, and the stores have the remaining 1,000 ticks to run out.
To add one, subclass Hardship, set `name` and `story`, draw its details in
setup(), override what it changes, and decorate it with @register.
"""

from __future__ import annotations

import math
import random

LIBRARY: dict[str, type["Hardship"]] = {}


def register(cls):
    if cls.name in LIBRARY:
        raise ValueError(f"hardship {cls.name} exists already")
    LIBRARY[cls.name] = cls
    return cls


class Hardship:
    name = ""
    story = ""   # what viewers are told afterwards ("the fields dried up one by one")

    def __init__(self, rng: random.Random, cells: int):
        self.cells = cells
        self.params: dict = {}
        self.setup(rng)

    def setup(self, rng: random.Random) -> None:
        """Draw the details from the map's hardship seed into self.params."""

    def growth(self, t: int) -> float:
        """Sugar each cell regrows after tick t."""
        return 1.0

    def extra_hunger(self, t: int) -> int:
        """Sugar every creature burns in tick t on top of its metabolism."""
        return 0

    def capacity(self, t: int, base: list[float]) -> list[float] | None:
        """Each cell's capacity after tick t, or None for the map's own."""
        return None

    def spoilage(self, t: int) -> float:
        """Share of all stored sugar that rots after tick t: every creature's pocket and
        every pile on the land (rules 3.0), or the treasury (rules 2.x)."""
        return 0.0

    def eaten(self, t: int) -> tuple[set[int], float] | None:
        """Stored sugar lost after tick t on some cells only: (cells, share). The pile on
        each of those cells and the pocket of whoever stands there lose that share."""
        return None

    def public(self) -> dict:
        return {"name": self.name, "story": self.story, **self.params}


@register
class FadingGrowth(Hardship):
    name = "fading_growth"
    story = "the sugar stopped growing back"

    def setup(self, rng):
        self.params["end"] = rng.randint(500, 2000)

    def growth(self, t):
        return max(0.0, 1.0 - t / self.params["end"])


@register
class ShrinkingLand(Hardship):
    name = "shrinking_land"
    story = "the land shrank"

    def setup(self, rng):
        self.params["end"] = rng.randint(500, 2000)

    def capacity(self, t, base):
        share = max(0.0, 1.0 - t / self.params["end"])
        return [c * share for c in base]


@register
class RisingHunger(Hardship):
    name = "rising_hunger"
    story = "everybody got hungrier"

    def setup(self, rng):
        self.params["every"] = rng.randint(100, 400)

    def extra_hunger(self, t):
        return t // self.params["every"]


@register
class Drought(Hardship):
    name = "drought"
    story = "the fields dried up one by one"

    def setup(self, rng):
        self.params["end"] = rng.randint(500, 2000)
        self.order = rng.sample(range(self.cells), self.cells)

    def capacity(self, t, base):
        dry = min(self.cells, (self.cells * t) // self.params["end"])
        if not dry:
            return None
        caps = list(base)
        for i in self.order[:dry]:
            caps[i] = 0.0
        return caps


@register
class Rot(Drought):
    name = "rot"
    story = "the fields dried up one by one, and stored sugar rotted"

    def setup(self, rng):
        super().setup(rng)
        self.params["rot"] = round(rng.uniform(0.005, 0.02), 4)

    def spoilage(self, t):
        return self.params["rot"]


@register
class Freeze(Hardship):
    """The ice comes from two sides at once and meets on one row. A row freezes when it
    lies further from that last warm row than the warm band still reaches; frozen land
    grows nothing. Keeping warm costs sugar: everyone burns one more per tick every
    `every` ticks, and once the last row has frozen, one more every `bite` ticks on top,
    so no store lasts for ever."""
    name = "freeze"
    story = "the ice crept in from the north and the south, and the cold made everyone hungrier"

    def setup(self, rng):
        self.side = int(round(self.cells ** 0.5))
        self.params["warm_row"] = rng.randrange(self.side)
        self.params["end"] = rng.randint(600, 2000)
        self.params["every"] = rng.randint(150, 400)
        self.params["bite"] = rng.randint(20, 40)

    def _reach(self, t):
        """Rows closer than this to the warm row are still thawed."""
        return (self.side // 2 + 1) * (1.0 - t / self.params["end"])

    def capacity(self, t, base):
        reach = self._reach(t)
        if reach >= self.side // 2 + 1:
            return None
        caps = list(base)
        warm = self.params["warm_row"]
        for y in range(self.side):
            d = abs(y - warm)
            d = min(d, self.side - d)
            if d >= reach:
                row = y * self.side
                for i in range(row, row + self.side):
                    caps[i] = 0.0
        return caps

    def extra_hunger(self, t):
        extra = t // self.params["every"]
        if t > self.params["end"]:
            extra += (t - self.params["end"]) // self.params["bite"]
        return extra


@register
class Locusts(Hardship):
    """Swarms of locusts drift across the land in straight lines, each a disc `radius` cells
    wide, wrapping around the world. Under a swarm nothing grows, and every tick the swarm
    eats `bite` of the sugar stored there: the pile on the cell and the pocket of whoever
    stands in it. The first swarm lands at `arrive`; more keep landing, one after another,
    until at `end` the sky goes black and the whole land is under locusts, so no store
    lasts for ever. Piles cannot run; creatures can."""
    name = "locusts"
    story = ("swarms of locusts drifted across the land, stripping every field and eating the "
             "stores of everyone they passed over, until the sky went black")

    def setup(self, rng):
        side = self.side = int(round(self.cells ** 0.5))
        self.params["arrive"] = rng.randint(100, 400)
        self.params["end"] = rng.randint(800, 2000)
        self.params["radius"] = rng.randint(max(4, side // 12), max(6, side // 7))
        self.params["bite"] = round(rng.uniform(0.02, 0.06), 3)
        r = self.params["radius"]
        count = max(2, round(self.cells / (3.14159 * r * r)))
        self.params["swarms"] = count
        span = self.params["end"] - self.params["arrive"]
        self.swarms = []   # (lands, x, y, dx, dy): a swarm's centre at tick t >= lands
        for i in range(count):
            lands = self.params["arrive"] + (span * i) // count
            speed = rng.uniform(0.25, 1.0)
            heading = rng.uniform(0.0, 6.283185307179586)
            self.swarms.append((lands, rng.uniform(0, side), rng.uniform(0, side),
                                speed * math.cos(heading), speed * math.sin(heading)))
        self.disc = [(dx, dy) for dy in range(-r, r + 1) for dx in range(-r, r + 1)
                     if dx * dx + dy * dy <= r * r]
        self._t, self._under = None, set()
        self._all = None

    def under(self, t: int) -> set[int]:
        """The cells under a swarm after tick t."""
        if t == self._t:
            return self._under
        side = self.side
        if t >= self.params["end"]:
            if self._all is None:
                self._all = set(range(self.cells))
            cells = self._all
        else:
            cells = set()
            for lands, x, y, dx, dy in self.swarms:
                if t < lands:
                    break
                cx = int(x + dx * (t - lands)) % side
                cy = int(y + dy * (t - lands)) % side
                for ox, oy in self.disc:
                    cells.add(((cy + oy) % side) * side + (cx + ox) % side)
        self._t, self._under = t, cells
        return cells

    def capacity(self, t, base):
        cells = self.under(t)
        if not cells:
            return None
        caps = list(base)
        for i in cells:
            caps[i] = 0.0
        return caps

    def eaten(self, t):
        cells = self.under(t)
        return (cells, self.params["bite"]) if cells else None


@register
class Flood(Hardship):
    """The waters rise from the lowlands. Every cell has a height: its capacity, smoothed
    over the cells around it (radius 2), so the land slopes from bare plains up to the
    sugar peaks. From `arrive` the water level climbs in a straight line from the plains
    to just above the highest peak, which it passes at `end`. A cell below the water grows
    nothing, and every tick the water washes away `wash` of the sugar stored there: the
    pile on the cell and the pocket of whoever stands in it. Creatures can wade; piles
    cannot. As the water rises, each sugar mountain becomes an island, and the islands
    shrink until the last peak goes under, so no store lasts."""
    name = "flood"
    story = ("the waters rose from the lowlands, drowning the fields and washing away every "
             "store below the waterline, until even the highest peak went under")

    def setup(self, rng):
        self.side = int(round(self.cells ** 0.5))
        self.params["arrive"] = rng.randint(100, 400)
        self.params["end"] = rng.randint(900, 2000)
        self.params["wash"] = round(rng.uniform(0.02, 0.06), 3)
        self.jitter = [rng.random() * 1e-3 for _ in range(self.cells)]
        self._order = None      # cells, lowest first, and their heights
        self._base = None       # the map's own capacities, once seen
        self._n, self._caps, self._under = -1, None, set()

    def _heights(self, base):
        side, r = self.side, 2
        order = []
        for y in range(side):
            for x in range(side):
                total = 0.0
                for oy in range(-r, r + 1):
                    row = ((y + oy) % side) * side
                    for ox in range(-r, r + 1):
                        total += base[row + (x + ox) % side]
                i = y * side + x
                order.append((total / (2 * r + 1) ** 2 + self.jitter[i], i))
        order.sort()
        self._order = order
        self._top = order[-1][0]

    def level(self, t: int) -> float:
        """The water's height after tick t (below 0: still dry)."""
        a, e = self.params["arrive"], self.params["end"]
        if t < a:
            return -1.0
        return (self._top + 1e-3) * min(1.0, (t - a) / (e - a))

    def _flooded(self, t, base):
        if self._order is None:
            self._heights(base)
        lvl = self.level(t)
        n = 0
        if lvl >= 0:
            lo, hi = 0, len(self._order)
            while lo < hi:
                mid = (lo + hi) // 2
                if self._order[mid][0] < lvl:
                    lo = mid + 1
                else:
                    hi = mid
            n = lo
        if n != self._n:
            self._n = n
            self._under = {i for _, i in self._order[:n]}
            caps = list(base)
            for i in self._under:
                caps[i] = 0.0
            self._caps = caps
        return self._under

    def capacity(self, t, base):
        self._base = base
        if not self._flooded(t, base):
            return None
        return self._caps

    def eaten(self, t):
        if self._base is None:
            return None
        under = self._flooded(t, self._base)
        return (under, self.params["wash"]) if under else None

def make(name: str, seed, cells: int) -> Hardship:
    if name not in LIBRARY:
        raise SystemExit(f"unknown hardship {name!r}; the library has {sorted(LIBRARY)}")
    return LIBRARY[name](random.Random(f"evosoc-hardship-{name}-{seed}"), cells)


def for_training(seed: int, cells: int) -> Hardship:
    """Training maps draw any hardship from the public library."""
    name = random.Random(f"evosoc-hardship-pick-{seed}").choice(sorted(LIBRARY))
    return make(name, seed, cells)

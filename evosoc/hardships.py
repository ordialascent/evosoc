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


def make(name: str, seed, cells: int) -> Hardship:
    if name not in LIBRARY:
        raise SystemExit(f"unknown hardship {name!r}; the library has {sorted(LIBRARY)}")
    return LIBRARY[name](random.Random(f"evosoc-hardship-{name}-{seed}"), cells)


def for_training(seed: int, cells: int) -> Hardship:
    """Training maps draw any hardship from the public library."""
    name = random.Random(f"evosoc-hardship-pick-{seed}").choice(sorted(LIBRARY))
    return make(name, seed, cells)

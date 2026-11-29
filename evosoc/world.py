"""The world: the sugar landscape, the first creatures and the hardship.

Everything here is drawn from the map seed alone, so both nations get the
same map, the same first creatures and the same hardship.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

SIZE = 50              # the grid is SIZE x SIZE and wraps around (a torus)
MAX_LEVEL = 4          # richest cell capacity
FIRST_CREATURES = 250
VISION = (1, 6)
METABOLISM = (1, 4)
MAX_AGE = (60, 100)
FIRST_SUGAR = (5.0, 25.0)
FERTILE = (12, 50)     # ages at which a creature can have children
MAX_TICKS = 5000       # practical: a map stops here; nations still alive tie


def torus_dist(ax, ay, bx, by):
    dx = abs(ax - bx)
    dy = abs(ay - by)
    return math.hypot(min(dx, SIZE - dx), min(dy, SIZE - dy))


def landscape(rng: random.Random) -> list[float]:
    """Capacity per cell (row-major): 2 to 4 sugar mountains of random size."""
    peaks = [(rng.randrange(SIZE), rng.randrange(SIZE), rng.uniform(8.0, 16.0))
             for _ in range(rng.randint(2, 4))]
    cap = []
    for y in range(SIZE):
        for x in range(SIZE):
            level = 0
            for px, py, r in peaks:
                level = max(level, math.ceil(MAX_LEVEL * (1.0 - torus_dist(x, y, px, py) / r)))
            cap.append(float(min(MAX_LEVEL, max(0, level))))
    return cap


@dataclass
class Body:
    x: int
    y: int
    sugar: float
    vision: int
    metabolism: int
    max_age: int


def first_creatures(rng: random.Random) -> list[Body]:
    cells = rng.sample(range(SIZE * SIZE), FIRST_CREATURES)
    return [Body(c % SIZE, c // SIZE, rng.uniform(*FIRST_SUGAR), rng.randint(*VISION),
                 rng.randint(*METABOLISM), rng.randint(*MAX_AGE)) for c in cells]


@dataclass
class Hardship:
    """How the world gets harsher over time. One family per match, drawn by the
    House from the match seed and revealed only in the match record.

    growth(t): sugar each cell regrows per tick.
    capacity(t): share of its capacity a cell can hold.
    extra_hunger(t): sugar every creature burns per tick on top of its metabolism.
    barren(t): number of cells (in a fixed random order) that have dried up for good.
    """

    family: str
    params: dict
    order: list[int] = field(default_factory=list, repr=False)

    def growth(self, t: int) -> float:
        if self.family == "fading_growth":
            return max(0.0, 1.0 - t / self.params["end"])
        return 1.0

    def capacity(self, t: int) -> float:
        if self.family == "shrinking_land":
            return max(0.0, 1.0 - t / self.params["end"])
        return 1.0

    def extra_hunger(self, t: int) -> int:
        if self.family == "rising_hunger":
            return t // self.params["every"]
        return 0

    def barren(self, t: int) -> int:
        if self.family == "drought":
            return min(SIZE * SIZE, (SIZE * SIZE * t) // self.params["end"])
        return 0

    def public(self) -> dict:
        return {"family": self.family, **self.params}


FAMILIES = ("fading_growth", "shrinking_land", "rising_hunger", "drought")


def draw_hardship(rng: random.Random) -> Hardship:
    family = rng.choice(FAMILIES)
    if family == "rising_hunger":
        return Hardship(family, {"every": rng.randint(100, 400)})
    h = Hardship(family, {"end": rng.randint(500, 2000)})
    if family == "drought":
        h.order = rng.sample(range(SIZE * SIZE), SIZE * SIZE)
    return h


@dataclass
class World:
    seed: int
    capacity: list[float]
    creatures: list[Body]
    hardship: Hardship


def make_world(seed: int, hardship_seed: int | None = None) -> World:
    """The map for a seed. The hardship comes from hardship_seed (one per match);
    by default from the map seed itself (training)."""
    rng = random.Random(f"evosoc-map-{seed}")
    capacity = landscape(rng)
    creatures = first_creatures(rng)
    hrng = random.Random(f"evosoc-hardship-{seed if hardship_seed is None else hardship_seed}")
    return World(seed, capacity, creatures, draw_hardship(hrng))

"""The world: the sugar landscape and the first creatures (hardships: hardships.py).

Everything here is drawn from the map seed alone, so both nations get the
same map, the same first creatures and the same hardship.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from . import hardships
from .hardships import Hardship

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
class World:
    seed: int
    capacity: list[float]
    creatures: list[Body]
    hardship: Hardship


def make_world(seed: int, hardship_seed: int | None = None, hardship: str | None = None) -> World:
    """The map for a seed. On match day the House names the hardship and the
    match's hardship seed fills in its details; for training, both come from
    the map seed and the hardship is any one from the public library."""
    rng = random.Random(f"evosoc-map-{seed}")
    capacity = landscape(rng)
    creatures = first_creatures(rng)
    hseed = seed if hardship_seed is None else hardship_seed
    h = (hardships.make(hardship, hseed, SIZE * SIZE) if hardship
         else hardships.for_training(hseed, SIZE * SIZE))
    return World(seed, capacity, creatures, h)

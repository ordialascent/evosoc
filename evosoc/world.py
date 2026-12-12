"""The world: the sugar landscape and the first creatures (hardships: hardships.py).

Everything here is drawn from the map seed alone, so both nations get the
same map, the same first creatures and the same hardship.

Rules 4.0, "no two worlds alike": every map first draws its own world sheet
(its size, how many creatures start, how many sugar mountains, how fast sugar
grows back and when the clock stops). Under older rules every map has the
classic sheet: 50 x 50, 250 creatures, 2 to 4 mountains, regrowth 1, 5,000 ticks.
"""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass

from . import hardships
from .hardships import Hardship

RULES = "4.0"          # the current rules version (docs/rules.md); every run names its own
MAX_LEVEL = 4          # richest cell capacity
VISION = (1, 6)
METABOLISM = (1, 4)
MAX_AGE = (60, 100)
FIRST_SUGAR = (5.0, 25.0)
FERTILE = (12, 50)     # ages at which a creature can have children
RADIUS = (8.0, 16.0)   # a sugar mountain's radius

# The classic world, every map's sheet before rules 4.0 (and the unit the 4.0 sheet scales from).
SIZE = 50              # the grid is SIZE x SIZE and wraps around (a torus)
FIRST_CREATURES = 250
MOUNTAINS = (2, 4)
MAX_TICKS = 5000       # practical: a map stops here; nations still able to reproduce tie

# Rules 4.0: the ranges a world sheet is drawn from.
SHEET_SIZE = (50, 100)           # side length; the torus stays square
SHEET_CROWD = (0.7, 1.3)         # first creatures: 0.1 per cell times this
SHEET_REGROWTH = (0.5, 2.0)      # a factor on every tick's regrowth
SHEET_TICKS = (3000, 8000)       # the hidden clock
MIN_TICKS = SHEET_TICKS[0]       # the shortest a world can last (hardships end every world by then)


def version(rules: str) -> tuple[int, ...]:
    return tuple(int(p) for p in str(rules).split("."))


def no_two_alike(rules: str) -> bool:
    """Rules 4.0, "no two worlds alike": every map draws its own world sheet."""
    return version(rules) >= (4, 0)


@dataclass(frozen=True)
class Sheet:
    """A map's world sheet. Teams are told only `size`; the rest is public after the match."""

    size: int            # side length of the square torus
    creatures: int       # first creatures
    mountains: int       # sugar mountains
    regrowth: float      # factor on every tick's regrowth
    cap: int             # longest map (ticks); nations still able to reproduce then tie

    def public(self) -> dict:
        return asdict(self)


def draw_sheet(seed: int, rules: str = RULES) -> Sheet | None:
    """Rules 4.0: the map's world sheet, from its own stream of the seed. None before 4.0
    (the classic world, whose mountain count comes from the map's own stream)."""
    if not no_two_alike(rules):
        return None
    rng = random.Random(f"evosoc-sheet-{seed}")
    size = rng.randint(*SHEET_SIZE)
    area = size * size
    creatures = round(area * 0.1 * rng.uniform(*SHEET_CROWD))
    scale = area / (SIZE * SIZE)
    mountains = rng.randint(round(MOUNTAINS[0] * scale), round(MOUNTAINS[1] * scale))
    regrowth = round(rng.uniform(*SHEET_REGROWTH), 2)
    cap = rng.randint(*SHEET_TICKS)
    return Sheet(size, creatures, mountains, regrowth, cap)


def torus_dist(ax, ay, bx, by, size: int = SIZE):
    dx = abs(ax - bx)
    dy = abs(ay - by)
    return math.hypot(min(dx, size - dx), min(dy, size - dy))


def landscape(rng: random.Random, size: int, mountains: int) -> list[float]:
    """Capacity per cell (row-major): sugar mountains of random position and size."""
    peaks = [(rng.randrange(size), rng.randrange(size), rng.uniform(*RADIUS))
             for _ in range(mountains)]
    cap = []
    for y in range(size):
        for x in range(size):
            level = 0
            for px, py, r in peaks:
                level = max(level, math.ceil(MAX_LEVEL * (1.0 - torus_dist(x, y, px, py, size) / r)))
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


def first_creatures(rng: random.Random, size: int, count: int) -> list[Body]:
    cells = rng.sample(range(size * size), count)
    return [Body(c % size, c // size, rng.uniform(*FIRST_SUGAR), rng.randint(*VISION),
                 rng.randint(*METABOLISM), rng.randint(*MAX_AGE)) for c in cells]


@dataclass
class World:
    seed: int
    capacity: list[float]
    creatures: list[Body]
    hardship: Hardship
    sheet: Sheet
    rules: str = RULES     # the rules version the world was drawn under

    @property
    def size(self) -> int:
        return self.sheet.size


def make_world(seed: int, hardship: str | None = None, rules: str = RULES) -> World:
    """The map for a seed, under a rules version. On match day the House names the hardship;
    for training, any one from the public library is drawn. The seed fills in its details."""
    sheet = draw_sheet(seed, rules)
    rng = random.Random(f"evosoc-map-{seed}")
    if sheet is None:  # the classic world: its mountain count is the map stream's first draw
        sheet = Sheet(SIZE, FIRST_CREATURES, rng.randint(*MOUNTAINS), 1.0, MAX_TICKS)
    size = sheet.size
    capacity = landscape(rng, size, sheet.mountains)
    creatures = first_creatures(rng, size, sheet.creatures)
    h = (hardships.make(hardship, seed, size * size) if hardship
         else hardships.for_training(seed, size * size))
    return World(seed, capacity, creatures, h, sheet, rules)

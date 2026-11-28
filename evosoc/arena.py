"""The arena: a hidden map, a measuring device and a budget.

A contestant never sees the cities or the distances between them. The only
way to learn anything about the map is `measure` (one round trip) or
`measure_many` (several round trips), and every measured trip costs one unit
of budget, whoever asks and for whatever reason. When the budget is spent,
the next measurement raises `BudgetSpent` and the run is over. The result of
a run is the shortest trip measured.

Season 1 (Open Books): every measurement is public, so the arena also tells
anyone the best trip measured so far.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

from .operators import (edge_crossover, edge_crossover_many, inversion_mutation,
                        inversion_mutation_many)
from .rules import POPULATION, TRIBE_POPULATION
from .tsp import distance_matrix, make_cities


class BudgetSpent(Exception):
    """Raised when a measurement is asked for after the budget is used up."""


@dataclass(frozen=True)
class Toolbox:
    """The ways to make and change a trip, the same for every contestant (rules §1).

    Contestants decide who uses these tools, when and how often; they may
    not add new ones. `crossover` and `mutation` make one child; the
    `_many` versions do the same for a whole batch of children at once (one
    row each). A toolbox without them makes a batch one child at a time.
    """

    population: int
    crossover: Callable[[np.random.Generator, np.ndarray, np.ndarray], np.ndarray]
    mutation: Callable[[np.random.Generator, np.ndarray], np.ndarray]
    crossover_many: Callable[[np.random.Generator, np.ndarray, np.ndarray], np.ndarray] | None = None
    mutation_many: Callable[[np.random.Generator, np.ndarray], np.ndarray] | None = None

    def random_tour(self, rng: np.random.Generator, cities: int) -> np.ndarray:
        return rng.permutation(cities)

    def cross(self, rng: np.random.Generator, mothers: np.ndarray, fathers: np.ndarray) -> np.ndarray:
        """One crossover child per row pair."""
        if self.crossover_many is not None:
            return self.crossover_many(rng, mothers, fathers)
        return np.array([self.crossover(rng, m, f) for m, f in zip(mothers, fathers)],
                        dtype=mothers.dtype).reshape(mothers.shape)

    def mutate(self, rng: np.random.Generator, tours: np.ndarray) -> np.ndarray:
        """Each row mutated once."""
        if self.mutation_many is not None:
            return self.mutation_many(rng, tours)
        return np.array([self.mutation(rng, t) for t in tours], dtype=tours.dtype).reshape(tours.shape)

    def describe(self) -> dict:
        out = {"population": self.population, "crossover": self.crossover.__name__,
               "mutation": self.mutation.__name__}
        if self.crossover_many is not None or self.mutation_many is not None:
            out["batch"] = True
        return out


# The nation toolbox (Rules 1.2, Round 0 rerun, docs/round0.md): 1,000
# members, edge recombination and stretch reversal, a generation at a time.
# It never changes during the season.
TOOLBOX = Toolbox(population=POPULATION, crossover=edge_crossover, mutation=inversion_mutation,
                  crossover_many=edge_crossover_many, mutation_many=inversion_mutation_many)

# The tribe toolbox of Rules 1.1 (frozen with Baseline v1, retired before
# any match was played). Kept so Round 0's first record can be rerun.
TRIBE_TOOLBOX = Toolbox(population=TRIBE_POPULATION, crossover=edge_crossover,
                        mutation=inversion_mutation)

CURVE_POINTS = 20


def curve_marks(budget: int, points: int = CURVE_POINTS) -> np.ndarray:
    """Budget levels (measurements used) at which the best trip so far is recorded."""
    marks = np.unique(np.round(np.geomspace(min(100, budget), budget, points)).astype(int))
    return marks


def _meter(dist: np.ndarray) -> Callable[[np.ndarray], np.ndarray]:
    """A device that measures round trips on a map it keeps to itself."""

    def lengths(tours: np.ndarray) -> np.ndarray:
        return dist[tours, np.roll(tours, -1, axis=1)].sum(axis=1)

    return lengths


class Arena:
    """One run: one hidden map, one budget, one seed."""

    def __init__(self, cities: int, budget: int, seed: int, toolbox: Toolbox = TOOLBOX):
        self.cities = cities
        self.budget = budget
        self.seed = seed
        self.toolbox = toolbox
        # The contestant's own randomness: fixed by the seed, separate from the map's.
        self.rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))
        self.used = 0
        self.best_length = float("inf")
        self.best_tour: np.ndarray | None = None
        self._lengths = _meter(distance_matrix(make_cities(cities, seed)))
        self._marks = curve_marks(budget)
        self._curve: list[float] = []

    @property
    def remaining(self) -> int:
        return self.budget - self.used

    def measure(self, tour) -> float:
        """Length of one round trip. Costs 1 unit of budget."""
        return float(self.measure_many(np.asarray(tour)[None, :])[0])

    def measure_many(self, tours) -> np.ndarray:
        """Lengths of several round trips (shape (count, cities)). Costs 1 unit each.

        If the budget runs out part way, the trips that still fit are
        measured (and count), then `BudgetSpent` is raised.
        """
        tours = np.asarray(tours)
        if tours.ndim != 2 or tours.shape[1] != self.cities:
            raise ValueError(f"tours must have shape (count, {self.cities})")
        if not (np.sort(tours, axis=1) == np.arange(self.cities)).all():
            raise ValueError("every tour must visit each city exactly once")
        if self.remaining <= 0:
            raise BudgetSpent
        fits = tours[: self.remaining]
        lengths = self._lengths(fits)
        self._record(fits, lengths)
        if len(fits) < len(tours):
            raise BudgetSpent
        return lengths

    def _record(self, tours: np.ndarray, lengths: np.ndarray) -> None:
        start = self.used
        self.used += len(tours)
        # Best so far after each measurement, to fill in the curve marks passed.
        running = np.minimum.accumulate(np.r_[self.best_length, lengths])[1:]
        k = int(np.argmin(lengths))
        if lengths[k] < self.best_length:
            self.best_length = float(lengths[k])
            self.best_tour = tours[k].copy()
        while len(self._curve) < len(self._marks) and self._marks[len(self._curve)] <= self.used:
            self._curve.append(float(running[self._marks[len(self._curve)] - start - 1]))

    def curve(self) -> list[list[float]]:
        """[[measurements used, best trip so far], ...] at the curve marks reached."""
        return [[int(m), v] for m, v in zip(self._marks, self._curve)]

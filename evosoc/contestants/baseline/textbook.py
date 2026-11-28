"""The textbook genetic algorithm for a nation, a whole generation at a time.

The same rules as Baseline v0 (keep the `elite` shortest trips; every other
place goes to a child whose mother and father each win a contest of
`contest_size` random members; a child is a crossover of its parents with
probability `crossover_rate`, otherwise a copy of its mother, and has a
stretch reversed with probability `mutation_rate`; every child is measured
once), written for 1,000 members: each matter decides for the whole
generation at once with numpy, and children are made with the toolbox's
batch tools.

Not a contestant itself: Round 0 tunes its settings (evosoc/tuning.py) and
Baseline v2 freezes them. Each matter is still one method, so a later
version can hand exactly one matter to a Board or to the Members by
overriding it.
"""

from __future__ import annotations

import numpy as np

from ...arena import Arena
from .baseline_v0 import Baseline


class TextbookGA(Baseline):
    # Survival: the `elite` shortest trips stay.
    def survivors(self, rng, pop, lengths) -> np.ndarray:
        return np.argsort(lengths, kind="stable")[: self.elite]

    # Reproduction
    def mothers(self, rng, pop, lengths, count: int) -> np.ndarray:
        return self.contests(rng, lengths, count)

    # Pairing
    def fathers(self, rng, pop, lengths, mothers: np.ndarray) -> np.ndarray:
        return self.contests(rng, lengths, len(mothers))

    # Contact: who can be drawn into a contest (everyone).
    def contests(self, rng, lengths, count: int) -> np.ndarray:
        """Winners of `count` contests, each among `contest_size` random members."""
        picks = rng.integers(0, len(lengths), size=(count, self.contest_size))
        return picks[np.arange(count), np.argmin(lengths[picks], axis=1)]

    # Variation
    def children(self, rng, toolbox, pop, mothers: np.ndarray, fathers: np.ndarray) -> np.ndarray:
        out = pop[mothers].copy()
        crossed = np.flatnonzero(rng.random(len(mothers)) < self.crossover_rate)
        if len(crossed):
            out[crossed] = toolbox.cross(rng, pop[mothers[crossed]], pop[fathers[crossed]])
        mutated = np.flatnonzero(rng.random(len(mothers)) < self.mutation_rate)
        if len(mutated):
            out[mutated] = toolbox.mutate(rng, out[mutated])
        return out

    def play(self, arena: Arena) -> None:
        rng, toolbox = arena.rng, arena.toolbox
        size = toolbox.population
        pop = np.argsort(rng.random((size, arena.cities)), axis=1)  # random trips
        lengths = arena.measure_many(pop)
        while True:
            kept = self.survivors(rng, pop, lengths)
            mothers = self.mothers(rng, pop, lengths, size - len(kept))
            fathers = self.fathers(rng, pop, lengths, mothers)
            children = self.children(rng, toolbox, pop, mothers, fathers)
            child_lengths = self.measure_children(arena, children)
            pop = np.concatenate([pop[kept], children])
            lengths = np.concatenate([lengths[kept], child_lengths])

"""Registrar v1: the Board keeps the books, so no trip is paid for twice.

Baseline v2 with one matter handed to a Board: variation. Under Open Books
every measured trip is public. The Board keeps one registry of every trip
the nation has measured. Before a generation's children are measured, it
checks each planned child against the registry (and against its siblings):
a child that would be a copy of a known trip is ordered to have one more
stretch reversed, and is checked again, up to `orders` times. Every other
child is made exactly as the Law makes it.

Why: Baseline v2's nation converges. In the Marathon, after about a sixth
of the budget, nine children in ten are trips the nation has already
measured, so most of the budget pays again for knowledge it has. The Board
sees the whole registry and puts that budget on trips nobody has tried.

The registry stores a 64-bit fingerprint of each trip (a weighted sum of
its cities by position), not the trip itself.
"""

from __future__ import annotations

import numpy as np

from ..baseline.baseline_v2 import BaselineV2


class RegistrarV1(BaselineV2):
    name = "Registrar"
    version = 1
    team = "centralizers"
    parent = "baseline_v2"
    idea = ("A Board keeps the public registry of every measured trip and orders any planned "
            "child that would copy a known trip to be changed until it is new.")
    battle_cry = ("We keep the books. They pay again and again for trips they already know; "
                  "we spend every measurement on something new.")
    declaration = {
        "survival": ("law", "the 2 shortest trips are kept unchanged"),
        "reproduction": ("law", "each child's mother wins a contest of 7 random members"),
        "pairing": ("law", "each child's father wins a separate contest of 7 random members"),
        "variation": ("board", "every child: edge recombination of its parents; 1 in 10 also gets a "
                               "reversed stretch; the Board checks every planned child against its "
                               "registry of all measured trips and orders a copy of a known trip "
                               "(or of a sibling) to get one more reversed stretch, up to 5 times"),
        "resources": ("law", "every child is measured once; nothing else is measured"),
        "contact": ("law", "everyone can meet everyone"),
    }

    orders = 5  # how many times the Board may send a child back

    def play(self, arena) -> None:
        # A fresh registry for every map. The fingerprint weights are fixed,
        # so they do not touch the run's randomness.
        self._weights = np.random.default_rng(0).integers(
            1, 2**63, size=arena.cities, dtype=np.uint64)
        self._registry: set[int] = set()
        super().play(arena)

    def _fingerprints(self, tours: np.ndarray) -> np.ndarray:
        return (tours.astype(np.uint64) * self._weights).sum(axis=1, dtype=np.uint64)

    # Variation: the Law's children, then the Board's orders.
    def children(self, rng, toolbox, pop, mothers, fathers) -> np.ndarray:
        out = super().children(rng, toolbox, pop, mothers, fathers)
        prints = self._fingerprints(out)
        for _ in range(self.orders):
            known = self._known(prints)
            if not known.any():
                break
            redo = np.flatnonzero(known)
            out[redo] = toolbox.mutate(rng, out[redo])
            prints[redo] = self._fingerprints(out[redo])
        return out

    def _known(self, prints: np.ndarray) -> np.ndarray:
        """Which planned children copy a registered trip or an earlier sibling."""
        registry = self._registry
        seen: set[int] = set()
        known = np.zeros(len(prints), dtype=bool)
        for k, p in enumerate(prints.tolist()):
            if p in registry or p in seen:
                known[k] = True
            else:
                seen.add(p)
        return known

    # Resources stay with the Law (every child measured once); the Board
    # only writes what was measured into its registry.
    def measure_children(self, arena, children: np.ndarray) -> np.ndarray:
        lengths = super().measure_children(arena, children)
        self._registry.update(self._fingerprints(children).tolist())
        return lengths


contestant = RegistrarV1()

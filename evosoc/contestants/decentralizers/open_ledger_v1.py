"""Open Ledger v1: every member reads the public books itself; nobody keeps them for it.

Baseline v2 with one matter handed to the Members: variation. Under Open
Books every measured trip is public and anyone may read it at no cost
(rules §2). A generation's children are born and measured in 20 waves of
50. Before it is measured, each child checks for itself whether its trip is
already in the public record (every trip measured so far, including the
earlier waves of its own generation) or is the same as one of the 10 children
born just before it in its wave (the members it meets). If so, it reverses
one more stretch of its own trip and checks again, up to `tries` times.
Every other child is made exactly as the Law makes it.

Why: Baseline v2's nation converges, and then most children are trips the
nation has already measured. The Registrar answers with a Board that keeps
a registry and gives orders. Open Ledger answers that with Open Books there
is nothing for a Board to know that a member cannot read itself.

The public record is read through a 64-bit fingerprint of each trip (a
weighted sum of its cities by position), the same lookup any reader uses.
"""

from __future__ import annotations

import numpy as np

from ..baseline.baseline_v2 import BaselineV2


class OpenLedgerV1(BaselineV2):
    name = "Open Ledger"
    version = 1
    team = "decentralizers"
    parent = "baseline_v2"
    idea = ("Each child reads the public record of measured trips itself and, if its own trip is "
            "already known, changes it before it is measured.")
    battle_cry = ("The books are open. We don't need a clerk to read them for us: every one of us "
                  "checks for itself, and nobody waits for orders.")
    declaration = {
        "survival": ("law", "the 2 shortest trips are kept unchanged"),
        "reproduction": ("law", "each child's mother wins a contest of 7 random members"),
        "pairing": ("law", "each child's father wins a separate contest of 7 random members"),
        "variation": ("member", "every child: edge recombination of its parents; 1 in 10 also gets a "
                                "reversed stretch; children are born in 20 waves of 50; each child "
                                "reads the public record of measured trips and meets the 10 children "
                                "born just before it in its wave; if its trip is among them it "
                                "reverses one more stretch of its own trip, up to 5 times"),
        "resources": ("law", "every child is measured once; nothing else is measured"),
        "contact": ("law", "everyone can meet everyone"),
    }

    waves = 20  # waves per generation
    meets = 10  # wave-mates a child compares itself with (rules §6: at most 10)
    tries = 5   # how many times a child may change its own trip

    def play(self, arena) -> None:
        # The fingerprint weights are fixed, so they do not touch the run's randomness.
        self._weights = np.random.default_rng(0).integers(
            1, 2**63, size=arena.cities, dtype=np.uint64)
        self._public: set[int] = set()  # fingerprints of every trip measured on this map
        super().play(arena)

    def _fingerprints(self, tours: np.ndarray) -> np.ndarray:
        return (tours.astype(np.uint64) * self._weights).sum(axis=1, dtype=np.uint64)

    def _copies(self, prints: list[int]) -> list[int]:
        """Children whose trip is on the public record or equals one of the 10 met before it."""
        public, m = self._public, self.meets
        return [k for k, p in enumerate(prints) if p in public or p in prints[max(0, k - m):k]]

    # The Law's variation makes the children; each child's own check happens
    # wave by wave as they are measured, so later waves read earlier ones.
    def measure_children(self, arena, children: np.ndarray) -> np.ndarray:
        rng, toolbox = arena.rng, arena.toolbox
        out = np.empty(len(children))
        bounds = np.linspace(0, len(children), self.waves + 1).astype(int)
        for a, b in zip(bounds[:-1].tolist(), bounds[1:].tolist()):
            wave = children[a:b]
            for _ in range(self.tries):
                copies = self._copies(self._fingerprints(wave).tolist())
                if not copies:
                    break
                wave[copies] = toolbox.mutate(rng, wave[copies])
            try:
                out[a:b] = arena.measure_many(wave)
            finally:
                self._public.update(self._fingerprints(wave).tolist())
        return out


contestant = OpenLedgerV1()

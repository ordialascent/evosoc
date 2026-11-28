"""Baseline v2: the textbook genetic algorithm for a nation, tuned and frozen.

Round 0's result at Rules 1.2 (data/tuning/baseline_v2.json, docs/round0.md).
1,000 members. Each generation keeps the 2 shortest trips; every other place
goes to a child whose two parents each win a contest of 7 random members;
every child is an edge recombination of its parents, and 1 child in 10 also
has one stretch reversed. Every child is measured once. With it the
season-1 toolbox is frozen: 1,000 members, edge recombination, stretch
reversal (arena.TOOLBOX).

The yardstick of every match and the common ancestor of both teams' first
contestants. Never edited.
"""

from __future__ import annotations

from .textbook import TextbookGA


class BaselineV2(TextbookGA):
    version = 2
    parent = "baseline_v1"
    idea = ("The textbook genetic algorithm with the settings that won Round 0's tuning search "
            "for a nation of 1,000.")
    declaration = {
        "survival": ("law", "the 2 shortest trips are kept unchanged"),
        "reproduction": ("law", "each child's mother wins a contest of 7 random members"),
        "pairing": ("law", "each child's father wins a separate contest of 7 random members"),
        "variation": ("law", "every child: edge recombination of its parents; 1 in 10 also gets a "
                             "reversed stretch"),
        "resources": ("law", "every child is measured once; nothing else is measured"),
        "contact": ("law", "everyone can meet everyone"),
    }

    elite = 2
    contest_size = 7
    crossover_rate = 1.0
    mutation_rate = 0.1


contestant = BaselineV2()

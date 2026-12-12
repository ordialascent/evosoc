"""What the teams build on: the views a creature gets, the actions it can take,
and the two team interfaces (Government for the Centralizers, Mind for the
Decentralizers). The rules are in docs/rules.md.
"""

from __future__ import annotations

from dataclasses import dataclass

# The four neighbouring cells. y grows downwards (south).
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}


class Neighbour:
    """A creature on a neighbouring cell, as anyone can see it: its body, its state,
    its id (unique for life) and its parents' ids (empty for the first creatures)."""

    __slots__ = ("sugar", "age", "vision", "metabolism", "fertile", "signal", "id", "parents")

    def __init__(self, sugar, age, vision, metabolism, fertile, signal, id=0, parents=()):
        self.sugar = sugar
        self.age = age
        self.vision = vision
        self.metabolism = metabolism
        self.fertile = fertile
        self.signal = signal
        self.id = id
        self.parents = parents

    def __repr__(self):
        return (f"Neighbour(id={self.id}, sugar={self.sugar:.2f}, age={self.age}, vision={self.vision}, "
                f"metabolism={self.metabolism}, fertile={self.fertile}, signal={self.signal:.2f})")


class View:
    """Everything one creature knows about the world at this moment.

    cells: (dx, dy, sugar, occupied) for its own cell (0, 0) first, then every
        cell it can see along the four directions, nearest first.
    neighbours: {"N"|"E"|"S"|"W": Neighbour} for occupied neighbouring cells.
    hunger: the sugar the creature burns this tick (its metabolism plus any
        hardship), so it knows what it needs.
    dice: a fresh random number in [0, 1), the only source of chance a team may use.
    id, parents: the creature's own id and its parents' ids.
    will: the id of the creature that inherits its sugar when it dies (or None).
    piles: (rules 3.0) the sugar lying in a pile on each cell of `cells`, in the same
        order (piles[0] is its own cell; 0.0 where there is none). Piles belong to nobody:
        any creature may pick up from the pile on its own cell.
    size: the side length of this map (x and y run from 0 to size - 1 and wrap around).
        Rules 4.0: every map draws its own world, from 50 x 50 to 100 x 100; the size is
        all a team is told about it. Under older rules it is always 50.
    """

    __slots__ = ("tick", "x", "y", "sugar", "age", "vision", "metabolism", "hunger",
                 "max_age", "fertile", "signal", "cells", "neighbours", "dice",
                 "id", "parents", "will", "piles", "size")

    def __init__(self, tick, x, y, sugar, age, vision, metabolism, hunger, max_age, fertile,
                 signal, cells, neighbours, dice, id=0, parents=(), will=None, piles=None, size=50):
        self.tick = tick
        self.x = x
        self.y = y
        self.sugar = sugar
        self.age = age
        self.vision = vision
        self.metabolism = metabolism
        self.hunger = hunger
        self.max_age = max_age
        self.fertile = fertile
        self.signal = signal
        self.cells = cells
        self.neighbours = neighbours
        self.dice = dice
        self.id = id
        self.parents = parents
        self.will = will
        self.piles = piles if piles is not None else (0.0,) * len(cells)
        self.size = size

    @property
    def pile(self) -> float:
        """The sugar lying on the creature's own cell (rules 3.0)."""
        return self.piles[0]

    def best_cell(self):
        """The visible free cell with the most sugar, nearest first on ties (Sugarscape's rule M)."""
        best, best_sugar, best_dist = (0, 0), self.cells[0][2], 0
        for dx, dy, sugar, occupied in self.cells[1:]:
            if occupied:
                continue
            dist = abs(dx) + abs(dy)
            if sugar > best_sugar or (sugar == best_sugar and dist < best_dist):
                best, best_sugar, best_dist = (dx, dy), sugar, dist
        return best


class Act:
    """What a creature does with its neighbours this tick. All fields optional.

    mate: direction of the neighbour to have a child with (both must ask each other).
    endow: sugar this creature gives the child.
    give, amount: direction of a neighbour and sugar to give it.
    signal: a number in [0, 1] its neighbours see from now on.
    will: id of the creature that inherits this one's sugar when it dies; -1 revokes the
        will. It stays until changed. Rules 2.x: on death by old age, heir anywhere.
        Rules 3.0: on any death, only if the heir is then on the same or a neighbouring
        cell; otherwise the sugar falls onto the cell where it died.
    drop: (rules 3.0) sugar this creature puts down onto a pile on its own cell.
    pick: (rules 3.0) sugar it picks up from the pile on its own cell (up to what lies there).
    tax, grant: laws only. Rules 2.x: sugar paid to / asked from the treasury.
        Rules 3.0 (no treasury): tax is a drop and grant is a pick, on the member's own cell.
    """

    __slots__ = ("mate", "endow", "give", "amount", "signal", "tax", "grant", "will", "drop", "pick")

    def __init__(self, mate=None, endow=0.0, give=None, amount=0.0, signal=None, tax=0.0, grant=0.0,
                 will=None, drop=0.0, pick=0.0):
        self.mate = mate
        self.endow = endow
        self.give = give
        self.amount = amount
        self.signal = signal
        self.tax = tax
        self.grant = grant
        self.will = will
        self.drop = drop
        self.pick = pick


@dataclass(frozen=True)
class Gene:
    """One value on a Decentralizer menu: its range and its starting value."""

    lo: float
    hi: float
    start: float


class Me:
    """A Decentralizer creature's own inside: its genome and its private memory.

    The creature may change both, and nobody else can read them.
    """

    __slots__ = ("genome", "memory")

    def __init__(self, genome: dict, memory: dict):
        self.genome = genome
        self.memory = memory


class Census:
    """What a government knows at the start of a tick: every member's own view
    (its citizens are its eyes), the stores and last tick's births and deaths.

    piles: (rules 3.0) (x, y) -> sugar, for every pile its members can see this tick.
    treasury: rules 2.x, the treasury. Rules 3.0 has no treasury: this is the total of
        `piles`, kept so that old governments still run.
    size: the side length of this map, as in every View (rules 4.0: 50 to 100; the rest of
        the world sheet, such as how long the map can last, is not told)."""

    __slots__ = ("tick", "treasury", "reports", "births", "deaths", "piles", "size")

    def __init__(self, tick, treasury, reports, births, deaths, piles=None, size=50):
        self.tick = tick
        self.treasury = treasury
        self.reports = reports
        self.births = births
        self.deaths = deaths
        self.piles = piles if piles is not None else {}
        self.size = size


class Law:
    """A Centralizer law: one rule, applied to every member alike.

    It may depend on the member's situation (its View) but on nothing else, and it
    may not change while it is in force. The government replaces it with a new one.
    """

    def social(self, view: View) -> Act | None:
        return None

    def move(self, view: View) -> tuple[int, int] | None:
        return None


class Government:
    """A Centralizer contestant. One instance runs a nation for a whole map;
    its attributes are its memory. legislate() returns the law for this tick,
    or None to keep the one in force."""

    def legislate(self, census: Census) -> Law | None:
        raise NotImplementedError


class Mind:
    """A Decentralizer contestant: the menu every creature carries.

    GENES declares the values a creature carries (name -> Gene). social() and move()
    are pure functions of the creature's own inside (Me) and its View; they are
    called on the class, never on an instance, and the class must not change.
    """

    GENES: dict[str, Gene] = {}

    @staticmethod
    def social(me: Me, view: View) -> Act | None:
        return None

    @staticmethod
    def move(me: Me, view: View) -> tuple[int, int] | None:
        return None

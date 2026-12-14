"""Tiny contestants for the tests. Not entered in the show."""

from evosoc.api import Act, Gene, Government, Law, Mind


def first_fertile(view):
    for d in ("N", "E", "S", "W"):
        n = view.neighbours.get(d)
        if n is not None and n.fertile:
            return d
    return None


class Forage(Law):
    """Go to the richest cell; have a child with the first fertile neighbour when rich."""

    def __init__(self, threshold=20.0):
        self.threshold = threshold

    def social(self, view):
        if view.fertile and view.sugar > self.threshold:
            return Act(mate=first_fertile(view), endow=view.sugar / 2)
        return None

    def move(self, view):
        return view.best_cell()


class PlainGovernment(Government):
    def legislate(self, census):
        return Forage() if census.tick == 0 else None


class TaxingGovernment(Government):
    """Taxes the rich, grants to the hungry: exercises the treasury."""

    class Rule(Forage):
        def social(self, view):
            a = super().social(view) or Act()
            if view.sugar > 30:
                a.tax = 5.0
            if view.sugar < view.hunger:
                a.grant = 2.0
            return a

    def legislate(self, census):
        return self.Rule() if census.tick == 0 else None


class PlainMind(Mind):
    GENES = {"threshold": Gene(0.0, 100.0, 20.0), "endow": Gene(0.0, 1.0, 0.5)}

    @staticmethod
    def social(me, view):
        if view.fertile and view.sugar > me.genome["threshold"]:
            return Act(mate=first_fertile(view), endow=view.sugar * me.genome["endow"])
        return None

    @staticmethod
    def move(me, view):
        return view.best_cell()


class LearningMind(PlainMind):
    """Changes its own threshold when hungry and remembers how often."""

    @staticmethod
    def move(me, view):
        if view.sugar < 2 * view.hunger:
            me.genome["threshold"] += 1.0
            me.memory["hungry"] = me.memory.get("hungry", 0) + 1
        return view.best_cell()


class Heirs(PlainGovernment):
    """Everyone leaves its sugar to the creature with the next id."""

    class Rule(Forage):
        def social(self, view):
            a = super().social(view) or Act()
            a.will = view.id + 1
            return a

    def legislate(self, census):
        return self.Rule() if census.tick == 0 else None


class FiftyMind(PlainMind):
    """Assumes the world is 50 x 50: crashes on the first bigger map."""

    @staticmethod
    def move(me, view):
        if view.size != 50:
            raise IndexError(view.size)
        return PlainMind.move(me, view)


class CrashingMind(PlainMind):
    """Raises on its first move: code that crashes breaks a rule."""

    @staticmethod
    def move(me, view):
        raise KeyError((view.x, view.y))

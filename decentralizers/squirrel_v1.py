"""Squirrel v1: every creature keeps its own hoard and hands it down its family line.

No plan, no pool. Each creature decides from its own genes how big a reserve it
wants before it risks a child, how much it gives that child, when it shares with
its kin and how it scouts for food. When it is going to die anyway (starving
this tick, or at the end of its life) it hands everything to the neighbour that
will make the best use of it, preferably its own child, and its will names a
child too. When the food it finds falls short of its hunger (a famine it judges
for itself), it raises the bar for children, stays close to company instead of
wandering, and the poorer hand their sugar to a richer, younger neighbour, so
fewer mouths carry the hoard further. Wealth flows down family lines into the
hard times; evolution tunes every threshold on its own.
"""

from evosoc.api import Act, Gene, Mind

NAME = "Squirrel"
IDEA = ("Every creature hoards a reserve sized by its own genes, breeds only when that "
        "reserve is full, and passes its hoard down its family line by gift and by will.")
BATTLE_CRY = "Nobody plans the winter. Everybody fills their own nest."

ORDER = ("N", "E", "S", "W")
STEP = (("N", (0, -1)), ("E", (1, 0)), ("S", (0, 1)), ("W", (-1, 0)))


def _reserve(g, view):
    """Sugar this creature wants to hold before it spends on anything: a number of
    ticks of its current hunger, plus a fixed cushion."""
    return g["reserve_ticks"] * view.hunger + g["reserve_base"]


def _kin(me_id, my_parents, n):
    """Child, parent or sibling."""
    if me_id in n.parents or n.id in my_parents:
        return True
    return bool(my_parents) and bool(set(my_parents) & set(n.parents))


def _heir_pick(view, kids):
    """The best neighbour to receive a hoard: my youngest child next to me, else the
    youngest kin, else the youngest creature with the lowest metabolism."""
    best, best_key = None, None
    for d in ORDER:
        n = view.neighbours.get(d)
        if n is None:
            continue
        kin = 2 if n.id in kids or view.id in n.parents else (1 if _kin(view.id, view.parents, n) else 0)
        key = (kin, -n.metabolism, -n.age, n.id)
        if best_key is None or key > best_key:
            best, best_key = d, key
    return best


def _best_income(view):
    """Most sugar this creature could pick up this tick (if the cell stays free)."""
    best = view.cells[0][2]
    for _, _, s, occ in view.cells[1:]:
        if not occ and s > best:
            best = s
    return best


class Mind(Mind):
    GENES = {
        # reserve before breeding: ticks of hunger + a cushion
        "reserve_ticks": Gene(0.0, 60.0, 12.0),
        "reserve_base": Gene(0.0, 100.0, 20.0),
        # share of own sugar given to a child
        "endow": Gene(0.05, 0.8, 0.35),
        # the partner must hold at least this many ticks of its hunger
        "partner_ticks": Gene(0.0, 40.0, 5.0),
        # kin support: give a poor relative if I am this many times above my reserve
        "kin_rich": Gene(1.0, 6.0, 2.0),
        "kin_share": Gene(0.0, 0.5, 0.15),
        # hand the hoard over this many ticks before old age (the will covers the rest)
        "handover_lead": Gene(0.0, 10.0, 1.0),
        # scouting: keep a heading for this many ticks when nothing is in sight
        "scout_persist": Gene(1.0, 40.0, 20.0),
        # move to a cell only if it beats staying by this much
        "stay_bias": Gene(0.0, 2.0, 0.0),
        # caution grows when hunger rises above the metabolism (the world turns harsh)
        "caution": Gene(0.0, 3.0, 0.0),
        # the reserve wanted before breeding falls as the fertile years run out
        "urgency": Gene(0.0, 3.0, 1.0),
        # family planning: most children in a life, and the most crowding I accept
        "max_kids": Gene(0.0, 8.0, 3.0),
        "crowd": Gene(0.0, 1.0, 0.3),
        # famine: when the food I find falls below this share of my hunger
        "famine_ratio": Gene(0.0, 4.0, 2.2),
        "famine_memory": Gene(0.01, 0.5, 0.1),
        # in famine: the reserve wanted before breeding is this many times bigger
        "famine_reserve": Gene(0.5, 10.0, 3.0),
        # in famine: give my all to a neighbour that can outlast me when I have under this many ticks
        "sacrifice_ticks": Gene(0.0, 400.0, 150.0),
        # in famine: walk towards others (to breed and to share) rather than wander
        "gather": Gene(0.0, 1.0, 1.0),
        # in famine: breed only with partners of at most this metabolism (children take one parent's)
        "partner_met": Gene(1.0, 4.99, 4.99),
    }

    @staticmethod
    def social(me, view):
        g, mem = me.genome, me.memory
        kids = mem.get("kids")
        if kids is None:
            kids = mem["kids"] = []
        for n in view.neighbours.values():
            if view.id in n.parents and n.id not in kids:
                kids.append(n.id)
                if len(kids) > 6:
                    del kids[0]

        food = _best_income(view)
        ema = mem.get("food", food)
        ema += g["famine_memory"] * (food - ema)
        mem["food"] = ema
        famine = ema < g["famine_ratio"] * view.hunger
        mem["famine"] = famine

        act = Act()
        # Will: my latest child, else whoever looks most promising next to me.
        if kids:
            if view.will != kids[-1]:
                act.will = kids[-1]
        elif view.neighbours:
            d = _heir_pick(view, kids)
            if d is not None:
                hid = view.neighbours[d].id
                if view.will != hid:
                    act.will = hid

        # Doomed: starving this tick, or at the end of life. Hand everything over.
        doomed = (view.sugar + food < view.hunger
                  or view.age + g["handover_lead"] >= view.max_age)
        if doomed and view.neighbours and view.sugar > 0:
            d = _heir_pick(view, kids)
            act.give, act.amount = d, view.sugar
            act.signal = 0.0
            return act

        if famine and view.neighbours and view.sugar < g["sacrifice_ticks"] * view.hunger:
            mine = view.sugar / view.hunger
            best, best_key = None, None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None:
                    continue
                theirs = n.sugar / (view.hunger - view.metabolism + n.metabolism)
                left = 80 - n.age
                if theirs > mine and left > mine:
                    key = (n.fertile, _kin(view.id, view.parents, n), theirs)
                    if best_key is None or key > best_key:
                        best, best_key = d, key
            if best is not None:
                act.give, act.amount = best, view.sugar
                act.signal = 0.0
                return act

        harsh = view.hunger - view.metabolism
        reserve = _reserve(g, view) * (1.0 + g["caution"] * harsh / max(1, view.metabolism))
        if famine:
            reserve *= g["famine_reserve"]
        left = max(0.0, min(1.0, (50 - view.age) / 38.0))
        reserve *= left ** g["urgency"]
        seen = len(view.cells) - 1
        crowd = sum(1 for c in view.cells[1:] if c[3]) / seen if seen else 0.0
        ready = (view.fertile and view.sugar >= reserve and mem.get("born", 0) < g["max_kids"]
                 and (crowd <= g["crowd"] or (mem.get("born", 0) == 0 and view.age > 40)))

        if ready:
            cands = []
            for d in ORDER:
                n = view.neighbours.get(d)
                if (n is not None and n.fertile and n.signal >= 0.5
                        and n.sugar >= g["partner_ticks"] * view.hunger
                        and (not famine or n.metabolism <= g["partner_met"])):
                    cands.append((n.id, d))
            if cands:
                cands.sort()
                act.mate = cands[-1][1]
                act.endow = view.sugar * g["endow"]
                mem["pend"] = (view.sugar, act.endow)
        act.signal = 1.0 if ready else 0.0

        # Kin support: help a starving relative when I am well above my reserve.
        if act.mate is None and view.sugar > g["kin_rich"] * reserve:
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is not None and n.sugar < view.hunger * 2 and _kin(view.id, view.parents, n):
                    act.give, act.amount = d, view.sugar * g["kin_share"]
                    break
        return act

    @staticmethod
    def move(me, view):
        g, mem = me.genome, me.memory
        pend = mem.pop("pend", None)
        if pend is not None and view.sugar <= pend[0] - 0.5 * pend[1]:
            mem["born"] = mem.get("born", 0) + 1
        here = view.cells[0][2]
        best, best_s, best_d = (0, 0), here + g["stay_bias"], 0
        for dx, dy, s, occ in view.cells[1:]:
            if occ:
                continue
            d = abs(dx) + abs(dy)
            if s > best_s or (s == best_s and s > 0 and d < best_d):
                best, best_s, best_d = (dx, dy), s, d
        if best != (0, 0) or here > 0:
            mem.pop("head", None)
            return best
        # Nothing in sight. In famine, stay with company or walk to the nearest creature.
        if mem.get("famine") and view.neighbours and view.dice < g["gather"]:
            return None
        if mem.get("famine") and view.dice < g["gather"]:
            near, near_d = None, 99
            for dx, dy, _, occ in view.cells[1:]:
                d = abs(dx) + abs(dy)
                if occ and 1 < d < near_d:
                    near, near_d = (dx, dy), d
            if near is not None:
                sx = (near[0] > 0) - (near[0] < 0)
                sy = (near[1] > 0) - (near[1] < 0)
                tgt = (near[0] - sx, near[1] - sy)
                for dx, dy, _, occ in view.cells[1:]:
                    if (dx, dy) == tgt and not occ:
                        return tgt
        # Scout along a heading, as far as I can see.
        head = mem.get("head")
        if head is None or head[1] <= 0:
            head = [ORDER[int(view.dice * 4) % 4], int(g["scout_persist"])]
        head[1] -= 1
        mem["head"] = head
        sx, sy = dict(STEP)[head[0]]
        for k in range(view.vision, 0, -1):
            for dx, dy, _, occ in view.cells[1:]:
                if dx == sx * k and dy == sy * k and not occ:
                    return (dx, dy)
        mem.pop("head", None)
        return None

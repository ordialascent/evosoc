"""Wayfinder v8: the relay.

Under the flood the nation lives on the last islands, and it lives only while two members
young enough to have children are alive. On the ark (once a creature has seen the land fail)
Wayfinder v7 wanted ark_ticks of food in its pocket before every child, at any age. On the
last island the band held thousands of sugar between them, but each pocket stayed below
that bar, the forty-year-olds never had children, nobody younger was born, and the band aged
out with its savings untouched, a few ticks before the last peak went under.

Wayfinder v8 is v7 with one change: on the ark the sugar a creature wants before a child
falls as its fertile years run out (times the share of them left, to the power ark_urgency),
as the everyday reserve already did. A creature near the end of its fertile years spends on
a child what it would never live to spend, and the line is handed on. Each decides from its
own age and pocket; nothing is shared.
"""

import math

from evosoc.api import Act, Gene, Mind, View

NAME = "Wayfinder"
IDEA = ("When the land fails, a creature wants less savings before a child the fewer "
        "fertile years it has left, so the band hands the line on instead of ageing out "
        "on full pockets.")
BATTLE_CRY = "Pass the baton before the whistle."

ORDER = ("N", "E", "S", "W")
# The nation's meeting place is the middle of the map, the same for every creature: a
# convention, like a town square everyone knows, not a message. Each creature works it out
# from the size of the world it is told.
# the most fields a creature keeps in its head
KNOWN = 60
STEP = (("N", (0, -1)), ("E", (1, 0)), ("S", (0, 1)), ("W", (-1, 0)))
# a bite bigger than this share of my pocket is a swarm (a pocket that merely rots loses less)
SWARM = 0.0199


def _kin(me_id, my_parents, n):
    """Child, parent or sibling."""
    if me_id in n.parents or n.id in my_parents:
        return True
    return bool(my_parents) and bool(set(my_parents) & set(n.parents))


def _heir_pick(view, kids):
    """The best neighbour to receive a hoard: light eater first, then my own child,
    then kin, then the youngest."""
    best, best_key = None, None
    for d in ORDER:
        n = view.neighbours.get(d)
        if n is None:
            continue
        kin = 2 if n.id in kids or view.id in n.parents else (1 if _kin(view.id, view.parents, n) else 0)
        key = (-n.metabolism, kin, -n.age, n.id)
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
        # the will goes to a neighbour expected to live this many ticks longer than my heir
        "heir_margin": Gene(0.0, 40.0, 5.0),
        # scouting: keep a heading for this many ticks when nothing is in sight
        "scout_persist": Gene(1.0, 40.0, 20.0),
        # the reserve wanted before breeding falls as the fertile years run out
        "urgency": Gene(0.0, 3.0, 1.0),
        # family planning: most children in a life, and the most crowding I accept
        "max_kids": Gene(0.0, 8.0, 3.0),
        "crowd": Gene(0.0, 1.0, 0.3),
        # choosy breeding: partners burn at most this much more than the lightest body
        "mate_met": Gene(1.0, 4.99, 1.5),
        # famine: when the food I find falls below this share of my hunger
        "famine_ratio": Gene(0.0, 4.0, 2.2),
        "famine_memory": Gene(0.01, 0.5, 0.1),
        "famine_reserve": Gene(0.5, 10.0, 3.0),
        # in famine while hunger rises: give my all to a neighbour that can outlast me when I
        # have under this many ticks
        "sacrifice_ticks": Gene(0.0, 400.0, 150.0),
        # the ark: the sugar on the land I see, on average, stays below this much (or, with
        # this chance per tick, my hunger rises above my body's own)
        "ark_ratio": Gene(0.0, 2.0, 0.4),
        "hunger_board": Gene(0.0, 1.0, 0.0),
        "ark_memory": Gene(0.005, 0.2, 0.03),
        # boarded: my line has seen the land fail (I set it, my children inherit it)
        "boarded": Gene(0.0, 1.0, 0.0),
        # on the ark: ticks between my children, the sugar a parent wants, its gift to the child
        "ark_gap": Gene(1.0, 40.0, 15.0),
        "ark_ticks": Gene(0.0, 1000.0, 300.0),
        "ark_endow": Gene(0.05, 0.8, 0.4),
        # on the ark: breed only with less company than this in sight
        "band": Gene(1.0, 24.0, 10.0),
        # on the ark: how readily the old (no longer fertile) step aside
        "elder_shed": Gene(0.0, 1.0, 1.0),
        # on the ark: the old also hand over to a child, and walk to company to find one
        "elder_young": Gene(0.0, 1.0, 1.0),
        "elder_seek": Gene(0.0, 1.0, 1.0),
        # the land's clock: how fast I average what share of the land still bears sugar,
        # and from which tick I trust it
        "clock_memory": Gene(0.01, 0.2, 0.05),
        "clock_min": Gene(0.0, 300.0, 100.0),
        # the hearth: fewer than `gather` ticks before the last field dies, walk to the
        # nation's meeting place (the middle of the map), picking up food on the way (a
        # cell's sugar is worth hearth_food steps)
        "gather": Gene(0.0, 300.0, 100.0),
        "hearth_food": Gene(0.0, 4.0, 1.0),
        # gathering: join the nearest company I see first (else walk to the hearth)
        "huddle": Gene(0.0, 1.0, 1.0),
        # winter: after this many ticks without seeing any sugar, go to the hearth too
        "winter": Gene(1.0, 120.0, 40.0),
        # at the hearth: a pair has a child when one of them holds hearth_bar ticks of food,
        # each giving hearth_endow of its own; the rich share with young neighbours holding
        # under hearth_floor ticks of food
        "hearth_floor": Gene(0.0, 60.0, 20.0),
        # at the hearth: the chance per tick that a fertile creature without a couple of
        # its own hands its pocket to a neighbour who has one
        "step_aside": Gene(0.0, 1.0, 1.0),
        "hearth_bar": Gene(1.0, 100.0, 40.0),
        "hearth_endow": Gene(0.05, 0.8, 0.4),
        # on the ark: leave the band for a cell holding this many ticks of my hunger
        "forage": Gene(0.0, 10.0, 1.0),
        # rot: how fast my pocket remembers its losses, and once sugar rots, the most ticks of
        # hunger worth holding before a child (a pocket that rots is worth more as a child)
        "rot_memory": Gene(0.01, 0.5, 0.1),
        "rot_ticks": Gene(1.0, 300.0, 40.0),
        # ready for a child but no partner beside me: with this chance, walk to the nearest
        # creature I can see instead of to the best food
        "seek": Gene(0.0, 1.0, 1.0),
        # on the ark: with this much company in sight, the poor give all to a much richer
        # fertile neighbour, so fewer mouths carry the same savings
        "keep": Gene(1.0, 12.0, 3.0),
        "pool_ratio": Gene(0.0, 1.0, 0.0),
        # gleaning: pick up whatever lies on my cell, and walk to piles I see as if each
        # unit of sugar in them were worth this much growing sugar
        "glean": Gene(0.0, 1.0, 1.0),
        "pile_worth": Gene(0.0, 2.0, 1.0),
        # wayfinding: when no sugar is in sight, walk back to the nearest living field I
        # remember instead of scouting at random
        "wayfind": Gene(0.0, 1.0, 1.0),
        # the rally: on the ark, alone, with no field in sight or in mind, walk to the
        # meeting place instead of wandering; on the row of the last field I saw alive
        # (rally_row), or at the middle of the map
        "rally": Gene(0.0, 1.0, 1.0),
        "rally_row": Gene(0.0, 1.0, 1.0),
        # the last pair: on the ark with at most this many creatures in sight, a fertile
        # creature beside another fertile one does not step aside; the two have a child once
        # their pockets together hold solo_ticks of my hunger, and the richer feeds the poorer
        "solo": Gene(0.0, 8.0, 2.0),
        "solo_ticks": Gene(0.0, 1000.0, 150.0),
        "solo_share": Gene(0.0, 1.0, 1.0),
        # the black sky: after sky_ticks ticks in a row with no sugar anywhere in sight while
        # something eats my pocket, the land is gone for good; then I give my all to a better
        # keeper beside me (see below), unless we are the last pair
        "sky_ticks": Gene(1.0, 100.0, 3.0),
        "sky_age": Gene(0.0, 100.0, 45.0),
        # ... and alone under the black sky, walk to the nearest creature I see
        "sky_seek": Gene(0.0, 1.0, 1.0),
        # the keepers: under the black sky I hand my all to a neighbour (aged at most sky_age)
        # who is the better keeper: a year younger is worth as much as sky_wealth times the
        # log of the ticks of food it holds
        "sky_wealth": Gene(0.0, 40.0, 5.0),
        # the relay: on the ark the sugar wanted before a child falls as my fertile years run
        # out (times the share of them left, to this power), so the band never ages out
        "ark_urgency": Gene(0.0, 3.0, 1.0),
        # the dodge: bitten by a swarm while holding at least dodge_min ticks of my hunger, I
        # leave by the nearest way out I see (preferring the side where the land is growing
        # back, where the swarm has been, over full fields it is heading for), going up to
        # dodge_gap cells past its edge; with no way out in sight, straight on as far as I see
        "dodge": Gene(0.0, 1.0, 1.0),
        "dodge_min": Gene(0.0, 100.0, 30.0),
        "dodge_gap": Gene(0.0, 6.0, 1.0),
        "dodge_back": Gene(0.0, 4.0, 1.0),
    }

    @staticmethod
    def social(me, view):
        Mind._bite(me, view)
        act = Mind._social(me, view)
        # Gleaning: sugar lying on my own cell is nobody's, so it is mine to pick up.
        if view.piles[0] > 0 and me.genome["glean"] > 0.5:
            if act is None:
                act = Act()
            act.pick = view.piles[0]
        # what my own acts move in or out of my pocket this tick, so that the bite I measure
        # next tick is only what was eaten
        out = 0.0
        if act is not None:
            if act.give is not None:
                out += act.amount
            if act.mate is not None:
                out += act.endow
            out += act.drop - min(act.pick, view.piles[0])
        me.memory["out"] = out
        return act

    @staticmethod
    def _bite(me, view):
        """How much of my pocket was eaten where I stood last tick (0 when nothing was)."""
        mem = me.memory
        exp = mem.pop("bexp", None)
        bit = 0.0
        if exp is not None and exp > 5.0:
            bit = max(0.0, 1.0 - view.sugar / exp)
            if bit > 0.2:
                bit = 0.0   # a gift or a child I could not foresee, not a bite
        dark = bit > 0.005 and all(c[2] <= 0 for c in view.cells)
        mem["dark"] = mem.get("dark", 0) + 1 if dark else 0
        mem["bitten"] = bit > SWARM

    @staticmethod
    def _social(me, view):
        g, mem = me.genome, me.memory
        kids = mem.get("kids")
        if kids is None:
            kids = mem["kids"] = []
        for n in view.neighbours.values():
            if view.id in n.parents and n.id not in kids:
                kids.append(n.id)
                if len(kids) > 6:
                    del kids[0]

        exp = mem.pop("exp", None)
        if exp is not None and exp > 5.0:
            lost = max(0.0, min(0.1, 1.0 - view.sugar / exp))
            r = mem.get("rot", lost)
            mem["rot"] = r + g["rot_memory"] * (lost - r)

        food = _best_income(view)
        ema = mem.get("food", food)
        ema += g["famine_memory"] * (food - ema)
        mem["food"] = ema
        famine = ema < g["famine_ratio"] * view.hunger
        mem["famine"] = famine
        land = sum(c[2] for c in view.cells) / len(view.cells)
        slow = mem.get("slow", land)
        slow += g["ark_memory"] * (land - slow)
        mem["slow"] = slow
        Mind._clock(me, view)
        ark = (g["boarded"] > 0.5 or (view.hunger > view.metabolism and view.dice < g["hunger_board"])
               or (view.age >= 10 and slow < g["ark_ratio"] * view.metabolism))
        if ark:
            g["boarded"] = 1.0
        mem["ark"] = ark

        act = Act()
        # Will: the creature I have met that should outlive everyone else I know.
        heir = mem.get("heir")
        left = -1e9 if heir is None else heir[1] - (view.tick - heir[2])
        for n in view.neighbours.values():
            if n.metabolism <= view.metabolism and 80 - n.age > left + g["heir_margin"]:
                heir, left = (n.id, 80 - n.age, view.tick), 80 - n.age
        if heir is not None:
            mem["heir"] = heir
            if view.will != heir[0]:
                act.will = heir[0]

        # Doomed: starving this tick, or at the end of life. Hand everything over.
        doomed = (view.sugar + food < view.hunger
                  or view.age + g["handover_lead"] >= view.max_age)
        if doomed and view.neighbours and view.sugar > 0:
            act.give, act.amount = _heir_pick(view, kids), view.sugar
            act.signal = 0.0
            return act

        if mem["dark"] >= g["sky_ticks"]:
            pool = Mind._black_sky(me, view, act)
            if pool is not None:
                return pool

        bare = mem.get("bare", 0) + 1 if land <= 0 else 0
        mem["bare"] = bare
        # Only once my pocket rots: unspoilt savings last on their own, without a hearth.
        gather = (mem.get("rot", 0.0) > 0.002
                  and (Mind._late(me, "gather") or bare >= g["winter"]))
        mem["gather"] = gather
        if gather:
            return Mind._at_hearth(me, view, act)
        if ark:
            return Mind._ark(me, view, act, kids)

        # Famine with rising hunger: the poor give everything to a neighbour that can outlast them.
        if (famine and view.hunger > view.metabolism and view.neighbours
                and view.sugar < g["sacrifice_ticks"] * view.hunger):
            mine = view.sugar / view.hunger
            best, best_key = None, None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None:
                    continue
                theirs = n.sugar / (view.hunger - view.metabolism + n.metabolism)
                if theirs > mine and 80 - n.age > mine and n.metabolism <= view.metabolism:
                    key = (n.fertile, -n.metabolism, theirs)
                    if best_key is None or key > best_key:
                        best, best_key = d, key
            if best is not None:
                act.give, act.amount = best, view.sugar
                act.signal = 0.0
                return act

        reserve = (g["reserve_ticks"] * view.hunger + g["reserve_base"])
        if famine:
            reserve *= g["famine_reserve"]
        if mem.get("rot", 0.0) > 0.002:
            reserve = min(reserve, g["rot_ticks"] * view.hunger)
        left = max(0.0, min(1.0, (50 - view.age) / 38.0))
        reserve *= left ** g["urgency"]
        seen = len(view.cells) - 1
        crowd = sum(1 for c in view.cells[1:] if c[3]) / seen if seen else 0.0
        ready = (view.fertile and view.sugar >= reserve and mem.get("born", 0) < g["max_kids"]
                 and (crowd <= g["crowd"] or (mem.get("born", 0) == 0 and view.age > 40)))
        limit = min(view.metabolism, 1) + g["mate_met"] - 1.0
        if ready:
            cands = []
            for d in ORDER:
                n = view.neighbours.get(d)
                if (n is not None and n.fertile and n.signal >= 0.5
                        and n.sugar >= g["partner_ticks"] * view.hunger
                        and n.metabolism <= limit + 1e-9):
                    cands.append((-n.metabolism, n.id, d))
            if cands:
                cands.sort()
                act.mate = cands[-1][2]
                act.endow = view.sugar * g["endow"]
                mem["pend"] = (view.sugar, act.endow)
        act.signal = 1.0 if ready else 0.0
        mem["seek"] = ready and act.mate is None and view.dice < g["seek"]

        # Kin support: help a starving relative when I am well above my reserve.
        if act.mate is None and view.sugar > g["kin_rich"] * reserve:
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is not None and n.sugar < view.hunger * 2 and _kin(view.id, view.parents, n):
                    act.give, act.amount = d, view.sugar * g["kin_share"]
                    break
        return act

    @staticmethod
    def _black_sky(me, view, act):
        """The sky is black: nothing will grow again and every pocket is being eaten. With
        company around, I give my all to the neighbour who makes the better keeper: young
        enough to count for long, and with savings to live on. Sugar flows one step a tick
        toward the youngest of each band, so the nation's last sugar sits in the pockets
        that will still count longest. The last pair keeps itself."""
        g = me.genome
        company = sum(1 for c in view.cells[1:] if c[3])
        if company <= g["solo"] or view.sugar <= 0:
            return None
        w = g["sky_wealth"]

        def worth(age, sugar, hunger):
            return -age + w * math.log(1.0 + max(0.0, sugar) / max(hunger, 1e-9))

        mine = worth(view.age, view.sugar, view.hunger)
        extra = view.hunger - view.metabolism
        best, best_key = None, None
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is None or n.age > g["sky_age"]:
                continue
            theirs = worth(n.age, n.sugar, n.metabolism + extra)
            if theirs < mine or (theirs == mine and n.id < view.id):
                continue
            key = (theirs, n.id)
            if best_key is None or key > best_key:
                best, best_key = d, key
        if best is None:
            return None
        act.give, act.amount = best, view.sugar
        act.signal = 0.0
        return act

    @staticmethod
    def _at_hearth(me, view, act):
        """The land is dying and the nation gathers. The old give their pockets to the
        youngest beside them; the fertile have children while they can, the rich one of a
        pair paying for both; the rich keep the poor young beside them alive."""
        g, mem = me.genome, me.memory
        if not view.fertile and view.age > 12:
            best, best_key = None, None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None or n.age >= view.age:
                    continue
                key = (n.fertile, -n.metabolism, -n.age, n.id)
                if best_key is None or key > best_key:
                    best, best_key = d, key
            if best is not None and view.sugar > 0:
                act.give, act.amount = best, view.sugar
                act.signal = 0.0
                return act
        # Pairs: every fertile creature names its youngest fertile neighbour in its signal.
        # Two who name each other are a couple; the others hand their pockets to a couple
        # and step aside, so the hearth's sugar feeds as few mouths as can still have
        # children.
        mine = Mind._code(view.id)
        partner, pkey = None, None
        couple = False
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is None:
                continue
            if view.fertile and n.fertile:
                key = (-n.age, n.id)
                if pkey is None or key > pkey:
                    partner, pkey = d, key
        if partner is not None:
            couple = abs(view.neighbours[partner].signal - mine) < 1e-6
        if view.fertile and not couple and view.dice < g["step_aside"]:
            best, best_key = None, None
            for d in ORDER:
                n = view.neighbours.get(d)
                if n is None or not n.fertile or n.signal >= 1.0 or n.signal <= 0.5:
                    continue
                key = (-n.age, n.sugar, n.id)
                if best_key is None or key > best_key:
                    best, best_key = d, key
            if best is not None and view.sugar > 0:
                act.give, act.amount = best, view.sugar
                act.signal = 0.0
                return act
        bar = g["hearth_bar"] * view.hunger
        ready = view.fertile and view.tick - mem.get("last", -99) >= g["ark_gap"]
        if ready and partner is not None:
            n = view.neighbours[partner]
            if max(n.sugar, view.sugar) >= bar:
                act.mate = partner
                act.endow = view.sugar * g["hearth_endow"]
                mem["pend"] = (view.sugar, act.endow)
        if partner is not None:
            act.signal = Mind._code(view.neighbours[partner].id)
            # a couple shares: the richer keeps the poorer fed
            n = view.neighbours[partner]
            if act.mate is None and view.sugar > n.sugar + 2 * view.hunger:
                act.give, act.amount = partner, (view.sugar - n.sugar) / 2
        else:
            act.signal = 1.0 if ready else 0.0
            if view.sugar > 2 * bar:
                for d in ORDER:
                    n = view.neighbours.get(d)
                    if n is not None and n.age < 12 and n.sugar < g["hearth_floor"] * view.hunger:
                        act.give, act.amount = d, view.sugar * g["kin_share"]
                        break
        return act

    @staticmethod
    def _code(cid):
        """A creature's id as a signal strictly between 0.5 and 1."""
        return 0.5 + ((cid % 499) + 1) / 1000.0

    @staticmethod
    def _hearth(me, view, row=None):
        """A step toward the hearth, taking food on the way."""
        g = me.genome
        size = view.size
        hx = hy = size // 2
        if row is not None:
            hy = row
        half = size / 2.0
        w = g["hearth_food"]

        def far(dx, dy):
            ex = (hx - view.x - dx + half) % size - half
            ey = (hy - view.y - dy + half) % size - half
            return abs(ex) + abs(ey)

        best, best_key = None, far(0, 0) - w * view.cells[0][2]
        for dx, dy, s, occ in view.cells[1:]:
            if occ:
                continue
            key = far(dx, dy) - w * s
            if key < best_key - 1e-9:
                best, best_key = (dx, dy), key
        return best

    @staticmethod
    def _ark(me, view, act, kids):
        g, mem = me.genome, me.memory
        company = sum(1 for c in view.cells[1:] if c[3])
        if view.fertile and company <= g["solo"]:
            pair = Mind._last_pair(me, view, act)
            if pair is not None:
                return pair
        # Step aside: the old, or a heavier eater next to a lighter one, give all to a
        # fertile neighbour and stop eating into the band's savings.
        old = not view.fertile and view.age > 12 and view.dice < g["elder_shed"]
        best, best_key = None, None
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is None:
                continue
            if not n.fertile:
                # the old may also hand over to a child who will be fertile soon
                if old and n.age <= 50 and g["elder_young"] > 0.5:
                    key = (-1, -n.metabolism, 0, -n.age, n.id)
                    if best_key is None or key > best_key:
                        best, best_key = d, key
                continue
            poorer = (company >= g["keep"] and view.sugar < g["pool_ratio"] * n.sugar
                      and n.metabolism <= view.metabolism)
            if old or poorer or n.metabolism < view.metabolism:
                key = (0, -n.metabolism, _kin(view.id, view.parents, n), -n.age, n.id)
                if best_key is None or key > best_key:
                    best, best_key = d, key
        if best is not None and view.sugar > 0:
            act.give, act.amount = best, view.sugar
            act.signal = 0.0
            return act
        if old and view.age > 50:
            mem["home"] = view.dice < g["elder_seek"]
        ready = (view.fertile and view.tick - mem.get("last", -99) >= g["ark_gap"]
                 and company < g["band"]
                 and view.sugar >= Mind._bar(me, view))
        if ready:
            cands = []
            for d in ORDER:
                n = view.neighbours.get(d)
                if (n is not None and n.fertile and n.signal >= 0.5
                        and n.metabolism <= view.metabolism):
                    cands.append((-n.metabolism, n.sugar, n.id, d))
            if cands:
                cands.sort()
                act.mate = cands[-1][3]
                act.endow = view.sugar * g["ark_endow"]
                mem["pend"] = (view.sugar, act.endow)
        act.signal = 1.0 if ready else 0.0
        mem["seek"] = ready and act.mate is None and view.dice < g["seek"]
        return act

    @staticmethod
    def _last_pair(me, view, act):
        """On the ark with one fertile creature beside me and nobody else in sight: we may
        be the last two who can still have children. Neither steps aside (one alone can have
        none); we have a child as soon as the two pockets together hold solo_ticks of my
        hunger, and the richer keeps the poorer fed."""
        g, mem = me.genome, me.memory
        partner, pkey = None, None
        for d in ORDER:
            n = view.neighbours.get(d)
            if n is None or not n.fertile:
                continue
            key = (-n.metabolism, n.sugar, n.id)
            if pkey is None or key > pkey:
                partner, pkey = d, key
        if partner is None:
            return None
        n = view.neighbours[partner]
        ready = (view.tick - mem.get("last", -99) >= g["ark_gap"]
                 and (view.sugar + n.sugar >= g["solo_ticks"] * view.hunger
                      or view.sugar >= Mind._bar(me, view)))
        if ready and n.signal >= 0.5:
            act.mate = partner
            act.endow = view.sugar * g["ark_endow"]
            mem["pend"] = (view.sugar, act.endow)
        elif view.sugar > n.sugar + 2 * view.hunger and g["solo_share"] > 0.5:
            act.give, act.amount = partner, (view.sugar - n.sugar) / 2
        act.signal = 1.0 if ready else 0.0
        return act

    @staticmethod
    def _clock(me, view):
        """Read the land's clock: the share of the cells I see that still bear sugar.

        When the fields die one by one, that share falls in a straight line from the start
        to the day the last field dies, so (tick, share) averaged over my life tells me
        roughly how many ticks the land has left. None while the land does not dry."""
        g, mem = me.genome, me.memory
        live = sum(1 for c in view.cells if c[2] > 0) / len(view.cells)
        a = g["clock_memory"]
        f = mem.get("cf")
        if f is None:
            f, t = live, float(view.tick)
        else:
            t = mem["ct"]
            f += a * (live - f)
            t += a * (view.tick - t)
        mem["cf"], mem["ct"] = f, t
        if t < g["clock_min"] or f > 0.97:
            mem["left"] = None
            return
        mem["left"] = max(0.0, t / (1.0 - f) - view.tick)

    @staticmethod
    def _late(me, gene):
        """Fewer ticks left on the land's clock than this gene says."""
        left = me.memory.get("left")
        return left is not None and left < me.genome[gene]

    @staticmethod
    def _bar(me, view):
        """Sugar I want before a child on the ark; less once I see my pocket rot, and less
        as my fertile years run out."""
        bar = me.genome["ark_ticks"] * view.hunger
        if me.memory.get("rot", 0.0) > 0.002:
            bar = min(bar, me.genome["rot_ticks"] * view.hunger)
        left = max(0.0, min(1.0, (50 - view.age) / 38.0))
        return bar * left ** me.genome["ark_urgency"]

    @staticmethod
    def _to_company(view, any_company=False):
        """A free cell right next to the nearest creature I see (None if I see nobody
        beyond my neighbours, or have neighbours already, unless I want other company)."""
        if view.neighbours and not any_company:
            return None
        free = {(dx, dy): s for dx, dy, s, occ in view.cells[1:] if not occ}
        best, best_key = None, None
        for dx, dy, _, occ in view.cells[1:]:
            if not occ:
                continue
            sx = (dx > 0) - (dx < 0)
            sy = (dy > 0) - (dy < 0)
            tgt = (dx - sx, dy - sy)
            if tgt in free:
                key = (-(abs(dx) + abs(dy)), free[tgt])
                if best_key is None or key > best_key:
                    best, best_key = tgt, key
        return best

    @staticmethod
    def move(me, view):
        w = me.genome["pile_worth"]
        seen = view
        if w > 0 and any(view.piles):
            # a pile I can walk onto is food too, worth pile_worth of what grows there
            view = View(view.tick, view.x, view.y, view.sugar, view.age, view.vision,
                        view.metabolism, view.hunger, view.max_age, view.fertile, view.signal,
                        tuple((dx, dy, s + w * p, occ) for (dx, dy, s, occ), p in zip(view.cells, view.piles)),
                        view.neighbours, view.dice, view.id, view.parents, view.will, view.piles)
        if me.genome["wayfind"] > 0.5:
            Mind._remember(me, seen)
        step = Mind._step(me, view, seen)
        cell = (0, 0) if step is None else tuple(step)
        got = next((c[2] for c in seen.cells if (c[0], c[1]) == cell), 0.0)
        me.memory["exp"] = view.sugar + got - view.hunger
        me.memory["bexp"] = view.sugar - me.memory.pop("out", 0.0) + got - view.hunger
        return step

    @staticmethod
    def _dodge(me, view):
        """Bitten by a swarm (and the sky not yet black): a step out from under it, or None
        to move as usual. (0, 0) means stay."""
        g, mem = me.genome, me.memory
        if (not mem.get("bitten") or g["dodge"] < 0.5 or mem.get("dark", 0) >= g["sky_ticks"]
                or view.sugar < g["dodge_min"] * view.hunger):
            return None
        lines = {}
        for dx, dy, s, occ in view.cells[1:]:
            k = abs(dx) + abs(dy)
            d = (dx and (1 if dx > 0 else -1), dy and (1 if dy > 0 else -1))
            lines.setdefault(d, []).append((k, s, occ, (dx, dy)))
        best, best_key = None, None
        for cells in lines.values():
            cells.sort()
            edge = next(((k, s) for k, s, _, _ in cells if s > 0), None)
            if edge is None:
                continue
            tgt = None
            for k, s, occ, cell in cells:
                if k < edge[0]:
                    continue
                if s <= 0 or k > edge[0] + g["dodge_gap"]:
                    break
                if not occ:
                    tgt = cell
            if tgt is None:
                continue
            key = edge[0] + g["dodge_back"] * edge[1] / max(view.hunger, 1)
            if best_key is None or key < best_key:
                best, best_key = tgt, key
        if best is not None:
            mem.pop("flee", None)
            return best
        # no way out in sight: straight on, as far as I can see
        flee = mem.get("flee")
        if flee is None:
            flee = mem["flee"] = ORDER[int(view.dice * 4) % 4]
        sx, sy = dict(STEP)[flee]
        for k in range(view.vision, 0, -1):
            for dx, dy, _, occ in view.cells[1:]:
                if dx == sx * k and dy == sy * k and not occ:
                    return (dx, dy)
        mem.pop("flee", None)
        return (0, 0)

    @staticmethod
    def _remember(me, view):
        """Update my map: a free cell with sugar is a living field; a free cell without any
        has dried for good (a living field grows back by the next look)."""
        size = view.size
        known = me.memory.get("known")
        if known is None:
            known = me.memory["known"] = {}
        for dx, dy, s, occ in view.cells:
            if occ and (dx or dy):
                continue
            key = ((view.x + dx) % size, (view.y + dy) % size)
            known.pop(key, None)
            if s > 0:
                known[key] = view.tick
                me.memory["lastrow"] = key[1]
        while len(known) > KNOWN:
            del known[next(iter(known))]

    @staticmethod
    def _homing(me, view):
        """A step toward the nearest field I remember (None if I remember none)."""
        known = me.memory.get("known")
        if not known:
            return None
        size = view.size

        def dist(x, y, k):
            ex = abs(k[0] - x) % size
            ey = abs(k[1] - y) % size
            return min(ex, size - ex) + min(ey, size - ey)

        tgt, td = None, None
        for k in known:
            d = dist(view.x, view.y, k)
            if d > 0 and (td is None or d < td):
                tgt, td = k, d
        if tgt is None:
            return None
        best, bd = None, td
        for dx, dy, _, occ in view.cells[1:]:
            if occ:
                continue
            d = dist(view.x + dx, view.y + dy, tgt)
            if d < bd:
                best, bd = (dx, dy), d
        return best

    @staticmethod
    def _step(me, view, seen):
        g, mem = me.genome, me.memory
        home = mem.pop("home", False)
        if mem.pop("seek", False) or home:
            to = Mind._to_company(view, home)
            if to is not None:
                return to
        pend = mem.pop("pend", None)
        if pend is not None and view.sugar <= pend[0] - 0.5 * pend[1]:
            mem["born"] = mem.get("born", 0) + 1
            if mem.get("ark") or mem.get("gather"):
                mem["last"] = view.tick
        dodge = Mind._dodge(me, seen)
        if dodge is not None:
            return None if dodge == (0, 0) else dodge
        mem.pop("flee", None)
        if (mem.get("dark", 0) >= g["sky_ticks"] and g["sky_seek"] > 0.5
                and not view.neighbours):
            to = Mind._to_company(view)
            if to is not None:
                return to
        if mem.get("gather"):
            if g["huddle"] > 0.5:
                if view.neighbours:
                    return None
                to = Mind._to_company(view)
                if to is not None:
                    return to
            return Mind._hearth(me, view)
        here = view.cells[0][2]
        best, best_s, best_d = (0, 0), here, 0
        for dx, dy, s, occ in view.cells[1:]:
            if occ:
                continue
            d = abs(dx) + abs(dy)
            if s > best_s or (s == best_s and s > 0 and d < best_d):
                best, best_s, best_d = (dx, dy), s, d
        ark = mem.get("ark")
        if ark and view.neighbours and best_s < g["forage"] * view.hunger:
            return None  # stay with the band unless a real meal is in sight
        if best != (0, 0) or here > 0:
            mem.pop("head", None)
            return best
        # Nothing in sight. In famine, stay with company or walk to the nearest creature.
        if (ark or mem.get("famine")) and view.neighbours:
            return None
        if ark or mem.get("famine"):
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
        if g["wayfind"] > 0.5:
            to = Mind._homing(me, view)
            if to is not None:
                return to
        if ark and g["rally"] > 0.5:
            row = mem.get("lastrow") if g["rally_row"] > 0.5 else None
            return Mind._hearth(me, view, row)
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

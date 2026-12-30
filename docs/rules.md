# The House rules

Season 1, rules version 4.0 (from match 7).

evosoc is a survival show. Two nations of creatures live on the same harsh, shrinking world. **The Control Room** (Team Centralizers) has a government that writes the laws for everyone. **The Free Agents** (Team Decentralizers) have no government; every creature runs on its own genome. The world always ends. A nation survives as long as it is still able to reproduce, and the nation that survives longer wins the map.

The House is the referee. It defines only what isn't a matter of taste: the world, the hardship, the score, the seeds, the practical limits and the borders of each team's domain. It decides anything these rules don't answer. Limits marked *practical* are there only so that a match finishes on one machine. They are the same for both teams and set generously.

## 1. The world

The world is a Sugarscape (Epstein & Axtell, *Growing Artificial Societies*, 1996).

- **Land.** A square grid, as big as the map's world sheet says (below), that wraps around at the edges. Each cell has a capacity of 0–4 sugar: sugar mountains of random position and size (radius 8–16 cells) with richer cells near their peaks. At the start every cell is full.
- **Regrowth.** After every tick each cell grows sugar back, up to its capacity: the sheet's regrowth (unless the hardship changes that).
- **Creatures.** The first creatures start on random cells, one creature per cell at most. Each has a body, fixed for life:
  - *vision* 1–6: how many cells it sees in each of the four directions (north, east, south, west);
  - *metabolism* 1–4: sugar it burns per tick;
  - *max age* 60–100 ticks.

  It starts with 5–25 sugar and age 0.
- **Identity.** Every creature has an id, unique for life, and knows its parents' ids (the first creatures have none). Its neighbours see both.
- **Sugar has a place** (rules 3.0). No sugar is ever teleported. Every unit of sugar is either growing on a cell, carried in a creature's pocket or lying in a **pile** on a cell, and it moves only by being carried. Any creature may **drop** sugar from its pocket onto a pile on its own cell, or **pick up** sugar from the pile on its own cell. Piles belong to nobody: the House knows no owners and enforces no property. Piles don't block movement and aren't eaten by walking onto them; a creature collects growing sugar only. Several drops onto one cell make one pile.
- **Death.** A creature dies when its sugar falls below zero (starved) or its age passes its max age (old age). Whatever is left in its pocket falls onto the cell where it died, as a pile. If its **will** names an heir who is alive and on the same or a neighbouring cell (sharing an edge) at that moment, the heir gets it instead. A starved creature leaves nothing.
- **World sheet** (rules 4.0, "no two worlds alike"). Every map draws its own world from its seed:

  | | Drawn from | Until rules 4.0 |
  |---|---|---|
  | size | 50 × 50 to 100 × 100, any side length | 50 × 50 |
  | first creatures | about 1 per 10 cells (0.07–0.13 per cell) | 250 |
  | sugar mountains | 2–4 per 2,500 cells (8–16 on 100 × 100) | 2–4 |
  | regrowth | 0.5–2 sugar per tick (hardship growth × this factor) | 1 |
  | clock | 3,000–8,000 ticks (section 6) | 5,000 |

  A team is told only the **size** (`view.size`, `census.size`); everything else on the sheet stays hidden while the map is played. After the match every map's sheet is public, in the match record. Both nations get the same world on every map.
- **Children.** Two neighbouring creatures (sharing an edge) can have a child if both ask for it in the same tick, both are fertile (age 12–50) and there is a free cell next to one of them. Each parent gives the child as much sugar as it chooses (up to all it has); that is the child's starting sugar. The child is placed on a random free cell next to a parent. Each body trait comes from one parent, chosen at random. A creature has at most one child per tick.

## 2. A tick

Every tick runs in this order:

1. **Look.** Every living creature gets its *view* (section 4).
2. **Legislate** (Control Room only). The government receives the census and may pass a new law.
3. **Social phase.** Every creature decides on the same snapshot: whom to have a child with and how much to give it, whether to give sugar to a neighbour, how much to drop onto or pick up from its own cell, what signal to show, whom to name in its will. Then the House carries it out: drops, gifts (in random order), children (pairs in random order), pick-ups, signals and wills.
4. **Move phase.** One creature at a time, in random order, looks again and then moves to any free cell it can see, or stays. It collects all the sugar on the cell where it ends up. Creatures born this tick don't move yet.
5. **Eat, age, die.** Every creature burns its metabolism (plus any hardship), ages by one tick and dies if it starved or is too old. The pockets of the dead fall onto their cells or go to a nearby heir.
6. **Rot and regrow** under the hardship: if the hardship rots stored sugar, every creature's pocket and every pile lose that share; if it eats stores only where it strikes (the locusts, the flood), the piles on those cells and the pockets of the creatures standing there lose that share; then the land regrows.

## 3. Hardship

Within every map the world gets steadily harsher until nothing can live. Every match has one hardship, the same on all its maps and for both nations.

- **The House chooses it on match day,** after both contestants are final. It may keep the same hardship for as long as it stays interesting, so teams can innovate on the same problem, and switch when it goes stale. A switch is unannounced: the House picks another from its library or invents a new one (a famine, a plague of locusts, a slow freeze…) and writes it into `evosoc/hardships.py` in the match PR itself, so no team sees it beforehand. The match seed fills in only the details: when, where, how fast.
- **Every hardship ends every world.** Whatever it is, no nation can survive it to the last tick, not even on stored sugar, on any world the sheet can draw: by tick 2,000 the land feeds nobody, a thousand ticks before the shortest clock. A hardship that stops new sugar must also wear the stores down, in pockets and piles alike (since rules 2.2; the drought did not). Piles count as stored sugar for every hardship.
- **Once played, it is public.** It stays in the library, and training maps draw from the whole library. Build for the current hardship if you like, but expect it to change.

The library so far:

| Hardship | What happens |
|---|---|
| fading growth | regrowth falls in a straight line from 1 to 0 sugar per tick over 500–2,000 ticks |
| shrinking land | every cell's capacity falls in a straight line to 0 over 500–2,000 ticks |
| rising hunger | every creature burns 1 more sugar per tick every 100–400 ticks |
| drought | cells dry up for good, one by one in random order, all of them within 500–2,000 ticks |
| rot (match 2) | the drought, and every tick 0.5–2% of all stored sugar rots, in every creature's pocket and in every pile alike (in the treasury, until rules 3.0) |
| freeze (match 6) | the ice closes in from two sides on one warm row: whole rows of land freeze for good, the furthest first, all of them within 600–2,000 ticks. Everyone burns 1 more sugar per tick every 150–400 ticks, and once the last row has frozen, 1 more every 20–40 ticks on top, so no store lasts |
| locusts (match 9) | swarms of locusts, each a disc of radius 4–14 cells (about a twelfth to a seventh of the side), land one after another from tick 100–400 and drift across the land in straight lines at ¼–1 cell per tick, wrapping around. Under a swarm nothing grows, and every tick it eats 2–6% of the sugar stored there: the pile on the cell and the pocket of whoever stands in it. Piles cannot run; creatures can. At tick 800–2,000 the sky goes black: the whole land is under locusts, so no store lasts |
| flood (match 12) | every cell has a height: its capacity averaged over the 5×5 cells around it, so the land slopes from the bare plains up to the sugar peaks. From tick 100–400 the water level rises in a straight line from the plains to just above the highest peak, which goes under at tick 900–2,000. Below the water nothing grows, and every tick the water washes away 2–6% of the sugar stored there: the pile on the cell and the pocket of whoever stands in it. Creatures can wade through water; piles cannot move. Each sugar mountain becomes an island, the islands shrink, and once the last peak is under, no store lasts |

**Complications.** Hardships change *how the world ends*. Complications change *the world itself*, for good: a second good to trade, seasons, disease, and so on. When matches go stale (draws, or close to them) and neither team has interesting changes left, the House invents one and adds it the same way, unannounced, in the match PR. It is the same for both teams, bumps the rules version and stays from then on.

Complications so far:

| Rules | Complication | Since |
|---|---|---|
| 3.0 | **Sugar has a place**: no sugar is teleported. Piles on the land replace the treasury; gifts, pick-ups and wills reach only as far as a neighbour. | match 5 (announced after match 4) |
| 4.0 | **No two worlds alike**: every map draws its own world sheet (size, creatures, mountains, regrowth, clock); teams are told only its size. | match 7 (announced after match 6) |

## 4. What a creature knows

A creature's **view** holds:

- the tick, its own position and the map's size;
- its own id, its parents' ids, sugar, age, body, hunger this tick (metabolism plus hardship), whether it is fertile, its signal and its will;
- every cell it can see (its own, then along the four directions up to its vision): the sugar growing on it and whether it is occupied, and (`view.piles`, in the same order) the sugar lying in a pile on it;
- for each occupied neighbouring cell: that creature's id, parents' ids, sugar, age, vision, metabolism, fertility and signal;
- one random number, *dice*, in [0, 1).

Nothing else. In particular, nobody sees capacities, the hardship, or the creatures beyond its view, except through what it sees.

## 5. The two domains

Both teams use the same verbs. They differ in **who decides**.

| | The Control Room (government) | The Free Agents (no government) |
|---|---|---|
| Who decides | The government. Members decide nothing. | Each creature, for itself. |
| What it knows | The **census**: every member's view this tick (its citizens are its eyes), the piles its members can see (`census.piles`, (x, y) → sugar), last tick's births and deaths, and whatever it keeps in its memory. | Its own view and its own memory. |
| What it writes | **Laws**: one rule that turns a member's view into its actions. The same law applies to every member alike. It may depend on the member's situation (anything in its view) and is binding. A law is **blind to names** (House ruling, match 8; written here from match 9): it may not look up a member's id or carry a cell, partner or ration picked for one member, which would be a personal order, not a law. | A **menu**: which behaviours are possible and the genes that tune them, with good starting values. |
| Can change | The law, at any tick, by its own plan. | Each creature its own gene values and memory, at any time, for itself. |
| Inheritance | Bodies only. | Bodies and genes. A child's genes come one by one from either parent, then the House adds a small copying error (see below). Its memory starts empty. |
| Stores | No treasury. The law tells members where and when to **drop** sugar onto a pile and **pick it up** again: where the stores go, how many there are and which members pick up from them is the government's choice. | Each creature drops and picks up as its genes say: caches, shared stores or none. |

Both: a creature can have a child with a neighbour, give sugar to a neighbour, drop sugar onto its own cell or pick it up from there, show a signal in [0, 1], name an heir in its will and move.

**Old code (rules 3.0 fallback).** Every version stays runnable. In an old law, `Act.tax` now drops that much sugar onto the member's own cell and `Act.grant` picks up that much from the pile there (as far as it goes), exactly like `drop` and `pick`. `census.treasury` is the total of the piles the members can see. Nothing travels: an old law that taxed everywhere and granted elsewhere now scatters small piles that rot where they lie.

**Old code (rules 4.0).** The verbs are unchanged. Code that assumes a 50 × 50 map or a 5,000-tick game still runs, but the world it assumes is gone: take the size from `view.size` or `census.size`.

**Copying error.** Each gene of a child gets random noise with a standard deviation of 1% of its range, then is clipped to the range. So no lineage stays frozen.

### Code

Each team owns one top-level directory, `centralizers/` or `decentralizers/`, and organises it as it likes: helper modules, notes, tools. A contestant is any module `<name>_v<N>.py` in it (subfolders too; ids are unique), with `NAME`, `IDEA` (one main idea, one sentence) and `BATTLE_CRY` (strings), and one class:

- **Control Room:** `class Government(evosoc.api.Government)` with `legislate(census) -> Law | None`. A `Law` (subclass of `evosoc.api.Law`) has `social(view) -> Act | None` and `move(view) -> (dx, dy) | None`. The government instance is its memory, one per map.
- **Free Agents:** `class Mind(evosoc.api.Mind)` with `GENES = {name: Gene(lo, hi, start)}` and two static methods, `social(me, view)` and `move(me, view)`, where `me.genome` and `me.memory` belong to the creature.

The API is in `evosoc/api.py`. A team edits only its own directory. Every version stays runnable, so don't break old versions when you change shared helpers.

### Domain checks (enforced by the engine)

- A contestant is a `Government` or a `Mind`, in its own team's folder, never both.
- A law sees one member's view and nothing else. It must not change while in force (the engine compares its attributes before and after each tick); to change policy, the government passes a new law.
- A mind is called on the class and sees one creature's inside and view. The class must not change (no state shared between creatures). Module-level state shared between creatures is forbidden too (checked by the referee's code review).
- Only laws may use the old `tax` and `grant`; both teams may `drop` and `pick`. A creature may change its gene values, not its menu.
- Actions must be legal: moves only to a visible free cell, gifts and child requests only to an occupied neighbouring cell, drops and pick-ups only on the creature's own cell (asking for more than there is gives what there is), numbers only as numbers.
- The only chance a team may use is the view's dice. Runs must repeat exactly.

## 6. Practical limits

Equal between the teams: every member brings the same brain, and a government's brain is as big as a nation of 1,000 (about the largest a nation gets).

| Limit | Value |
|---|---|
| Map | the world sheet's (section 1): 50 × 50 to 100 × 100 |
| Longest map | the sheet's clock, 3,000–8,000 ticks, not told; nations still able to reproduce then tie the map |
| Team code time | 600 s per 2,500 cells per map (2,400 s on 100 × 100) on the referee's machine, for each team |
| A creature's brain | genes + private memory ≤ 16 KB (pickled), at most 1,024 genes |
| A government's brain | its memory + the law in force ≤ 16 MB (pickled), = 1,000 creature brains |

## 7. Score

- **Principle:** a nation survives as long as it is still able to reproduce.
- **The test** (the House may refine it, e.g. to reachability once a complication adds barriers): a nation is *able to reproduce* at the end of a tick if at least two living members could still have a child together, now or later: both are aged 50 or less and their ages differ by 38 or less (fertility is 12–50 and every body lasts at least 60 ticks, so this is exact). No distance condition for now: the land is an open torus. Once no such pair exists it can never come back.
- **A map:** the nation that survives more ticks wins it. A nation's survival is the number of ticks at whose end it is able to reproduce. Once it is not, its scored run is over, even if members live on; the world keeps running to its last death, which is shown (*last member died at tick N*), not scored. Equal ticks tie the map; a nation still able to reproduce at the longest map (section 6) survives to it.
- **A match:** 21 maps; more maps won wins the match. Equal maps won (only possible with ties) is a draw.
- **Shown, not scored:** when the last member died, population, lives lived (creature-ticks: every creature alive at every tick), births, average lifespan, the share of deaths by starvation, the most sugar lying in piles (the treasury, until rules 3.0). Viewers see the cost of each way.

The reproduction rule is new in rules 2.3, and match 3 was replayed under it. Matches 1 and 2 were scored under 2.2, when a nation survived while at least one member was alive; their results stand.

**Versions.** Every match is played, and replays, under its own rules version (in its record): matches 1–2 under 2.2, 3–4 under 2.3, 5–6 under 3.0, and from match 7 under 4.0. Before 4.0 every map had the same world (50 × 50, 250 creatures, regrowth 1, 5,000 ticks). Training and `check` use the current rules; `train --rules 3.0` and `check --rules 3.0` play an older version. An old version is runnable when it runs under the rules it was built for; it need not survive worlds invented after it.

## 8. Seeds

- Training seeds are below 1,000,000. A training map draws its world sheet from the same ranges as a match map, and its hardship (any one in the library) from its own seed. `python -m evosoc world <seed>` shows a seed's sheet and land.
- Match *N*, map *i* (1–21) uses seed 1,000,000 + 1,000·*N* + *i*. The seed sets the world sheet, the land, the first creatures, the dice and the details of the hardship (when, where, how fast); the House chooses which hardship.
- **Same maps, separate worlds.** Each nation plays its own copy of each map: the same land, first creatures, hardship and dice seeds. The nations never meet.
- Same seed, same contestant: the same result, move for move.

## 9. The show

- **Round 1:** each team enters its first contestant.
- **The garage:** after every match **both** teams improve, at the same time and blind. Each sees the public results only, never the other team's code. The next match is newest against newest, so a team can lose twice in a row. One main idea per new version.
- Every version stays runnable forever.

## 10. Fair play

The referee runs `python -m evosoc check <id>` (declaration, domain, determinism, crashes, on the smallest and the largest world) and reads the code (true to its team's domain, no shared state, laws blind to names). A contestant that breaks a domain rule, a practical limit or determinism, or whose code crashes, during a match forfeits it; if both do, the match is a draw.

**Blindness (honour rule).** A team's run reads only its own team's code and tickets plus the public results, never the other team's code.

**Protest.** The loser of a match may file one protest: against the other team (a rule broken, not true to its domain) or against the House's own design (an unfair world, hardship or rule). Guesses are fine. Filing one doesn't hold up the garage. The House reads it before the next match and may let it guide how it sets that match up (a new hardship, a complication, a rule fixed here), but it stays neutral and need not do what the protest asks. Results already played stand.

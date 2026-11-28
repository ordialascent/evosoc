# Round 0: the Baseline

Baseline v2 (`evosoc/contestants/baseline/baseline_v2.py`) is the textbook genetic algorithm for a nation of 1,000 members, with the settings that won a seeded search on training maps. It is frozen, belongs to no team, runs alongside every match as the yardstick, and is the common ancestor of both teams' first contestants. With it the season-1 toolbox is frozen (rules §1, Rules 1.2).

Round 0 was first played for a tribe of 30 (Rules 1.1, Baseline v1, below). Before any match, the arena grew to 1,000 members (`docs/scaling.md`), so Round 0 was rerun.

Rerun: `python -m evosoc tune --plan 2` (code `evosoc/tuning.py`, record `data/tuning/baseline_v2.json`, 84 min on 4 cores; resumable from `data/runs/tuning_v2/`, which holds every finished run, so a rerun from it takes seconds).

## Frozen settings

| Setting | v1 (tribe) | **v2 (nation)** |
|---|---|---|
| Population (rules) | 30 | **1,000** |
| Crossover (toolbox) | edge recombination | **edge recombination** |
| Mutation (toolbox) | stretch reversal | stretch reversal |
| Kept unchanged per generation | 2 | **2** |
| Contest size (mother, father) | 7 | **7** |
| Children made by crossover | 100% | **100%** |
| Children with a reversed stretch | 100% | **10%** |

The nation's toolbox does the same as the tribe's, a whole generation at a time (`edge_crossover_many`, `inversion_mutation_many`). Baseline v2 takes about 3 s (Sprint), 28 s (Marathon) and 63 s (Big Country) per map on one core; a full match is estimated at about 40 minutes on 4 cores (when both contestants are about as fast).

## Method

Same as the first Round 0, with the population fixed by the rules and the season's toolbox:

- Space: kept {0, 2, 10, 50, 100} × contest {2, 3, 5, 7, 10} × crossover rate {0.5, 0.7, 0.9, 1.0} × mutation rate {0.1, 0.3, 0.6, 1.0}.
- Screen: v1's rules at 1,000 members (the reference) plus 31 distinct random draws (search seed 2026), each on training maps 0–5 of every Rules 1.2 event (18 runs per setting).
- Final: the best 4 of the screen plus the reference on fresh training maps 100–119 of every event (60 runs per setting).
- Score: mean gap to the yardstick (%), averaged over the three events with equal weight. Lower is better. No match seed was used.

## Final (training maps 100–119)

Mean gap to the yardstick, %.

| Setting | Sprint | Marathon | Big Country | Score |
|---|---|---|---|---|
| **kept 2, contest 7, cross 1.0, mutate 0.1** | **+5.75** | **−1.63** | **+3.20** | **+2.44** |
| kept 100, contest 7, cross 0.9, mutate 0.6 | +10.80 | +0.73 | +3.72 | +5.08 |
| kept 100, contest 5, cross 1.0, mutate 0.3 | +12.35 | −0.06 | +3.60 | +5.30 |
| kept 50, contest 5, cross 1.0, mutate 0.3 | +17.23 | −0.90 | +4.26 | +6.86 |
| v1's rules: kept 2, contest 7, cross 1.0, mutate 1.0 | +64.65 | −0.43 | +27.29 | +30.50 |

v2 against v1's rules at 1,000 members, maps won (sign test): Sprint 20–0 (p < 0.001), Marathon 14–6 (p = 0.12, a draw), Big Country 20–0 (p < 0.001).

## Screen (training maps 0–5)

Median score of the screened settings that share a value (count in brackets):

| Factor | Values |
|---|---|
| Kept unchanged | 0: +28.1 (6) · 2: +16.4 (6) · 10: +8.2 (6) · 50: +8.2 (7) · 100: +9.3 (7) |
| Contest size | 2: +71.2 (3) · 3: +36.4 (6) · 5: +8.9 (12) · 7: +7.9 (8) · 10: +7.2 (3) |
| Crossover rate | 0.5: +10.3 (10) · 0.7: +10.4 (5) · 0.9: +10.2 (9) · 1.0: +13.5 (8) |
| Mutation rate | 0.1: +7.9 (5) · 0.3: +8.2 (13) · 0.6: +21.7 (6) · 1.0: +43.6 (8) |

## Findings

1. **A nation needs little mutation; a tribe needed it on every child.** The only setting that changed from v1 is the mutation rate, from 100% to 10% of children. With 30 members, crossover alone ran out of variety, so every child had to be shaken. With 1,000, the society carries its own variety, and a random reversal mostly breaks good links: v1's rules end +65% (Sprint) and +27% (Big Country) off the yardstick at nation size, against +6% and +3% for v2. Settings with mutation 1.0 had a median screen score of +44%; with 0.1, +8%.
2. **Harsh selection still wins.** Contests of 2 or 3 are the worst (medians +71% and +36%); 5 to 10 are close. A nation does not need gentler selection to keep its variety.
3. **Keeping some is essential, how many matters less.** Keeping nobody is again the worst (median +28%). From 2 to 100 kept (0.2% to 10% of the nation) the results are close; the winner keeps 2.
4. **Long runs forgive.** In the Marathon all five finalists end within about 2.4 points of each other, and v2 does not significantly beat v1's rules (14–6). The settings matter when time is short (Sprint) or the problem is big (Big Country).

## Notes for the team charters

- **Board size.** A board drawn from the members (≤10%) may have up to 100 members.
- **A member's view is 1%.** A member meets at most 10 others per decision (rules §6). The Law's contest of 7 still fits inside a member's view.
- **Keeping the best is a global act.** Keeping "the 2 shortest" needs a ranking of everyone, i.e. a Board's or the Law's job. Under Open Books the ranking is public, so a Member rule can read it as a signal.
- **Everyone meets everyone.** The Law's contact rule draws contest entrants from the whole nation; neighbourhoods or islands are a team's change.
- **Batch tools.** Contestants should make children with `toolbox.cross` and `toolbox.mutate` on whole batches (see `textbook.py`); one child at a time in Python is 4 to 6 times slower, close to the 5× time limit (rules §7.6).

## Round 0 for the tribe (Rules 1.1, retired)

Baseline v1 (`evosoc/contestants/baseline/baseline_v1.py`) was tuned for 30 members on 50- and 100-city maps (Sprint 10k, Marathon 100k, Big Country 100k). It never played a match and is retired; it stays runnable with the tribe toolbox (`arena.TRIBE_TOOLBOX`). Rerun: `python -m evosoc tune --plan 1` (record `data/tuning/baseline_v1.json`, 36 min on 4 cores).

### Frozen settings

| Setting | v0 (untuned) | **v1** |
|---|---|---|
| Population (toolbox) | 100 | **30** |
| Crossover (toolbox) | order crossover | **edge recombination** |
| Mutation (toolbox) | stretch reversal | stretch reversal |
| Kept unchanged per generation | 2 | **2** |
| Contest size (mother, father) | 3 | **7** |
| Children made by crossover | 90% | **100%** |
| Children with a reversed stretch | 30% | **100%** |

### Method

- Space: population {30, 50, 100, 200, 400} × crossover {order, edge} × kept {0, 1, 2, 5, 10} × contest {2, 3, 5, 7} × crossover rate {0.5, 0.7, 0.9, 1.0} × mutation rate {0.1, 0.3, 0.6, 1.0}.
- Screen: v0's settings plus 31 distinct random draws (search seed 2026), each on training maps 0–5 of every event (18 runs per setting).
- Final: the best 4 of the screen plus v0 on fresh training maps 100–119 of every event (60 runs per setting).
- Score: mean gap to the yardstick (%), averaged over the three events with equal weight. Lower is better. No match seed was used.

### Final (training maps 100–119)

Mean gap to the yardstick, %.

| Setting | Sprint | Marathon | Big Country | Score |
|---|---|---|---|---|
| **pop 30, edge, kept 2, contest 7, cross 1.0, mutate 1.0** | +5.24 | **−2.20** | **+1.38** | **+1.47** |
| pop 30, edge, kept 10, contest 5, cross 0.7, mutate 0.6 | **+3.93** | +1.34 | +2.66 | +2.64 |
| pop 50, edge, kept 5, contest 7, cross 0.5, mutate 0.6 | +6.47 | +1.97 | +2.61 | +3.68 |
| pop 30, order, kept 2, contest 5, cross 0.7, mutate 0.3 | +11.36 | +3.04 | +3.13 | +5.84 |
| v0: pop 100, order, kept 2, contest 3, cross 0.9, mutate 0.3 | +58.40 | −0.08 | +6.90 | +21.74 |

v1 against v0, maps won (sign test): Sprint 20–0 (p < 0.001), Marathon 16–4 (p = 0.012), Big Country 18–2 (p < 0.001). The runner-up is better in the Sprint (+3.93% vs +5.24%); v1 wins on the combined score through Marathon and Big Country.

### Screen (training maps 0–5)

Median score of the screened settings that share a value (count in brackets):

| Factor | Values |
|---|---|
| Kept unchanged | 0: +113.7 (9) · 1: +20.8 (7) · 2: +12.2 (6) · 5: +20.0 (6) · 10: +13.6 (4) |
| Contest size | 2: +121.1 (5) · 3: +20.9 (12) · 5: +13.4 (10) · 7: +73.8 (5) |
| Population | 30: +14.8 (10) · 50: +69.0 (6) · 100: +17.4 (6) · 200: +36.2 (4) · 400: +94.2 (6) |
| Crossover | order: +20.8 (19) · edge: +21.0 (13) |

Factors interact strongly; single-factor medians mix good and bad partners. The top three of the screen all use edge recombination; edge needs constant mutation to keep variety, order crossover does not.

### Findings

1. **Keeping the best is essential.** All 9 settings that kept nobody scored +18% or worse, 6 of them +97% or worse. Without it, good trips are lost again in the next generation and the search drifts.
2. **Small and harsh wins.** 30 members, parents picked from contests of 7, every child crossed and mutated: many generations, strong selection, no wasted measurements. A child that is a plain copy of its mother costs a measurement and teaches nothing; v1 never makes one.
3. **Budget sets the trade-off.** v0 (100 members) is as good as v1 in the Marathon (−0.08% vs −2.20%) and 11 times worse in the Sprint: a large population needs a long run.

### Notes for the team charters (tribe)

- **Board size.** With 30 members, a board drawn from the members (≤10%) has at most 3.
- **Keeping the best is a global act.** Keeping "the 2 shortest" needs a ranking of everyone. Under Open Books that ranking is public, so a Member rule can read it as a public signal, but deciding *who* survives from it is a Board's or the Law's job.
- **A contest of 7 fits a Member's view.** A member meets at most 10 others per decision (rules §6), so the Law's contest of 7 can be run by a member itself.
- **Everyone meets everyone.** The Law's contact rule draws contest entrants from the whole population; any neighbourhood structure is a team's change.
- **Running time.** Edge recombination is slower than order crossover: Baseline v1 takes about 2.5 s (Sprint), 23 s (Marathon) and 39 s (Big Country) per map on one core. A full match now takes about 25 minutes on 4 cores.

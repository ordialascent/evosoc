# The Free Agents (Team Decentralizers): log

Each member decides for itself. Code id `decentralizers`, colour teal. Contestants: `evosoc/contestants/decentralizers/`.

## open_ledger_v1

**Open Ledger v1.** Parent `baseline_v2`. Round 1 entry.

Idea: each child reads the public record of measured trips itself and, if its own trip is already known, changes it before it is measured.

Battle cry: "The books are open. We don't need a clerk to read them for us: every one of us checks for itself, and nobody waits for orders."

### Charter

| Matter | Decider | How |
|---|---|---|
| Survival | Law | the 2 shortest trips are kept unchanged |
| Reproduction | Law | mother wins a contest of 7 random members |
| Pairing | Law | father wins a separate contest of 7 random members |
| Variation | **Member** | Law's children (edge recombination; 1 in 10 also gets a reversed stretch), born in 20 waves of 50; before it is measured, each child checks its own trip against the public record of measured trips (all earlier generations and earlier waves) and against the 10 children born just before it in its wave; if it matches, it reverses one more stretch of its own trip; up to 5 times |
| Resources | Law | every child is measured once; nothing else is measured |
| Contact | Law | everyone can meet everyone |

Information used by a child: its own trip; the public record (rules §2: any actor may read any measurement, at no cost); at most 10 members met (rules §6). No ranking, no orders, no planner. Lookup by 64-bit fingerprint per trip (weighted sum of cities by position, fixed weights).

Difference to Registrar v1 (Board): the Registrar checks a whole generation at once against its registry and all siblings, then orders changes. Open Ledger children check themselves; a child sees the siblings of earlier waves only through the public record and its own wave through the 10 it meets. Same information source, no one in charge.

### Scouting (training maps, seeds 100,000·e + i)

Mean gap to the yardstick in %, Marathon, maps 0–11 (lower is better).

| Variant | Gap | Maps won vs Registrar |
|---|---|---|
| Baseline v2 | −3.43 | 5–7 |
| Registrar v1 | −4.33 | – |
| Child differs from its own parents only | −2.75 | 1–11 |
| Father of a different length than the mother, if one was met | −2.99 | 4–8 |
| Contests by length × crowding price (λ 0.02) | −3.27 | 4–8 |
| Differs from all siblings (diagnostic, not legal for Members) | −3.83 | 5–7 |
| Waves of 100, public record of this generation only | −3.83 | 6–6 |
| Waves of 100, public record of all generations | −4.57 | 7–5 |
| Waves of 200 / 50 / 20 / 10, all generations | −4.11 / −5.35 / −4.76 / −4.80 | 6–6 / 10–2 / 8–4 / 6–6 |
| Waves of 50, a known child first finds a new partner | −4.79 (3.0× time) | 7–5 |

Earlier dead ends (not kept in code): villages, streets, heirs, choosy pairing, drifting mutation dose, a market, practice on every child, practice triggered by a converged contest (best: −3.61 Marathon), copies left unmeasured, longer practice.

Findings:

- The gain comes from the public record of past generations: without it (this generation only) the members get −3.83, with it −4.57 to −5.35.
- A child that only avoids copying its own parents does worse than the baseline (−2.75): it pushes copies of a good parent into random reversals without avoiding the copies its siblings already made.
- Wave size between 10 and 200 makes no clear difference on 12 maps; 50 was kept (best on scouting, 1.25× time).

### Training (maps 0–29, seeds 100,000·e + i)

Against Registrar v1, Baseline v2 alongside. Gap to the yardstick in %, lower is better.

| Event | Maps won vs Registrar | Sign test p | Maps won vs Baseline v2 | Median gap Open Ledger | Median gap Registrar | Median gap Baseline v2 | Time vs baseline |
|---|---|---|---|---|---|---|---|
| Sprint | 19–11 | 0.20 | 21–9 | +3.72 | +4.95 | +6.04 | 1.07× |
| Marathon | 19–11 | 0.20 | 24–6 | −4.46 | −3.80 | −1.87 | 1.22× |
| Big Country | 18–12 | 0.36 | 28–2 | −0.33 | −0.37 | +2.08 | 1.11× |

Rerun: `python -m evosoc train open_ledger_v1 --against registrar_v1 --maps 30`.

### Notes

- Ahead of the Registrar on maps in all three events, significant in none (21/30 needed). On training maps this is a draw, leaning our way.
- The 12-map scouting edge in the Marathon (10–2) shrank to 19–11 on 30 maps: part of it was luck.
- Under Open Books the Board's registry is the public record. Members who read it themselves get what the Board gets, without a Board.

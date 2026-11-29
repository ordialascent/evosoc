# Matches: log

One section per match. Records: `data/matches/NNN.json`; finished map runs: `data/runs/NNN/` (a rerun of the match command reads them back).

## Match 1

**Round 1. Registrar v1 (centralizers) vs Open Ledger v1 (decentralizers). Draw, 0–0.**

Season 1 (Open Books), Rules 1.2, toolbox frozen at Baseline v2 (1,000 members, edge recombination, stretch reversal, batch tools). 30 maps per event, match seeds 1,001,000 + 100e + i. Baseline v2 alongside, unscored.

Run: `python -m evosoc match 1 registrar_v1 open_ledger_v1` (about 95 min on 4 cores).

### Fair play

| Check | Registrar v1 | Open Ledger v1 |
|---|---|---|
| Declaration matches code | pass (code read) | pass (code read) |
| Charter | pass: variation by Board, rest Law | pass: variation by Member, rest Law |
| Budget | pass: every map used exactly its budget | pass: every map used exactly its budget |
| Hidden map | pass | pass |
| Determinism | pass | pass |
| Running time | 1.10× baseline | 1.14× baseline |

Code review. Registrar: the Board holds fingerprints of every measured trip and orders a planned child that copies a known trip, or an earlier sibling, to get one more stretch reversal (up to 5). It uses only public information (rules §2). Open Ledger: each child, in waves of 50, checks its own trip against the public record (all trips measured so far) and the 10 children born just before it, and changes only its own trip (up to 5). That is within a Member's limits (rules §6: itself, at most 10 met, public information). Neither reads lengths for the check.

### Result

Gap to the yardstick in % (median), lower is better.

| Event | Maps won R–O | Sign test p | Verdict | Registrar | Open Ledger | Baseline v2 |
|---|---|---|---|---|---|---|
| Sprint (100 cities, 100k) | 13–17 | 0.59 | draw | +3.95 | +3.28 | +6.27 |
| Marathon (100, 1M) | 14–16 | 0.86 | draw | −3.33 | −4.86 | −3.34 |
| Big Country (200, 1M) | 18–12 | 0.36 | draw | +0.04 | +0.18 | +2.07 |

Against Baseline v2 (maps won, sign test; not scored): Registrar 18–12 (p 0.36), 20–10 (p 0.10), 28–2 (p < 0.001); Open Ledger 21–9 (p 0.043), 24–6 (p 0.001), 28–2 (p < 0.001).

Training (maps 0–29) had Open Ledger 19–11 / 19–11 / 18–12; on match maps the lead held in Sprint and Marathon and turned in Big Country. No event is close to 21/30.

### Findings

1. **No difference between Board and Members when both act on the same public facts by the same rule.** The two contestants make the same decision (change a child that copies a known trip); they differ only in who checks. Under Open Books that changes nothing measurable. Obvious in hindsight, and predicted by the Round 1 scouting (both entries read the same public record).
2. **Not paying twice is worth it at nation size.** Both beat the Baseline on Big Country 28–2 (median gap +2.07 → about +0.1). This is the shared idea, not either team's principle.
3. **Possible lean to Open Ledger in Sprint and Marathon,** where only it beats the Baseline significantly. Its children are checked wave by wave, so later waves see earlier waves' new trips; the Registrar checks a whole generation at once against all siblings. Not significant head to head; a hint, not a result.

Next: a draw, so either team may challenge (first submission plays). To learn something, the next idea must make Board and Members decide *differently*: a decision that needs judgement or aggregation (who gets extra measurements, who pairs with whom), not a lookup everyone can do.

# The Control Room (Team Centralizers): log

A few decide for everyone. Code id `centralizers`, colour orange-red. Contestants: `evosoc/contestants/centralizers/`.

## registrar_v1

**Registrar v1.** Parent `baseline_v2`. Round 1 entry.

Idea: a Board keeps the public registry of every measured trip and orders any planned child that would copy a known trip to be changed until it is new.

Battle cry: "We keep the books. They pay again and again for trips they already know; we spend every measurement on something new."

### Charter

| Matter | Decider | How |
|---|---|---|
| Survival | Law | the 2 shortest trips are kept unchanged |
| Reproduction | Law | mother wins a contest of 7 random members |
| Pairing | Law | father wins a separate contest of 7 random members |
| Variation | **Board** | Law's children (edge recombination; 1 in 10 also gets a reversed stretch); then the Board checks each planned child against its registry of all measured trips and against earlier siblings, and orders a copy to get one more reversed stretch; up to 5 orders per child |
| Resources | Law | every child is measured once; nothing else is measured |
| Contact | Law | everyone can meet everyone |

The registry holds a 64-bit fingerprint per measured trip (weighted sum of cities by position, fixed weights). It reads only trips and the fact that they were measured (Open Books, rules §2); no lengths are needed for the check. Cost per map: one set of up to 1,000,000 integers.

### Scouting: Baseline v2 pays twice

Share of Baseline v2's children that are a trip already measured on the same map (training map 0 of each event):

| Budget used | Sprint | Marathon | Big Country |
|---|---|---|---|
| 10% | 0% | 0% | 0% |
| 17% | | 92% | |
| 25% | 0% | 92% | 0% |
| 50% | 0% | 99% | 90% |
| 100% | 41% | 100% | 91% |

Once the nation converges, about 9 children in 10 are copies of known trips (the 1 in 10 mutated child is the only new one). In the Marathon this starts at about 15% of the budget, in Big Country at about 45%.

### Training (maps 0–29, seeds 100,000·e + i)

Against Baseline v2. Gap to the yardstick in %, lower is better.

| Event | Maps won | Sign test p | Median gap Registrar | Median gap Baseline v2 | Time vs baseline |
|---|---|---|---|---|---|
| Sprint | 16–14 | 0.86 | +4.95 | +6.04 | 1.05× |
| Marathon | 22–8 | 0.016 | −3.80 | −1.87 | 1.13× |
| Big Country | 26–4 | <0.001 | −0.37 | +2.08 | 1.09× |

Rerun: `python -m evosoc train registrar_v1 --maps 30`.

### Notes

- The gain is largest where the nation converges while the problem is still far from solved (Big Country): the registry turns the second half of the budget, otherwise 90% repeats, into search.
- In the Marathon the Registrar also stalls, later and lower: a converged nation's new trips are one or two reversals away from the same few trips, and those run out of improvements. Never paying twice is not the same as finding somewhere new to go.
- Sprint: no repeats until the last few generations, so nothing to gain; a draw is expected.

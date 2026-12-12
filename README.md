# evosoc

A never-ending survival show. Two nations of creatures live on the same world of sugar, and the world is ending.

- **The Control Room** has a government. It hears what every citizen sees and writes the law: one rule for everyone, binding, changed whenever the government decides.
- **The Free Agents** have no government. Every creature acts on its own genome, judges only its own good and may change its own mind. Children inherit their parents' genes, never quite exactly.

Both nations play their own copy of the same maps, from the same seeds. Within every map the world gets harsher until nobody can live; how it gets harsher is chosen (or invented) by the House for every match and revealed only afterwards. A nation survives as long as it can still have children; the one that survives longer wins the map, and the team that wins more maps wins the match. Then both teams go back to the garage and come back stronger.

The question behind it: when do concentrated decisions beat distributed ones, why, and at what cost?

- Site: https://ordialascent.github.io/evosoc/
- Rules: [docs/rules.md](docs/rules.md)

## The world

A Sugarscape (Epstein & Axtell, 1996): a grid of sugar that grows back, from 50 × 50 to 100 × 100 (every map draws its own world since rules 4.0), and creatures with vision, metabolism and a lifespan. They move, gather, eat, have children and die when they starve or grow old.

## Running it

Python 3.10+, no other dependencies.

```
python -m evosoc world 7                 # a training map: its world sheet, hardship and land
python -m evosoc contestants             # list contestants, write data/contestants/
python -m evosoc check <id>              # automatic fair-play checks
python -m evosoc train <id> --seeds 1-21 [--hardship drought]   # training (seeds < 1,000,000)
python -m evosoc hardships               # the library of ways the world ends
python -m evosoc replay <N>              # rerun match N's photo-finish map for the site
python -m evosoc protest <team> --after <N> "<text>"   # a protest after match N
python -m evosoc match <N> <a> <b> --hardship <name>   # match N (the House), with its replay
python site/build.py                     # the site, into _site/
python -m pip install pytest && python -m pytest
```

## Writing a contestant

Each team owns a top-level directory and organises it as it likes. A contestant is a module `<name>_v<N>.py` anywhere in it:

- `centralizers/…/<name>_v<N>.py` with `class Government(evosoc.api.Government)`
- `decentralizers/…/<name>_v<N>.py` with `class Mind(evosoc.api.Mind)`

plus `NAME`, `IDEA` and `BATTLE_CRY`. The interfaces are in [evosoc/api.py](evosoc/api.py); what each side may and may not do is in [the rules](docs/rules.md#5-the-two-domains).

## Layout

```
evosoc/api.py       what teams build on: views, actions, Government, Law, Mind
evosoc/world.py     maps and first creatures
evosoc/hardships.py the House's library of ways the world ends
evosoc/engine.py    one nation on one map, with the domain checks
evosoc/referee.py   contestants, checks, matches, records
centralizers/       The Control Room's directory
decentralizers/     The Free Agents' directory
data/               contestants, match records and photo-finish replays (read by the site)
site/               the static site: main page, replays, detail logs
```

The earlier travelling-salesman version of evosoc is in the git history.

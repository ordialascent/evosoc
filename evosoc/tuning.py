"""Round 0: tuning the textbook genetic algorithm for the arena (training seeds only).

A seeded random search in two stages, so the outcome can be rerun exactly:

1. **Screen.** A reference setting plus `screen` settings drawn at random
   from the plan's space each play `screen_maps` training maps per event.
2. **Final.** The best `finalists` of the screen and the reference play
   `final_maps` fresh training maps per event. The best of the final is
   frozen as the next Baseline.

A setting's score is its mean gap to the yardstick, averaged over the three
events with equal weight (lower is better). All maps are training maps
(seeds below 1,000,000); no match seed is ever used.

Two plans, both kept so either record can be rerun:

- `V1` (Rules 1.1, the tribe): Baseline v0's settings as the reference,
  population and crossover free; froze Baseline v1 (data/tuning/baseline_v1.json).
- `V2` (Rules 1.2, the nation): the population is fixed by the rules at
  1,000 and the toolbox (edge recombination, stretch reversal) is the
  season's; Baseline v1's rules are the reference. Freezes Baseline v2
  (data/tuning/baseline_v2.json).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median

import numpy as np

from . import operators
from .arena import TOOLBOX, Arena, BudgetSpent, Toolbox
from .contestants.baseline.baseline_v0 import Baseline
from .contestants.baseline.textbook import TextbookGA
from .match import _run_all, gap, yardstick
from .referee import score_event
from .rules import EVENTS, EVENTS_1_1, training_seed


@dataclass(frozen=True)
class Plan:
    version: int
    events: tuple
    space: dict
    reference: dict  # the setting every finalist is compared with
    reference_name: str
    search_seed: int = 2026
    screen: int = 31
    screen_maps: int = 6
    finalists: int = 4
    final_maps: int = 20
    final_first_map: int = 100
    fixed: dict = field(default_factory=dict)  # set by the rules, not searched


V1 = Plan(
    version=1, events=EVENTS_1_1,
    space={
        "population": (30, 50, 100, 200, 400),
        "crossover": ("order_crossover", "edge_crossover"),
        "elite": (0, 1, 2, 5, 10),
        "contest_size": (2, 3, 5, 7),
        "crossover_rate": (0.5, 0.7, 0.9, 1.0),
        "mutation_rate": (0.1, 0.3, 0.6, 1.0),
    },
    reference={"population": 100, "crossover": "order_crossover", "elite": 2, "contest_size": 3,
               "crossover_rate": 0.9, "mutation_rate": 0.3},
    reference_name="v0 (untuned)",
)

V2 = Plan(
    version=2, events=EVENTS,
    space={
        "elite": (0, 2, 10, 50, 100),
        "contest_size": (2, 3, 5, 7, 10),
        "crossover_rate": (0.5, 0.7, 0.9, 1.0),
        "mutation_rate": (0.1, 0.3, 0.6, 1.0),
    },
    reference={"elite": 2, "contest_size": 7, "crossover_rate": 1.0, "mutation_rate": 1.0},
    reference_name="v1's rules",
    fixed={"population": TOOLBOX.population, "crossover": TOOLBOX.crossover.__name__},
)

PLANS = {1: V1, 2: V2}

# Rules 1.1 names, kept for the first record.
SEARCH_SEED, SCREEN, SCREEN_MAPS = V1.search_seed, V1.screen, V1.screen_maps
FINALISTS, FINAL_MAPS, FINAL_FIRST_MAP = V1.finalists, V1.final_maps, V1.final_first_map
SPACE, UNTUNED = V1.space, V1.reference


def settings_to_try(plan: Plan = V1) -> list[dict]:
    """The reference setting first, then `plan.screen` distinct random draws from the space."""
    rng = np.random.default_rng(plan.search_seed)
    out, seen = [plan.reference], {tuple(plan.reference.values())}
    population = plan.fixed.get("population")
    while len(out) < 1 + plan.screen:
        s = {k: v[int(rng.integers(len(v)))] for k, v in plan.space.items()}
        if s["elite"] >= s.get("population", population):
            continue
        if tuple(s.values()) not in seen:
            seen.add(tuple(s.values()))
            out.append(s)
    return out


def label(s: dict) -> str:
    head = ""
    if "population" in s:
        x = "OX" if s["crossover"] == "order_crossover" else "ERX"
        head = f"pop {s['population']}, {x}, "
    return (f"{head}elite {s['elite']}, contest {s['contest_size']}, "
            f"cross {s['crossover_rate']:g}, mutate {s['mutation_rate']:g}")


def run_setting(s: dict, cities: int, budget: int, seed: int, plan: Plan = V1) -> float:
    """Play one training map with the textbook GA under settings `s`; returns the result."""
    if plan.version == 1:
        toolbox = Toolbox(population=s["population"], crossover=getattr(operators, s["crossover"]),
                          mutation=operators.inversion_mutation)
        ga = Baseline()
    else:
        toolbox, ga = TOOLBOX, TextbookGA()
    ga.elite, ga.contest_size = s["elite"], s["contest_size"]
    ga.crossover_rate, ga.mutation_rate = s["crossover_rate"], s["mutation_rate"]
    arena = Arena(cities, budget, seed, toolbox)
    try:
        ga.play(arena)
    except BudgetSpent:
        pass
    return arena.best_length


def _job(job):
    if job[0] == "yardstick":
        return yardstick(*job[1:])
    if len(job) == 5:  # Rules 1.1 jobs keep their original shape
        _, key, cities, budget, seed = job
        return run_setting(dict(key), cities, budget, seed, V1)
    _, version, key, cities, budget, seed = job
    return run_setting(dict(key), cities, budget, seed, PLANS[version])


def _key(plan: Plan, s: dict, cities: int, budget: int, seed: int) -> tuple:
    if plan.version == 1:
        return ("run", tuple(s.items()), cities, budget, seed)
    # Starts with "run" so long jobs are scheduled first (match._run_all).
    return ("run", plan.version, tuple(s.items()), cities, budget, seed)


def evaluate(settings: list[dict], maps: range, workers: int | None = None,
             store: Path | None = None, log=None, plan: Plan = V1) -> list[dict]:
    """Every setting on the same training maps. Returns per-setting, per-event results."""
    jobs = []
    for e, ev in enumerate(plan.events):
        for i in maps:
            seed = training_seed(e, i)
            jobs.append(("yardstick", ev.cities, seed))
            for s in settings:
                jobs.append(_key(plan, s, ev.cities, ev.budget, seed))
    done = _run_all(jobs, workers, store, log, run=_job)
    out = []
    for s in settings:
        events = {}
        for e, ev in enumerate(plan.events):
            results, gaps = [], []
            for i in maps:
                seed = training_seed(e, i)
                r = done[_key(plan, s, ev.cities, ev.budget, seed)]
                results.append(r)
                gaps.append(gap(r, done[("yardstick", ev.cities, seed)]))
            events[ev.key] = {"results": results, "mean_gap": mean(gaps),
                              "median_gap": median(gaps)}
        out.append({"settings": s, "label": label(s), "events": events,
                    "score": mean(v["mean_gap"] for v in events.values())})
    return out


def _summary(rows: list[dict]) -> list[dict]:
    """Rows without the per-map results, for the record."""
    return [{**r, "events": {e: {k: x for k, x in d.items() if k != "results"}
                             for e, d in r["events"].items()}} for r in rows]


def tune(workers: int | None = None, log=print, plan: Plan = V1, store: Path | None = None,
         progress=None) -> dict:
    """Run both stages and return the full tuning record.

    With a `store`, every finished run is kept there and a stopped tuning
    resumes where it stopped (`progress` gets one line per finished run).
    """
    started = time.time()
    candidates = settings_to_try(plan)
    screen_maps = range(plan.screen_maps)
    log(f"screen: {len(candidates)} settings x {plan.screen_maps} maps x {len(plan.events)} events")
    screen = evaluate(candidates, screen_maps, workers, store, progress, plan)
    ranked = sorted(screen, key=lambda r: r["score"])
    for r in ranked:
        log(f"  {r['score']:+7.2f}%  {r['label']}")

    finalists = [r["settings"] for r in ranked[:plan.finalists]]
    if plan.reference not in finalists:
        finalists.append(plan.reference)
    final_maps = range(plan.final_first_map, plan.final_first_map + plan.final_maps)
    log(f"final: {len(finalists)} settings x {plan.final_maps} fresh maps x {len(plan.events)} events")
    final = sorted(evaluate(finalists, final_maps, workers, store, progress, plan),
                   key=lambda r: r["score"])
    for r in final:
        log(f"  {r['score']:+7.2f}%  {r['label']}")

    winner = final[0]
    reference = next(r for r in final if r["settings"] == plan.reference)
    versus = {}
    for ev in plan.events:
        versus[ev.key] = score_event(winner["events"][ev.key]["results"],
                                     reference["events"][ev.key]["results"])
    method = {"search_seed": plan.search_seed, "space": {k: list(v) for k, v in plan.space.items()},
              "screen_settings": len(candidates), "screen_maps": list(screen_maps),
              "finalists": len(finalists), "final_maps": [final_maps.start, final_maps.stop - 1],
              "score": "mean gap to the yardstick (%), averaged over the three events"}
    record = {"method": method, "screen": _summary(ranked), "final": _summary(final),
              "winner": winner["settings"], "winner_vs_untuned": versus,
              "minutes": round((time.time() - started) / 60, 1)}
    if plan.version > 1:
        method.update({"fixed": plan.fixed, "reference": plan.reference_name,
                       "reference_settings": plan.reference,
                       "events": [{"key": e.key, "cities": e.cities, "budget": e.budget}
                                  for e in plan.events]})
        record["winner"] = {**plan.fixed, **winner["settings"]}
        record["winner_vs_reference"] = record.pop("winner_vs_untuned")
    return record

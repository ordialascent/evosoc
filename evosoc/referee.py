"""The House's tools: find contestants, check them, train them, run matches.

Each team owns one top-level directory (centralizers/, decentralizers/) and
organises it as it likes. A contestant is any module <name>_v<N>.py in it
(subfolders too) that declares NAME, IDEA and BATTLE_CRY and defines one class:
`Government` (a subclass of evosoc.api.Government) for the Centralizers,
`Mind` (a subclass of evosoc.api.Mind) for the Decentralizers.
"""

from __future__ import annotations

import importlib
import json
import re
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from . import api
from .engine import RULES, ComputeLimit, DomainError, run
from .world import make_world, no_two_alike

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TEAMS = {"centralizers": api.Government, "decentralizers": api.Mind}
CLASS_NAME = {"centralizers": "Government", "decentralizers": "Mind"}
MAPS = 21                 # odd, so maps can't split evenly unless some tie
FIRST_MATCH_SEED = 1_000_000
REPLAY_FRAMES = 200       # about this many frames in a replay
CHECK_SEEDS = (65, 66)    # under 4.0 the smallest and the largest world (sides 50 and 100)


def contestant_files() -> dict[str, tuple[str, Path]]:
    """id -> (team, file), for every contestant module in the team directories."""
    out = {}
    for team in TEAMS:
        for path in sorted((ROOT / team).rglob("*_v*.py")):
            if not re.fullmatch(r"[a-z][a-z0-9_]*_v\d+", path.stem):
                continue
            if path.stem in out:
                raise DomainError(f"two contestants are called {path.stem}")
            out[path.stem] = (team, path)
    return out


def contestant_ids() -> dict[str, str]:
    """id -> team, for every contestant."""
    return {cid: team for cid, (team, _) in contestant_files().items()}


def _module_name(cid: str) -> str:
    team, path = contestant_files()[cid]
    return ".".join(path.relative_to(ROOT).with_suffix("").parts)


def map_seeds(match: int) -> list[int]:
    """Match N, map i (1..MAPS): seed 1,000,000 + 1,000 N + i."""
    return [FIRST_MATCH_SEED + 1_000 * match + i for i in range(1, MAPS + 1)]


def load(cid: str):
    """(team, module, contestant class) for a contestant id."""
    team = contestant_ids().get(cid)
    if team is None:
        raise SystemExit(f"unknown contestant {cid!r}")
    module = importlib.import_module(_module_name(cid))
    cls = getattr(module, CLASS_NAME[team], None)
    if not (isinstance(cls, type) and issubclass(cls, TEAMS[team])):
        raise DomainError(f"{cid}: a {team} contestant must define class {CLASS_NAME[team]} "
                          f"subclassing evosoc.api.{TEAMS[team].__name__}")
    other = api.Mind if team == "centralizers" else api.Government
    if issubclass(cls, other):
        raise DomainError(f"{cid}: a contestant is a Government or a Mind, not both")
    for field in ("NAME", "IDEA", "BATTLE_CRY"):
        if not isinstance(getattr(module, field, None), str):
            raise DomainError(f"{cid}: missing {field} (a string)")
    return team, module, cls


def declaration(cid: str) -> dict:
    team, module, cls = load(cid)
    version = int(cid.rsplit("_v", 1)[1])
    d = {"id": cid, "team": team, "name": module.NAME, "version": version,
         "idea": module.IDEA, "battle_cry": module.BATTLE_CRY}
    if team == "decentralizers":
        d["genes"] = {k: {"lo": g.lo, "hi": g.hi, "start": g.start} for k, g in cls.GENES.items()}
    return d


def _one(job):
    cid, seed, hardship, frames_every, *rest = job
    rules = rest[0] if rest else RULES
    _, _, cls = load(cid)
    try:
        r = run(make_world(seed, hardship, rules), cls, cid, frames_every=frames_every, rules=rules)
        return {"ok": True, **asdict(r)}
    except (DomainError, ComputeLimit) as e:
        return {"ok": False, "seed": seed, "contestant": cid, "error": f"{type(e).__name__}: {e}"}
    except Exception as e:  # noqa: BLE001 - a contestant whose code crashes breaks a rule
        where = traceback.extract_tb(e.__traceback__)[-1]
        return {"ok": False, "seed": seed, "contestant": cid,
                "error": f"Crash: {type(e).__name__}: {e} ({Path(where.filename).name}:{where.lineno})"}


def run_many(jobs, workers: int | None = None) -> list[dict]:
    if workers == 1:
        return [_one(j) for j in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(_one, jobs))


def check(cid: str, seeds=CHECK_SEEDS, rules: str = RULES) -> list[str]:
    """Referee's automatic checks. Returns a list of problems (empty = pass).

    Declaration and domain are checked by load() and by the engine during the
    runs; determinism by running every map twice. Under the current rules the
    maps span the whole range of world sizes, so code that assumes one size
    fails here rather than in a match. An older version is checked under the
    rules it was built for with `rules`.
    """
    problems = []
    try:
        declaration(cid)
    except DomainError as e:
        return [str(e)]
    first = run_many([(cid, s, None, 0, rules) for s in seeds] * 2, workers=1)
    n = len(seeds)
    for a, b in zip(first[:n], first[n:]):
        if not a["ok"]:
            problems.append(a["error"])
        elif {**a, "compute_seconds": 0} != {**b, "compute_seconds": 0}:
            problems.append(f"map {a['seed']}: two runs differ (not deterministic)")
    return problems


def train(cid: str, seeds, workers=None, hardship: str | None = None, rules: str = RULES) -> list[dict]:
    """Training maps: one named hardship, or (None) any one from the library per map.
    Played under the current rules unless an older version is named."""
    return run_many([(cid, s, hardship, 0, rules) for s in seeds], workers)


def score_maps(a: list[dict], b: list[dict]) -> dict:
    """Per map: more ticks survived (able to reproduce, rules 2.3) wins. A nation that broke
    the rules forfeits the match."""
    out = {"a": 0, "b": 0, "tied": 0, "maps": []}
    for ra, rb in zip(a, b):
        ta, tb = ra.get("survived", -1), rb.get("survived", -1)
        w = "a" if ta > tb else "b" if tb > ta else None
        out["a" if w == "a" else "b" if w == "b" else "tied"] += 1
        out["maps"].append({"seed": ra["seed"], "a": ta, "b": tb, "winner": w})
    return out


def match(number: int, a: str, b: str, hardship: str, workers=None, frames_every: int = 0) -> dict:
    """Run match `number` between contestants a and b under the hardship the House
    chose (a name in hardships.LIBRARY) and return its record."""
    seeds = map_seeds(number)
    jobs = [(cid, s, hardship, frames_every, RULES) for cid in (a, b) for s in seeds]
    results = run_many(jobs, workers)
    ra, rb = results[:MAPS], results[MAPS:]
    fouls = {k: r["error"] for k, rs in (("a", ra), ("b", rb)) for r in rs if not r["ok"]}
    s = score_maps(ra, rb)
    if fouls:
        winner = None if len(fouls) == 2 else ("b" if "a" in fouls else "a")
        how = "forfeit"
    else:
        winner = "a" if s["a"] > s["b"] else "b" if s["b"] > s["a"] else None
        how = "maps"
    hardship = next((r["hardship"] for r in results if r.get("ok")), None)
    return {
        "match": number,
        "date": now(),
        "rules": RULES,
        "contestants": {"a": a, "b": b},
        "winner": winner,
        "decided_by": how,
        "fouls": fouls,
        "score": f"{s['a']}–{s['b']}" + (f" ({s['tied']} tied)" if s["tied"] else ""),
        "maps": s["maps"],
        "hardship": hardship,
        "results": {"a": ra, "b": rb},
        "photo_finish": photo_finish(s["maps"], winner),
        "takeaway": "",
    }


def photo_finish(maps: list[dict], winner: str | None) -> dict | None:
    """The map to replay: the closest one the match winner won (any closest map
    if the match is drawn). Ties broken by map order."""
    played = [(i, m) for i, m in enumerate(maps, 1) if m["a"] >= 0 and m["b"] >= 0]
    pool = [(i, m) for i, m in played if m["winner"] == winner] if winner else played
    pool = pool or played
    if not pool:
        return None
    i, m = min(pool, key=lambda im: (abs(im[1]["a"] - im[1]["b"]), im[0]))
    return {"map": i, "seed": m["seed"], "a": m["a"], "b": m["b"],
            "margin": abs(m["a"] - m["b"]), "winner": m["winner"]}


def replay(record: dict, workers=None) -> dict | None:
    """Rerun the photo-finish map for both nations with frames for the site.
    Runs are deterministic, so this is the same run as in the match."""
    pf = record.get("photo_finish")
    if not pf:
        return None
    every = max(1, -(-max(pf["a"], pf["b"], *_lasted(record, pf["seed"])) // REPLAY_FRAMES))
    name = (record.get("hardship") or {}).get("name")
    rules = record.get("rules") or "2.2"   # every match replays under its own rules
    jobs = [(record["contestants"][side], pf["seed"], name, every, rules) for side in ("a", "b")]
    out = {"match": record["match"], "map": pf["map"], "seed": pf["seed"], "every": every}
    for side, r in zip(("a", "b"), run_many(jobs, workers)):
        if not r["ok"]:
            return None
        out["size"] = r["world"]["size"]   # the map's side length, for drawing it
        if no_two_alike(rules):   # rules 4.0: maps up to 100 x 100, so the sugar is packed
            for f in r["frames"]:
                f["sugar"] = pack_sugar(f["sugar"])
        keep = ("population", "hungry", "starved", "births", "treasury", "piles")
        out[side] = {"survived": r["survived"], "lasted": r["summary"]["lasted"],
                     "frames": r["frames"],
                     "series": {k: r["series"][k] for k in keep + ("genes", "laws")
                                if k in r["series"]}}
    out["rules"] = rules
    return out


def pack_sugar(cells: str) -> str:
    """A replay frame's sugar digits (one per cell, row by row), with every run of five or more
    equal digits written as "<digit>*<length>," (e.g. "0*120,"). site/replay.js unpacks it."""
    return re.sub(r"(\d)\1{4,}", lambda m: f"{m.group(1)}*{len(m.group(0))},", cells)


def unpack_sugar(packed: str) -> str:
    return re.sub(r"(\d)\*(\d+),", lambda m: m.group(1) * int(m.group(2)), packed)


def _lasted(record: dict, seed: int) -> list[int]:
    """When each nation's last member died on a map (shown, not scored), if recorded."""
    sides = record.get("results") or record.get("summary") or {}
    return [r.get("summary", r).get("lasted", 0) for rs in sides.values() for r in rs
            if r.get("seed") == seed]


def save(record: dict, data: Path = Path("data")) -> Path:
    """Write the compact match record (no per-tick series) and the full one."""
    data.mkdir(parents=True, exist_ok=True)
    (data / "matches").mkdir(exist_ok=True)
    (data / "runs").mkdir(exist_ok=True)
    n = f"{record['match']:03d}"
    full = data / "runs" / f"{n}.json"
    full.write_text(json.dumps(record, separators=(",", ":")))
    compact = {k: v for k, v in record.items() if k != "results"}
    compact["summary"] = {side: [{"seed": r["seed"], "survived": r.get("survived"),
                                  **r.get("summary", {}),
                                  **({"world": r["world"]} if r.get("world") else {})} for r in rs]
                          for side, rs in record["results"].items()}
    path = data / "matches" / f"{n}.json"
    path.write_text(json.dumps(compact, indent=1, ensure_ascii=False) + "\n")
    return path


def save_replay(rep: dict, data: Path = Path("data")) -> Path:
    (data / "replays").mkdir(parents=True, exist_ok=True)
    path = data / "replays" / f"{rep['match']:03d}.json"
    path.write_text(json.dumps(rep, separators=(",", ":")))
    return path


def now() -> str:
    """The current time, UTC, to the second (for the show's log; never used in a run)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_contestants(data: Path = Path("data")) -> list[str]:
    """data/contestants/<id>.json for every contestant, for the site. A contestant's
    `arrived` time is set the first time it is written and kept from then on."""
    (data / "contestants").mkdir(parents=True, exist_ok=True)
    ids = sorted(contestant_ids())
    for cid in ids:
        path = data / "contestants" / f"{cid}.json"
        old = json.loads(path.read_text()) if path.exists() else {}
        d = declaration(cid)
        d["arrived"] = old.get("arrived") or now()
        path.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    return ids


def write_protest(team: str, after: int, text: str, data: Path = Path("data")) -> Path:
    """data/protests/NNN-<team>.json: a team's protest after match NNN, for the site."""
    if team not in TEAMS:
        raise SystemExit(f"team must be one of {sorted(TEAMS)}")
    (data / "protests").mkdir(parents=True, exist_ok=True)
    path = data / "protests" / f"{after:03d}-{team}.json"
    path.write_text(json.dumps({"team": team, "after_match": after, "date": now(), "text": text},
                               indent=1, ensure_ascii=False) + "\n")
    return path

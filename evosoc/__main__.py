"""evosoc command line.

    python -m evosoc contestants                 list contestants, write data/contestants/
    python -m evosoc check <id> [--rules 3.0]    the referee's automatic checks, on the
                                                 smallest and the largest world
    python -m evosoc train <id> [--seeds 1-21] [--hardship <name>] [--rules 3.0]
                                                 run on training seeds (< 1,000,000), under
                                                 the current rules unless told otherwise
    python -m evosoc match <N> <a> <b> --hardship <name>
                                                 run match N, write data/matches/NNN.json
    python -m evosoc replay <N>                  rerun match N's photo-finish map for the site
    python -m evosoc protest <team> --after <N> "<text>"
                                                 file a protest after match N (the loser)
    python -m evosoc hardships                   the House's library of hardships
    python -m evosoc world <seed> [--rules 3.0]  show a map: its world sheet, hardship and land
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import referee
from .referee import FIRST_MATCH_SEED
from .hardships import LIBRARY
from .world import make_world


def seed_range(text: str) -> list[int]:
    out = []
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        out.extend(range(int(lo), int(hi or lo) + 1))
    if any(s >= FIRST_MATCH_SEED for s in out):
        raise SystemExit(f"training seeds must be below {FIRST_MATCH_SEED:,}")
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m evosoc", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("contestants")
    c = sub.add_parser("check")
    c.add_argument("id")
    c.add_argument("--rules", default=referee.RULES)
    t = sub.add_parser("train")
    t.add_argument("id")
    t.add_argument("--seeds", default="1-21")
    t.add_argument("--hardship")
    t.add_argument("--rules", default=referee.RULES)
    t.add_argument("--workers", type=int)
    m = sub.add_parser("match")
    m.add_argument("number", type=int)
    m.add_argument("a")
    m.add_argument("b")
    m.add_argument("--hardship", required=True)
    m.add_argument("--workers", type=int)
    m.add_argument("--data", type=Path, default=Path("data"))
    rp = sub.add_parser("replay")
    rp.add_argument("number", type=int)
    rp.add_argument("--workers", type=int)
    rp.add_argument("--data", type=Path, default=Path("data"))
    pr = sub.add_parser("protest")
    pr.add_argument("team", choices=sorted(referee.TEAMS))
    pr.add_argument("--after", type=int, required=True)
    pr.add_argument("text")
    sub.add_parser("hardships")
    w = sub.add_parser("world")
    w.add_argument("seed", type=int)
    w.add_argument("--rules", default=referee.RULES)
    args = p.parse_args(argv)

    if args.cmd == "contestants":
        for cid in referee.write_contestants():
            print(cid, referee.contestant_ids()[cid])
    elif args.cmd == "check":
        problems = referee.check(args.id, rules=args.rules)
        for msg in problems:
            print("FAIL", msg)
        print("PASS" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    elif args.cmd == "train":
        for r in referee.train(args.id, seed_range(args.seeds), args.workers, args.hardship, args.rules):
            if r["ok"]:
                print(r["seed"], r["hardship"]["name"], "survived", r["survived"], r["summary"])
            else:
                print(r["seed"], "FAIL", r["error"])
    elif args.cmd == "match":
        record = referee.match(args.number, args.a, args.b, args.hardship, args.workers)
        path = referee.save(record, args.data)
        print(json.dumps({k: record[k] for k in ("winner", "decided_by", "score", "fouls", "hardship")}))
        print(f"written {path}")
        rep = referee.replay(record, args.workers)
        if rep:
            print(f"written {referee.save_replay(rep, args.data)}")
    elif args.cmd == "replay":
        record = json.loads((args.data / "matches" / f"{args.number:03d}.json").read_text())
        rep = referee.replay(record, args.workers)
        print(f"written {referee.save_replay(rep, args.data)}" if rep else "no photo finish to replay")
    elif args.cmd == "protest":
        print(f"written {referee.write_protest(args.team, args.after, args.text)}")
    elif args.cmd == "hardships":
        for name, cls in sorted(LIBRARY.items()):
            print(f"{name:16} {cls.story}")
    elif args.cmd == "world":
        world = make_world(args.seed, rules=args.rules)
        n = world.size
        print(f"rules {args.rules}, world sheet:", json.dumps(world.sheet.public()))
        print("hardship (training draw):", world.hardship.public())
        for y in range(n):
            print("".join(" .:*#"[int(world.capacity[y * n + x])] for x in range(n)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

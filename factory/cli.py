"""python -m factory <command>  —  mine | build | validate | all"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import adapters
from .spec import ROOT, TaskSpec


def load_specs(repo):
    # bug-fix tasks are out of scope for Track 1 (feature development / behaviour change only)
    specs = [TaskSpec.load(p) for p in sorted((ROOT / "specs" / repo).glob("*.json"))]
    return [s for s in specs if s.kind != "bugfix" and not s.setup_patch]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="factory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("generate", help="propose, implement, validate feature tasks -> specs/")
    m.add_argument("--repo", required=True)
    m.add_argument("--base", required=True, help="40-char baseline commit (release tag recommended)")
    m.add_argument("--tasks", type=int, default=6)
    m.add_argument("--jobs", type=int, default=3)
    mi = sub.add_parser("mine", help="mine bug-fix specs by mutation + test screening -> specs/")
    mi.add_argument("--repo", required=True)
    mi.add_argument("--base", help="baseline commit (default: repo HEAD)")
    mi.add_argument("--candidates", type=int, default=150)
    mi.add_argument("--max-tasks", type=int, default=15)
    mi.add_argument("--seed", type=int, default=1)
    mi.add_argument("--jobs", type=int, default=3)
    b = sub.add_parser("build", help="turn specs into Harbor task packages")
    b.add_argument("--repo", required=True)
    v = sub.add_parser("validate", help="run the local validation matrix")
    v.add_argument("--repo", required=True)
    v.add_argument("--only")
    a = ap.parse_args(argv)
    ad = adapters.get(a.repo)

    if a.cmd == "generate":
        from .features import generate
        assert len(a.base) == 40, "base_commit must be the full 40-character hash"
        specs = generate(ad, a.base, a.tasks, a.jobs)
        for s in specs:
            print("spec", s.id, len(s.f2p), "feature tests", s.meta.get("mutation"))
    elif a.cmd == "mine":
        from .mine import mine
        base = a.base or adapters.sh(["git", "rev-parse", "HEAD"], cwd=ad.ensure_clone()).stdout.strip()
        for s in mine(ad, base, a.candidates, a.seed, a.max_tasks, a.jobs):
            print("spec", s.save(ROOT / "specs" / a.repo).name, s.meta["operator"], len(s.f2p), "f2p")
    elif a.cmd == "build":
        from .package import write_package
        for s in load_specs(a.repo):
            print("package", write_package(ad, s))
    elif a.cmd == "validate":
        from .validate import validate
        bad = 0
        for s in load_specs(a.repo):
            if a.only and a.only not in s.id:
                continue
            print(s.id)
            r = validate(ad, s)
            bad += not r["valid"]
        print("INVALID:", bad)
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

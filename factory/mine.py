"""Stage 1+2: mine candidate bugs by mutation, screen them with the repo's own tests, select a diverse set."""
from __future__ import annotations

import hashlib
import random
import re
import shutil
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .adapters import WORK, Adapter, sh
from .spec import TaskSpec

MAX_F2P = 12


def _mutated_copy(adapter: Adapter, base: str, slot: Path, m) -> None:
    sh(["git", "checkout", "-q", "--", "."], cwd=slot)
    p = slot / m.file
    p.write_bytes(m.apply(p.read_bytes()))


def mine(adapter: Adapter, base: str, n_candidates: int, seed: int, max_tasks: int, jobs: int = 3, log=print):
    rng = random.Random(seed)
    root = WORK / adapter.name
    baseline = adapter.checkout_copy(base, root / "baseline")
    st1, _ = adapter.run_tests(baseline, workers=4)
    st2, _ = adapter.run_tests(baseline, workers=4)
    stable = {t for t, s in st1.items() if s == "PASSED" and st2.get(t) == "PASSED"}
    dk = adapter.docker_stable(base, log)
    if dk is not None:
        stable &= dk
    log(f"baseline: {len(stable)} stable passing tests (local runs x2 and inside the task image)")

    cands = adapter.mutation_candidates(baseline)
    log(f"{len(cands)} mutation candidates across {len({c.file for c in cands})} files, "
        f"{len({c.op.split(':')[0] for c in cands})} operator families")
    # stratified sampling: round-robin over (file, operator family) buckets so one hot file can't dominate
    buckets = defaultdict(list)
    for c in cands:
        buckets[(c.file, c.op.split(":")[0])].append(c)
    for b in buckets.values():
        rng.shuffle(b)
    keys = sorted(buckets)
    rng.shuffle(keys)
    sample = []
    while len(sample) < n_candidates and any(buckets.values()):
        for k in keys:
            if buckets[k] and len(sample) < n_candidates:
                sample.append(buckets[k].pop())
    log(f"screening {len(sample)} sampled mutants with {jobs} parallel sandboxes")

    slots = [adapter.checkout_copy(base, root / f"slot{i}") for i in range(jobs)]
    free = list(range(jobs))
    lock = threading.Lock()

    def screen(m):
        with lock:
            i = free.pop()
        try:
            slot = slots[i]
            _mutated_copy(adapter, base, slot, m)
            status, out = adapter.run_tests(slot, fail_fast=True, workers=2, timeout=240)
            if out == "TIMEOUT":
                return m, None
            if not any(s in ("FAILED", "ERROR") for s in status.values()):
                return m, None
            status, out = adapter.run_tests(slot, workers=2, timeout=300)
            if out == "TIMEOUT":
                return m, None
            status2, _ = adapter.run_tests(slot, workers=2, timeout=300)   # determinism check
            return m, (status, status2)
        finally:
            with lock:
                free.append(i)

    killed = []
    with ThreadPoolExecutor(jobs) as ex:
        for m, res in ex.map(screen, sample):
            if res is None:
                continue
            st, st2 = res
            f2p = sorted(t for t in stable if st.get(t) in ("FAILED", "ERROR"))
            f2p_b = sorted(t for t in stable if st2.get(t) in ("FAILED", "ERROR"))
            if f2p != f2p_b or not (1 <= len(f2p) <= MAX_F2P):
                continue
            p2p = sorted(t for t in stable if st.get(t) == "PASSED")
            killed.append((m, f2p, p2p))
    log(f"{len(killed)}/{len(sample)} mutants produced a small, deterministic, test-detectable bug")
    chosen = select(killed, max_tasks)
    log(f"selected {len(chosen)} diverse bugs: " + str(Counter(m.op.split(':')[0] for m, *_ in chosen)))

    specs = [build_spec(adapter, base, slots[0], m, f2p, p2p) for m, f2p, p2p in chosen]
    shutil.rmtree(root / "slot0", ignore_errors=True)
    return specs


def select(killed, max_tasks):
    """Diversity gate: one task per function, no duplicate failing-test sets, balanced by file and operator."""
    seen_funcs, seen_f2p, per_file, per_op = set(), set(), Counter(), Counter()
    ordered = sorted(killed, key=lambda x: (len(x[1]), x[0].key))
    chosen = []
    for round_ in range(4):
        for m, f2p, p2p in ordered:
            if len(chosen) >= max_tasks:
                return chosen
            fam = m.op.split(":")[0]
            fkey = (m.file, m.func)
            if fkey in seen_funcs or tuple(f2p) in seen_f2p:
                continue
            if per_file[m.file] > round_ + 1 or per_op[fam] > round_ + 1:
                continue
            seen_funcs.add(fkey)
            seen_f2p.add(tuple(f2p))
            per_file[m.file] += 1
            per_op[fam] += 1
            chosen.append((m, f2p, p2p))
    return chosen


def failure_excerpt(adapter, wd, f2p, limit=3):
    status, out = adapter.run_tests(wd, ids=f2p[:limit], tb="line", workers=1)
    if hasattr(adapter, "excerpt_from"):
        return adapter.excerpt_from(out, wd)[:limit]
    lines = []
    for ln in out.splitlines():
        m = re.match(r"^(?:/\S+?|\S+?\.py):\d+: (.*)$", ln.strip())
        if m:
            lines.append(m.group(1).strip()[:300])
    return lines[:limit]


def build_spec(adapter, base, wd, m, f2p, p2p) -> TaskSpec:
    sh(["git", "checkout", "-q", "--", "."], cwd=wd)
    _mutated_copy(adapter, base, wd, m)
    setup_patch = sh(["git", "diff", "--no-color"], cwd=wd).stdout
    solution_patch = sh(["git", "diff", "--no-color", "-R"], cwd=wd).stdout
    excerpt = failure_excerpt(adapter, wd, f2p)
    sh(["git", "checkout", "-q", "--", "."], cwd=wd)
    tid = f"{adapter.name}-bugfix-" + hashlib.sha1((base + m.key).encode()).hexdigest()[:6]
    shown = f2p[:6]
    hint = getattr(adapter, "run_hint", "")
    instruction = (
        f"# Bug report: regression in `{adapter.name}`\n\n"
        f"The repository in `/app` (checked out at upstream commit `{base[:12]}`) contains a regression. "
        f"Part of the project's own test-suite now fails.\n\n"
        f"## Symptoms\n\nThese tests fail ({len(f2p)} in total{', first ' + str(len(shown)) if len(f2p) > len(shown) else ''}):\n\n"
        + "\n".join(f"- `{t}`" for t in shown) + "\n\n"
        + ("Observed error messages:\n\n" + "\n".join(f"- `{e}`" for e in excerpt) + "\n\n" if excerpt else "")
        + "## What to do\n\nFind the root cause in the library source and fix it so that the failing "
        "tests pass again and **all other tests keep passing**. Do not edit test files "
        "(the test-suite is restored from a pristine copy before grading), and do not special-case test inputs.\n"
        + (f"\n{hint}\n" if hint else "")
    )
    return TaskSpec(
        id=tid, repo=adapter.name, base_commit=base, kind="bugfix",
        title=f"Fix regression in {m.func} ({m.file})", instruction=instruction,
        setup_patch=setup_patch, solution_patch=solution_patch, f2p=f2p, p2p=p2p,
        meta={"generator": "mutation-mining", "operator": m.op, "file": m.file, "function": m.func,
              "line": m.line, "ai_generated_reference": False,
              "note": "reference patch is the exact inverse of an automatically injected mutation"})

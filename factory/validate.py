"""Validation matrix + mutation testing. Evidence that a task is well-posed, not just plausible.

 A  baseline (unmodified upstream commit): every pass_to_pass test passes.
 B  baseline + the task's new tests:       every fail_to_pass test fails, regressions still pass.
 C  + reference patch:                      everything passes (reference implementation is valid).
 D  reference patch removed again:          fail_to_pass fails again (tests truly depend on the feature).
 E  mutation testing: deliberately break the reference implementation; the new tests must notice.
"""
from __future__ import annotations

import json
import random
import re
import shutil
import time

from .adapters import WORK, Adapter, sh
from .spec import ROOT, TaskSpec

MIN_MUTATION_SCORE = 0.6


def added_lines(patch: str) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    cur, ln = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            cur = re.sub(r"^[ab]/", "", line[4:].strip())
            out.setdefault(cur, set())
        elif line.startswith("@@"):
            ln = int(re.search(r"\+(\d+)", line).group(1)) - 1
        elif cur and line.startswith("+") and not line.startswith("+++"):
            ln += 1
            out[cur].add(ln)
        elif cur and not line.startswith("-"):
            ln += 1
    return out


def feature_test_files(spec: TaskSpec) -> list[str]:
    return sorted(spec.extra_tests)


def mutation_test(adapter: Adapter, wd, spec: TaskSpec, limit: int = 30, seed: int = 7, log=print) -> dict:
    """Mutate only the lines the reference patch added; the new tests must kill the mutants."""
    lines = added_lines(spec.solution_patch)
    cands = []
    for m in adapter.mutation_candidates(wd):
        if m.line in lines.get(m.file, ()):
            cands.append(m)
    random.Random(seed).shuffle(cands)
    cands = cands[:limit]
    killed, survived = 0, []
    for m in cands:
        p = wd / m.file
        orig = p.read_bytes()
        p.write_bytes(m.apply(orig))
        try:
            st, out = adapter.run_tests(wd, ids=feature_test_files(spec), workers=0, timeout=180)
        finally:
            p.write_bytes(orig)
        if out == "TIMEOUT" or any(s in ("FAILED", "ERROR") for s in st.values()) or not st:
            killed += 1
        else:
            survived.append({"file": m.file, "line": m.line, "op": m.op})
    n = len(cands)
    return {"mutants": n, "killed": killed, "score": round(killed / n, 3) if n else None, "survivors": survived}


def validate_bugfix(adapter: Adapter, spec: TaskSpec, log=print, save=True) -> dict:
    """Matrix for mined bug-fix tasks (the starting state carries a setup patch):
       A baseline green | B start state: f2p FAIL, p2p PASS | C + reference patch: all PASS |
       D reference patch removed again: f2p FAIL."""
    wd = adapter.checkout_copy(spec.base_commit, WORK / adapter.name / f"val-{spec.id}")
    res = {"id": spec.id, "repo": spec.repo, "base_commit": spec.base_commit, "checks": {}, "problems": []}

    def stage(name, st, f2p_pass, p2p_pass):
        b1 = [t for t in spec.f2p if (st.get(t) == "PASSED") != f2p_pass]
        b2 = [t for t in spec.p2p if (st.get(t) == "PASSED") != p2p_pass]
        res["checks"][name] = {"pass": not b1 and not b2, "f2p_unexpected": b1[:8], "p2p_unexpected": b2[:8],
                               "f2p_expected": "pass" if f2p_pass else "fail"}
        log(f"  {name}: {'ok' if not b1 and not b2 else 'FAIL'}")

    st, _ = adapter.run_tests(wd)
    stage("A_baseline_suite_green", st, True, True)
    adapter.apply_patch(wd, spec.setup_patch)
    st, _ = adapter.run_tests(wd)
    stage("B_start_state_fails", st, False, True)
    adapter.apply_patch(wd, spec.solution_patch)
    st, _ = adapter.run_tests(wd)
    stage("C_reference_passes", st, True, True)
    adapter.apply_patch(wd, spec.solution_patch, reverse=True)
    st, _ = adapter.run_tests(wd)
    stage("D_removing_fix_fails_again", st, False, True)
    res["valid"] = all(c["pass"] for c in res["checks"].values())
    res["f2p"], res["p2p_count"] = len(spec.f2p), len(spec.p2p)
    res["validated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    if save:
        out_dir = ROOT / "evidence" / spec.repo
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{spec.id}.local.json").write_text(json.dumps(res, indent=1))
    shutil.rmtree(wd, ignore_errors=True)
    return res


def validate(adapter: Adapter, spec: TaskSpec, log=print, mutation=True, save=True) -> dict:
    if spec.setup_patch:
        return validate_bugfix(adapter, spec, log, save)
    wd = adapter.checkout_copy(spec.base_commit, WORK / adapter.name / f"val-{spec.id}")
    res = {"id": spec.id, "repo": spec.repo, "base_commit": spec.base_commit, "checks": {}, "problems": []}
    bad = lambda st, ids, want_pass: [t for t in ids if (st.get(t) == "PASSED") != want_pass]

    def stage(name, st, f2p_pass, p2p_pass):
        b1, b2 = bad(st, spec.f2p, f2p_pass), bad(st, spec.p2p, p2p_pass)
        ok = not b1 and not b2
        res["checks"][name] = {"pass": ok, "f2p_unexpected": b1[:8], "p2p_unexpected": b2[:8],
                               "f2p_expected": "pass" if f2p_pass else "fail"}
        if not ok:
            res["problems"].append(f"{name}: f2p unexpected={b1[:5]} p2p unexpected={b2[:5]}")
        log(f"  {name}: {'ok' if ok else 'FAIL'}")
        return ok

    try:
        st, _ = adapter.run_tests(wd)
        stage("A_baseline_regressions_pass", {**st, **{t: "FAILED" for t in spec.f2p}}, False, True)
        adapter.write_files(wd, spec.extra_tests)
        st, out = adapter.run_tests(wd, tb="line")
        stage("B_new_tests_fail_on_baseline", st, False, True)
        adapter.apply_patch(wd, spec.solution_patch)
        st, out = adapter.run_tests(wd, tb="short")
        okc = stage("C_reference_makes_all_pass", st, True, True)
        if not okc:
            res["problems"].append("pytest output with reference applied:\n" + out[-2500:])
        st2, _ = adapter.run_tests(wd)
        res["checks"]["C2_deterministic_rerun"] = {"pass": st2 == st or all(st2.get(t) == "PASSED" for t in spec.f2p + spec.p2p)}
        if mutation and okc:
            res["mutation"] = mutation_test(adapter, wd, spec, log=log)
            mu = res["mutation"]
            log(f"  E_mutation: {mu['killed']}/{mu['mutants']} killed (score {mu['score']})")
            if mu["mutants"] >= 3 and mu["score"] < MIN_MUTATION_SCORE:
                res["problems"].append(
                    "mutation score too low; these mutants of the reference implementation survived the new tests "
                    "(strengthen the tests so they would catch them): " + json.dumps(mu["survivors"][:10]))
        adapter.apply_patch(wd, spec.solution_patch, reverse=True)
        st, _ = adapter.run_tests(wd)
        stage("D_removing_feature_fails_again", st, False, True)
    finally:
        pass
    mu = res.get("mutation") or {}
    res["valid"] = all(c["pass"] for c in res["checks"].values()) and not any(
        "mutation score" in p for p in res["problems"]) and (mu.get("mutants", 0) < 3 or (mu.get("score") or 0) >= MIN_MUTATION_SCORE)
    res["f2p"], res["p2p_count"] = len(spec.f2p), len(spec.p2p)
    res["validated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    if save:
        out_dir = ROOT / "evidence" / spec.repo
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{spec.id}.local.json").write_text(json.dumps(res, indent=1))
    shutil.rmtree(wd, ignore_errors=True)
    return res

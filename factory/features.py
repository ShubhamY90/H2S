"""Track-1 generator: propose -> filter -> implement (+tests) -> write requirement -> review -> validate -> repair.

Every stage after the proposals is deterministic gating around the model calls: a task is only
emitted when the full validation matrix and the mutation-testing gate pass.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import llm
from .adapters import WORK, Adapter, sh
from .spec import ROOT, TaskSpec
from .validate import validate

PROPOSE_PROMPT = """You are helping build a benchmark of realistic software-engineering tasks.
You are inside a checkout of the open-source project `{repo}` at a fixed release commit. Explore it
(src/, docs/, tests/) and propose {n} DIFFERENT feature-development tasks, i.e. things a maintainer could
plausibly ask a contributor to build next. Rules:
- New features or changes to existing behaviour only. NO bug fixes, no refactors, no performance work.
- Must NOT already exist in this repo (check with Grep) - name the new public identifiers you would add.
- Each must be implementable in a few dozen to a couple hundred lines and fully testable with the repo's
  test runner: deterministic, no network, no credentials, no OS-specific behaviour, no new dependencies.
- Pairwise substantively different: different modules/areas and different behaviour or rules. Renaming or
  re-skinning one idea does not count. Spread over distinct areas of the library.
- Each needs 3-6 concrete, checkable behavioural rules, including edge cases and error behaviour.
- Nothing security-sensitive (no vulnerabilities, no exploits).
Reply with ONLY a JSON array, each element:
{{"slug": "short_snake_case", "title": "...", "area": "module or subsystem", "kind": "new-feature" | "behaviour-change",
  "summary": "2-3 sentences", "rules": ["...", "..."], "new_names": ["identifier that does not exist yet", "..."]}}"""

IMPLEMENT_PROMPT = """You are implementing one feature in the open-source project `{repo}` (current directory, an unmodified
release checkout) and writing its tests. Work ONLY in this directory.

FEATURE
Title: {title}
Area: {area}  ({kind})
Summary: {summary}
Rules (all must hold and be covered by tests):
{rules}
Names you should introduce: {new_names}

REQUIREMENTS
1. Implement the feature in the library source (not in tests). Keep the change focused and in the project's style;
   do not modify existing tests; do not add dependencies.
2. Write 5-12 new test functions in ONE new file `{test_file}` covering every rule, the edge cases and the error
   behaviour. {guidelines}
3. The new tests must FAIL on the original code and PASS with your implementation; all existing tests must keep passing.
   Run them (see helper above) and fix until green. Strong tests assert exact values/messages/types, so that a subtly
   wrong implementation would fail them.
4. Do not leave stray files (no scratch files, no caches). When done reply with one line: DONE.
{extra}"""

INSTRUCTION_PROMPT = """Write `instruction.md`: the complete requirement document handed to an engineer (or AI coding agent) who
must implement a feature in `{repo}`. It is the ONLY thing they will see; hidden tests will grade their work.

Inputs: the feature description, the reference implementation diff, and the hidden tests.
Rules for the document:
- Title, short motivation, then a precise "Requirements" section. Every behaviour, name, signature, default, return
  value, exception type and message that the hidden tests rely on MUST be stated explicitly and unambiguously
  (a competent engineer should be able to pass the tests from this document alone).
- Do NOT paste code from the reference diff or describe its internal structure; describe observable behaviour.
- Include 1-3 short usage examples (inputs and expected outputs) and an "Out of scope / constraints" section
  (existing behaviour must not change, no new dependencies, repo is at /app).
- Plain Markdown only. Output ONLY the document.
{feedback}
FEATURE: {title}
{summary}
Rules: {rules}

REFERENCE DIFF:
{diff}

HIDDEN TESTS:
{tests}"""

REVIEW_PROMPT = """You are auditing a benchmark task for fairness. Below are the requirement document an engineer will see
and the hidden tests that grade them. List every behaviour the tests assert that is NOT specified (or is ambiguous)
in the requirement document: exact names, signatures, defaults, error types, message text, ordering, edge cases.
Reply with ONLY JSON: {{"ok": true|false, "problems": ["..."]}}. ok is true only if a competent engineer who reads
only the document could not reasonably fail a test through a legitimate alternative interpretation.

REQUIREMENT DOCUMENT:
{instruction}

HIDDEN TESTS:
{tests}"""


def upstream_has(adapter: Adapter, name: str) -> bool:
    """Reject proposals whose new identifiers already exist at the baseline or upstream HEAD."""
    clone = adapter.ensure_clone()
    for ref in ("HEAD",):
        r = sh(["git", "grep", "-qwF", name, ref], cwd=clone, check=False)
        if r.returncode == 0:
            return True
    return False


def propose(adapter: Adapter, base: str, n: int, log=print) -> list[dict]:
    wd = adapter.checkout_copy(base, WORK / adapter.name / "propose")
    out = llm.ask(PROPOSE_PROMPT.format(repo=adapter.name, n=n), wd, tools="Read,Grep,Glob", max_turns=60)
    props = llm.extract_json(out)
    ok, seen_areas, seen_words = [], set(), []
    for p in props:
        if any(upstream_has(adapter, nm) for nm in p.get("new_names", []) if len(nm) > 3):
            log(f"  reject {p['slug']}: proposed name already exists upstream")
            continue
        words = set(re.findall(r"[a-z]{4,}", (p["title"] + " " + p["summary"]).lower()))
        if p["area"] in seen_areas or any(len(words & w) / max(len(words | w), 1) > 0.5 for w in seen_words):
            log(f"  reject {p['slug']}: not distinct enough (area/overlap)")
            continue
        seen_areas.add(p["area"])
        seen_words.append(words)
        ok.append(p)
    shutil.rmtree(wd, ignore_errors=True)
    return ok


def collect(adapter: Adapter, wd: Path, test_file: str):
    """Split the agent's work into reference patch (non-test files) and new tests."""
    sh(["git", "add", "-A"], cwd=wd)
    names = sh(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRD"], cwd=wd).stdout.split()
    modified_tests = [n for n in names if n.startswith(adapter.test_dir + "/") and n != test_file]
    if modified_tests:
        raise ValueError(f"agent touched other test files: {modified_tests}")
    junk = [n for n in names if re.search(r"(\.pyc|__pycache__|\.pytest_cache|\.egg-info|^\.)", n)]
    for j in junk:
        sh(["git", "rm", "-q", "--cached", "-f", "--", j], cwd=wd, check=False)
    patch = sh(["git", "diff", "--cached", "--no-color", "--", ".", f":(exclude){adapter.test_dir}"], cwd=wd).stdout
    tp = wd / test_file
    if not tp.exists():
        raise ValueError(f"agent did not create {test_file}")
    return patch, {test_file: tp.read_text()}


def stable_passing(adapter: Adapter, base: str) -> set[str]:
    dk = adapter.docker_stable(base)
    if dk is not None:
        return dk
    wd = adapter.checkout_copy(base, WORK / adapter.name / "stable")
    a, _ = adapter.run_tests(wd)
    b, _ = adapter.run_tests(wd)
    return {t for t, s in a.items() if s == "PASSED" and b.get(t) == "PASSED"}


def build_task(adapter: Adapter, base: str, prop: dict, stable: set[str], log=print, max_attempts=3) -> TaskSpec | None:
    slug = re.sub(r"[^a-z0-9_]", "", prop["slug"].lower())
    tid = f"{adapter.name}-feature-{slug.replace('_', '-')}"
    test_file = f"{adapter.new_test_prefix}{slug}.py"
    wd = adapter.checkout_copy(base, WORK / adapter.name / f"impl-{slug}")
    guidelines = adapter.guidelines.format(runner=adapter.runner)
    extra = ""
    spec = None
    for attempt in range(1, max_attempts + 1):
        log(f"[{slug}] attempt {attempt}: implementing")
        prompt = IMPLEMENT_PROMPT.format(
            repo=adapter.name, title=prop["title"], area=prop["area"], kind=prop["kind"], summary=prop["summary"],
            rules="\n".join(f"- {r}" for r in prop["rules"]), new_names=", ".join(prop.get("new_names", [])),
            test_file=test_file, guidelines=guidelines, extra=extra)
        tools = f"Read,Grep,Glob,Edit,Write,Bash({adapter.runner}:*)"
        llm.ask(prompt, wd, tools=tools, max_turns=80, timeout=2400)
        try:
            patch, tests = collect(adapter, wd, test_file)
        except ValueError as e:
            extra = f"\nPREVIOUS ATTEMPT PROBLEM: {e}\n"
            continue
        if not patch.strip():
            extra = "\nPREVIOUS ATTEMPT PROBLEM: no source change was made.\n"
            continue
        # figure out f2p / p2p from a validated run with the reference applied
        chk = adapter.checkout_copy(base, WORK / adapter.name / f"chk-{slug}")
        adapter.write_files(chk, tests)
        adapter.apply_patch(chk, patch)
        st, _ = adapter.run_tests(chk)
        shutil.rmtree(chk, ignore_errors=True)
        f2p = sorted(t for t, s in st.items() if s == "PASSED" and t.startswith(test_file + "::"))
        p2p = sorted(t for t in stable if st.get(t) == "PASSED")
        spec = TaskSpec(
            id=tid, repo=adapter.name, base_commit=base, kind=prop["kind"], title=prop["title"], instruction="",
            solution_patch=patch, f2p=f2p, p2p=p2p, extra_tests=tests,
            meta={"generator": "claude-code-cli (headless)", "area": prop["area"], "summary": prop["summary"],
                  "rules": prop["rules"], "ai_generated_reference": True, "attempts": attempt})
        if not f2p:
            extra = "\nPREVIOUS ATTEMPT PROBLEM: no new test passed with your implementation.\n"
            continue
        res = validate(adapter, spec, log=lambda m: log(f"[{slug}] {m}"))
        if res["valid"]:
            spec.meta["mutation"] = {k: res["mutation"][k] for k in ("mutants", "killed", "score")} if res.get("mutation") else {}
            break
        extra = "\nPREVIOUS ATTEMPT FAILED VALIDATION. Fix it (keep working in the current files):\n" + "\n".join(res["problems"])[:3500]
        spec = None
    shutil.rmtree(WORK / adapter.name / f"impl-{slug}", ignore_errors=True)
    if spec is None:
        log(f"[{slug}] gave up after {max_attempts} attempts")
        return None
    # requirement document, then fairness review loop
    test_src = "\n\n".join(tests.values())
    feedback = ""
    for rnd in range(3):
        doc = llm.ask(INSTRUCTION_PROMPT.format(
            repo=adapter.name, title=prop["title"], summary=prop["summary"], rules="; ".join(prop["rules"]),
            diff=spec.solution_patch[:30000], tests=test_src[:30000], feedback=feedback), ROOT, tools="Read", max_turns=3)
        doc = re.sub(r"^```(?:markdown|md)?\n|\n```\s*$", "", doc.strip())
        review = llm.extract_json(llm.ask(REVIEW_PROMPT.format(instruction=doc, tests=test_src[:30000]), ROOT, tools="Read", max_turns=3))
        spec.meta["instruction_review"] = {"rounds": rnd + 1, "ok": review.get("ok"), "problems": review.get("problems", [])}
        if review.get("ok"):
            break
        feedback = ("\nA reviewer found these behaviours tested but not specified; specify them explicitly:\n- "
                    + "\n- ".join(review.get("problems", [])[:12]) + "\n")
        log(f"[{slug}] instruction review round {rnd + 1}: {len(review.get('problems', []))} gaps")
    if not spec.meta["instruction_review"]["ok"]:
        log(f"[{slug}] rejected: instruction still leaves tested behaviour unspecified after 3 review rounds")
        spec.meta["rejected"] = "unresolved instruction gaps"
        return None
    spec.instruction = doc.strip() + "\n"
    return spec


def generate(adapter: Adapter, base: str, n_tasks: int, jobs: int = 3, log=print) -> list[TaskSpec]:
    log(f"proposing features for {adapter.name} @ {base[:12]}")
    props = propose(adapter, base, n_tasks + 4, log)
    log(f"{len(props)} distinct proposals survived filtering")
    stable = stable_passing(adapter, base)
    lock = threading.Lock()
    specs: list[TaskSpec] = []

    def work(p):
        try:
            s = build_task(adapter, base, p, stable, log)
        except Exception as e:  # keep the batch going; the failure is recorded
            log(f"[{p['slug']}] error: {e}")
            s = None
        if s:
            with lock:
                s.save(ROOT / "specs" / adapter.name)
                specs.append(s)
        return s

    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(work, props[: n_tasks + 3]))
    return specs

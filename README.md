# Task Factory: validated feature-development tasks in Harbor format

Innodata AI Hackathon, **Track 1 (Coding Task Factory)**.

The factory reads a local clone of a public repository pinned at a release commit and
**generates many different, verified feature-development tasks** in Harbor 0.25.x format
(`instruction.md`, `task.toml`, `environment/`, `solution/`, `tests/`). It is a pipeline, not a
set of hand-written tasks: one command produces the task packages and the evidence that each is valid.

| | |
|---|---|
| Repository used | [`pallets/click`](https://github.com/pallets/click) (Python, pytest) |
| Baseline commit | release tag `8.5.1` = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (full hash in every `task.toml` as `base_commit`) |
| Harbor | `0.25.0` (`pip install "harbor==0.25.*"`) |
| Task types | new features / changes to existing behaviour (no bug fixes; tasks start from the **unmodified** commit) |
| Sample output | `tasks/click/click-feature-*` (8 task packages), evidence in `evidence/` |

## How the pipeline works

```
repo @ base_commit
   │
   ▼  1 PROPOSE      Claude Code (headless) explores the repo, proposes feature ideas with 3-6 checkable rules
   │                 ├─ filter: new public names must not exist at baseline or upstream HEAD
   │                 └─ filter: distinct area + low word-overlap with already accepted ideas (variation gate)
   ▼  2 IMPLEMENT    Claude Code implements the feature and writes its tests in a scratch checkout
   │                 (only src changes + ONE new test file are accepted; existing tests may not be touched)
   ▼  3 VALIDATE     matrix A-D + mutation testing E (below); on failure the findings are fed back to step 2
   │                 (up to 3 attempts, including a "your tests let these mutants survive" round)
   ▼  4 WRITE SPEC   a second call writes instruction.md from the behaviour + tests, a third call audits it:
   │                 "which tested behaviours are NOT specified?" -> rewrite (up to 3 rounds)
   ▼  5 PACKAGE      Harbor task directory + Dockerfile at the exact commit + fail_to_pass / pass_to_pass lists
   ▼  6 HARBOR CHECK `harbor run -a nop` must score 0.0 and `-a oracle` must score 1.0
```

### Validation matrix (per task, `factory/validate.py`)

| Check | Meaning |
|---|---|
| A | baseline commit: all `pass_to_pass` tests pass (environment calibrated **inside the task's Docker image**) |
| B | baseline + new tests: every `fail_to_pass` test fails, regressions still pass |
| C | + reference patch: everything passes (and a re-run is deterministic) |
| D | reference patch removed again: feature tests fail again |
| E | **mutation testing**: the reference implementation's added lines are mutated (comparison flips, negated conditions, and/or swaps, off-by-one, dropped returns...). The new tests must kill at least 60% of mutants, otherwise the task is sent back for stronger tests |
| Harbor | `nop` = 0.0 (feature tests fail, regressions pass), `oracle` = 1.0 |

Reward in `tests/test.sh`: 0.0 if any regression test fails; otherwise the share of feature tests that pass (1.0 = feature complete).
The verifier restores a pristine copy of `tests/` before grading, so editing existing tests cannot help.

### Why this design

* **Reusable across repositories.** Everything language specific lives in `factory/adapters.py` (clone/checkout, how to run
  tests and parse results, Dockerfile, verifier, mutation operators). Stages 1-6 only talk to the adapter interface.
* **The model proposes, deterministic gates decide.** Nothing reaches `tasks/` unless the matrix and mutation gate pass;
  the model never grades its own work.
* **Fairness gate.** Hidden tests are only fair if the instruction specifies what they assert. The audit step finds
  gaps (names, defaults, messages, error types) and forces them into `instruction.md`.
* **Variation.** Different areas and behaviours are enforced at proposal time (not renaming): e.g. a regex parameter type,
  path extension filtering, choice prefix matching, mutually-exclusive options, command aliases, table formatting.

## Run it

Prerequisites: Docker running, Python 3.11+, git, the Claude Code CLI (`claude`) logged in.

```bash
python3 -m venv .venv && .venv/bin/pip install "harbor==0.25.*" pytest pytest-xdist
python3 -m venv work/pyenv && work/pyenv/bin/pip install pytest pytest-xdist   # local fast test env
git clone https://github.com/pallets/click repos/click

# generate 6 validated feature specs (propose -> implement -> validate -> instruction)
.venv/bin/python -m factory generate --repo click --base cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --tasks 6 --jobs 3
# turn specs into Harbor task packages
.venv/bin/python -m factory build --repo click
# re-run the local validation matrix + mutation testing on all specs
.venv/bin/python -m factory validate --repo click
# official Harbor checks
.venv/bin/harbor run -p tasks/click/<task> -a nop    -k 1 -o out --no-delete -y   # expect reward 0.0
.venv/bin/harbor run -p tasks/click/<task> -a oracle -k 1 -o out --no-delete -y   # expect reward 1.0
```

## Models and tools declared

* **Claude Code CLI (headless, `claude -p`)** generates the feature proposals, the reference implementations, the tests,
  the requirement documents and the instruction audits. Reference patches are therefore **AI-generated** (allowed by the
  organisers); correctness is established by the validation matrix and mutation testing, not by trust.
  Every `task.toml` carries `ai_generated_reference = true`.
* Harbor 0.25.0, Docker, pytest 9.2.0 / pytest-xdist 3.8.0, Python AST (own mutation operators), git.
* The pipeline is written in Python; every generated task runs with click's own language, dependencies and test runner.

## Layout

```
factory/          pipeline (features.py generate loop, validate.py matrix+mutation, mutate.py, package.py, adapters.py, llm.py, cli.py)
specs/<repo>/     language-neutral task specs the factory emitted
tasks/<repo>/     Harbor task packages (what the evaluator sees)
evidence/         validation logs: *.local.json (matrix + mutation), harbor/ (nop and oracle runs)
```

## Known limitations / honest notes

* The reference patches and tests are model-written; the mutation score (see each `task.toml`, `mutation_score`) is a
  strong signal, not a proof, that tests capture the full requirement.
* The shared-verifier lint warning from `harbor lint` is accepted: the verifier restores the pristine tests and runs in the
  task container.
* Manual edits: none were made to generated outputs.

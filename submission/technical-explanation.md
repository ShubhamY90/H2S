# Technical explanation

## Problem and approach
Hand-written benchmark tasks do not scale and are easy to get wrong. The factory treats task creation as a
pipeline with a generative front end (a coding model) and a deterministic back end (tests, Docker, Harbor).
A task is accepted only if machines can prove it is well-posed.

## Pipeline stages
1. **Propose**: the model explores the repo at the base commit and proposes feature ideas with 3-6 checkable rules.
   Filters: new public names must not exist at the baseline or in upstream HEAD ("generated features must not exist
   upstream"); each idea must sit in a different area and have low word overlap with accepted ideas.
2. **Implement**: the model writes the feature and its tests in a scratch checkout. Only source changes and one new
   test file are accepted; existing tests may not be modified.
3. **Validate** (`factory/validate.py`):
   - A: baseline commit, all pass_to_pass tests pass (calibrated inside the task's Docker image).
   - B: baseline plus the new tests, every fail_to_pass test fails and regressions still pass.
   - C: with the reference patch, everything passes, and a re-run is deterministic.
   - D: patch removed again, the feature tests fail again.
   - E: mutation testing. Lines added by the reference patch are mutated (comparison flips, negated conditions,
     and/or swaps, arithmetic sign, off-by-one constants, dropped return values, boolean constants). The new tests
     must kill at least 60% of mutants, otherwise findings are fed back to the model and tests are strengthened.
4. **Write and audit the requirement**: instruction.md is written from behaviour and tests; a separate audit call asks
   which tested behaviours are not specified, and the text is rewritten until the hidden tests are fair.
5. **Package**: Harbor task directory, Dockerfile that builds the repo at the exact commit, fail_to_pass and
   pass_to_pass lists, base_commit (40 characters) and licence in task.toml.
6. **Harbor check**: `harbor run -a nop` must give 0.0 and `-a oracle` 1.0.

## Design decisions and assumptions
- **Models propose, gates decide.** The model never grades its own work.
- **Environment calibration.** Tests are classified by running the baseline inside the task's Docker image, so no task
  depends on a test that only passes on the author's machine.
- **Anti-tampering.** The verifier restores a pristine copy of the tests before grading.
- **Reuse across repositories.** Everything language specific lives behind `factory/adapters.py` (clone, run tests,
  parse results, Dockerfile, verifier, mutation operators). A pytest adapter (click) and a vitest adapter (zod) exist;
  the submission samples use click only.
- **Assumption:** the chosen commit builds and passes its suite; the pipeline checks this and refuses otherwise.

## Task variation strategy
Variation is enforced at proposal time by area and behaviour, not by renaming. The 8 samples are: a regex parameter
type, path extension filtering, choice prefix matching, mutually exclusive options, command aliases, table
formatting, a count option with a maximum, and a help command decorator. They touch different modules and rules.

## Models, tools and reused components (declaration)

**AI models and coding agents**

| Tool | Version / model | Used for | Where |
|---|---|---|---|
| Claude Code CLI, headless mode (`claude -p`) | the CLI's default Claude model (the pipeline pins none; `factory/llm.py` accepts an optional `--model`) | (1) proposing feature ideas, (2) writing the reference implementation and the new tests, (3) writing instruction.md, (4) auditing instruction.md against the tests | `factory/llm.py`, `factory/features.py` |

- **Reference patches are AI-generated** (permitted by the organisers). Every `task.toml` carries `ai_generated_reference = true`.
- The model never decides acceptance. Validity is established only by the deterministic gates (matrix A-E, mutation testing, Harbor `nop` and `oracle`).
- The model is run with a restricted tool set: read-only tools for proposals and audits; edit access only inside a scratch checkout for implementation.
- The pipeline code itself was written with the help of a coding assistant and then run and tested by the team.
- **No generated output was edited by hand.** Rejected attempts are discarded, not patched.

**Non-AI tools and reused components**

| Component | Version | Purpose |
|---|---|---|
| Harbor | 0.25.0 | task format, `nop` / `oracle` validation runs |
| Docker | 29.x | isolated task environments |
| pytest, pytest-xdist | 9.2.0, 3.8.0 | click's own test runner |
| Python `ast`, own operators (`factory/mutate.py`) | stdlib | mutation testing of reference patches |
| git | 2.x | checkouts at the pinned commit, patch generation |
| pallets/click | 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) | the starting repository (BSD-3-Clause) |
| vitest, TypeScript compiler API (optional zod adapter) | 4.1.12, 5.5.4 | second language adapter; not used for the submitted samples |


## Limitations (honest notes)
- Model-written tests are validated by mutation score, a strong signal but not a proof of completeness.
- `harbor lint` reports a shared-verifier warning, accepted because the verifier restores the pristine tests.
- No generated output was edited by hand (see declaration above).

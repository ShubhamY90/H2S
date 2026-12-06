# Prototype brief and technologies (paste into the dashboard)

## Prototype brief

Task Factory is an automated pipeline for Track 1 (Coding Task Factory). Given a local clone of `pallets/click`
pinned at release 8.5.1 (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), one command generates realistic
feature-development tasks and proves each one is valid before it is accepted.

For every task the factory proposes a feature, writes a reference implementation and tests, and then runs a
deterministic validation matrix: the existing 2,433 tests pass on the unmodified commit; the new tests fail on it;
they pass with the reference patch; they fail again when the patch is removed; and mutation testing shows the new
tests catch at least 60% of deliberately broken versions of the solution. A fairness audit rejects tasks whose hidden
tests check behaviour the requirement does not state. Only tasks that pass every gate are written as Harbor 0.25.x
packages (instruction.md, task.toml, environment/, solution/, tests/ with fail_to_pass.json and pass_to_pass.json).

Result: 8 task packages across different areas of click (types, options, groups, decorators, formatting). Harbor
`nop` scores 0.0 and `oracle` scores 1.0 on all 8, mutation kill rates are 86% to 100%, and the results reproduce
from a fresh clone. Repository-specific code sits behind an adapter interface, so the pipeline is reusable
(a second adapter exists for zod).

## Technologies used

Python 3 (pipeline), Harbor 0.25.0, Docker, git, pytest and pytest-xdist (click's own test runner), Python `ast`
(own mutation operators), Claude Code CLI in headless mode (feature proposals, reference code, tests and requirement
text; declared in the technical explanation). Optional: TypeScript compiler API and vitest for the zod adapter.

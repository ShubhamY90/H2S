# Prototype brief and technologies (paste into the dashboard)

## Prototype brief

An automated Coding Task Factory for Track 1. Given a local clone of `pallets/click` pinned at release
commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (8.5.1), one command proposes realistic feature-development
tasks, implements a reference solution and tests for each, and keeps only the tasks that survive a deterministic
validation matrix: existing tests pass on the unmodified commit, new tests fail before the patch and pass after it,
removing the patch makes them fail again, and mutation testing shows the new tests catch deliberately broken versions
of the solution. Survivors are written as Harbor 0.25.x task packages (instruction.md, task.toml, environment/,
solution/, tests/ with fail_to_pass.json and pass_to_pass.json). The model proposes; deterministic gates decide.
A variation gate and an instruction-audit step keep tasks different from each other and fair to the solver.
Sample output: 8 task packages, each with Harbor `nop` = 0.0 and `oracle` = 1.0.

## Technologies used

Python 3 (pipeline), Harbor 0.25.0, Docker, git, pytest / pytest-xdist (click's own runner),
Python `ast` (own mutation operators), Claude Code CLI in headless mode (proposals, reference code, tests,
requirement text, instruction audit). Optional second adapter: TypeScript/vitest for `colinhacks/zod`.

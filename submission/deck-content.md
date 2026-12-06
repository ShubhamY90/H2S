# Deck content (paste into the official template, one section per slide)

Use the mandatory official PowerPoint template from the dashboard (Resources). The content below is ready to paste.

1. **Title**: Task Factory: provably valid feature tasks for AI coding agents. Track 1, Coding Task Factory. Team name, members.
2. **Problem**: Benchmarks need a steady supply of realistic, verifiable coding tasks. Hand-writing does not scale, and an
   unverified task (wrong tests, leaked answers, unfair spec) gives misleading scores.
3. **Our approach**: A pipeline, not a task list. The model proposes and implements; deterministic gates (tests, Docker, Harbor,
   mutation testing) decide what is accepted.
4. **Input and output**: Input: local clone of `pallets/click` at `cf19179e8e2f...` (8.5.1). Output: Harbor 0.25.x task packages
   (instruction.md, task.toml, environment/, solution/, tests/ with fail_to_pass.json and pass_to_pass.json).
5. **Pipeline diagram**: propose, implement, validate (matrix A-E), write and audit spec, package, Harbor nop/oracle check.
6. **Validation matrix**: A baseline green; B new tests fail before; C pass after; D fail again when removed; E mutation
   score at least 60%. Harbor: nop = 0.0, oracle = 1.0.
7. **Evidence**: table of the 8 samples: fail_to_pass count, pass_to_pass count (2,433), mutation kill rate (for example 12/14, 27/28, 19/19),
   Harbor rewards 0.0 and 1.0 for every task.
8. **Variation**: regex parameter type, path extension filter, choice prefix match, mutually exclusive options, command aliases,
   table formatting, count option maximum, help command decorator. Different modules and rules; variation enforced at proposal time.
9. **Engineering judgment**: environment calibration inside Docker, pristine-test restore, fairness audit of instructions,
   mutation-testing feedback loop, adapter interface for other repos (zod/vitest adapter included).
10. **Models, tools and honesty**: Claude Code CLI (headless), Harbor 0.25.0, Docker, pytest, own AST mutation operators.
    Reference patches are AI-generated and flagged `ai_generated_reference = true`. No manual edits to outputs. Known limitations.
11. **Practical impact**: compare models on a real codebase, train coding agents, track quality over time; fresh tasks reduce training-data leakage.
12. **How to run and links**: repo URL, demo video URL, three commands (generate, build, validate), contact.

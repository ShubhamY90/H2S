# Demo video script (target 6-8 minutes)

Record the terminal full screen. Have Docker running and the repo cloned beforehand.

| Time | Show | Say |
|---|---|---|
| 0:00 | Title slide | Team, track (Coding Task Factory), repo `pallets/click` at 8.5.1. One sentence: "A pipeline that generates feature tasks and proves each one is valid." |
| 0:30 | Slide: pipeline diagram | Propose -> implement -> validate -> write spec -> package -> Harbor check. "The model proposes; deterministic gates decide." |
| 1:30 | Terminal: `git -C repos/click rev-parse HEAD` | Pinned baseline commit, full 40-character hash, unmodified checkout. |
| 2:00 | Run the factory: `.venv/bin/python -m factory generate --repo click --base cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 --tasks 2 --jobs 2` (use a short run, or show a prerecorded one if it takes long; say so) | Show the proposals, the variation filter, and a failed attempt being sent back for stronger tests. |
| 3:30 | Open one finished task folder, e.g. `tasks/click/click-feature-regex-param-type` | instruction.md (the only file the solver sees), solution patch, tests with fail_to_pass.json / pass_to_pass.json, task.toml with base_commit and licence. |
| 4:30 | Validation evidence: `cat evidence/click/click-feature-regex-param-type.local.json` | Walk the matrix A-D, then mutation testing: killed vs survived mutants. |
| 5:30 | Harbor: `harbor run -p tasks/click/click-feature-regex-param-type -a nop -k 1 -o out --no-delete -y`, then `-a oracle` | nop = 0.0 (feature tests fail, regressions pass), oracle = 1.0. |
| 6:30 | `ls tasks/click` and a one-line table of the 8 tasks | Variation: different modules and rules, not rewording. |
| 7:15 | Slide: limitations and reuse | Adapter interface (click pytest, zod vitest). Honest notes: model-written tests judged by mutation score; no manual edits to outputs. |
| 7:45 | End | Repo link and where to find the evidence. |

Tips: run `factory validate --repo click --only <task>` live instead of `generate` if time is short; disclose when anything is pre-recorded.

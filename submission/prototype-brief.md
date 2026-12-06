# Prototype brief (dashboard limit: 1024 characters)

Task Factory turns a real repository into validated feature-development tasks. Given pallets/click pinned at release 8.5.1 (cf19179e8e2fd54c601378cec9e0d21bb12b6fb1), one command proposes features, writes reference patches and tests, and keeps a task only if every gate passes: existing tests pass on the unmodified commit; new tests fail before the patch and pass after it; they fail again when it is removed; mutation testing catches 60%+ of broken solutions; and a fairness audit confirms the requirement states what the hidden tests check. Output: Harbor 0.25.x packages. Result: 8 tasks across types, options, groups, decorators and formatting; Harbor nop = 0.0 and oracle = 1.0 on all 8; mutation kill rate 86-100%; reproducible from a fresh clone. Repo-specific code sits behind an adapter, so the pipeline is reusable (zod adapter included).

<!-- 849 characters -->

# Technologies used

Python 3, Harbor 0.25.0, Docker, git, pytest, Python ast (own mutation operators), Claude Code CLI headless (proposals, reference code, tests, requirements; declared in technical explanation), TypeScript API and vitest (zod adapter).

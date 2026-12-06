"""Adapter for colinhacks/zod (TypeScript, vitest). Everything zod-specific lives here."""
from __future__ import annotations

import gzip
import json
import os
import subprocess
from pathlib import Path

from .adapters import REPOS, ROOT, WORK, Adapter, sh

TOOLS = WORK / "zodtools"
PINS = {"vitest": "4.1.12", "vite": "7.3.8", "typescript": "5.5.4"}

VITEST_CONFIG = """import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Task-factory config: runs the zod package tests without type-check mode (tsc) or the compile project.
const __dirname = dirname(fileURLToPath(import.meta.url));
export default defineConfig({
  resolve: { conditions: ["@zod/source", "default"], externalConditions: ["@zod/source", "default"] },
  ssr: { resolve: { conditions: ["@zod/source", "default"], externalConditions: ["@zod/source", "default"] } },
  test: {
    watch: false,
    isolate: true,
    silent: true,
    include: ["packages/zod/src/**/*.test.ts"],
    setupFiles: [resolve(__dirname, "scripts/fail-on-console.ts")],
    typecheck: { enabled: false },
  },
});
"""

CHECK_MJS = r'''// Verifier: run vitest, compare against the task's fail-to-pass / pass-to-pass sets.
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const out = process.argv[2];
const here = dirname(fileURLToPath(import.meta.url));
const lines = (s) => s.split("\n").filter(Boolean);
const f2p = lines(readFileSync(join(here, "f2p.txt"), "utf8"));
const p2p = lines(gunzipSync(readFileSync(join(here, "p2p.txt.gz"))).toString("utf8"));
const json = "/tmp/vitest-result.json";
const r = spawnSync("/node_modules/.bin/vitest", ["run", "--config", "vitest.factory.config.ts", "--reporter=json",
  `--outputFile=${json}`], { cwd: "/app", encoding: "utf8" });
const status = {};
if (existsSync(json)) {
  for (const f of JSON.parse(readFileSync(json, "utf8")).testResults) {
    const rel = f.name.replace(/^\/app\//, "");
    for (const a of f.assertionResults) {
      const id = `${rel}::${a.fullName}`;
      if (a.status === "failed" || status[id] === "failed") status[id] = "failed";
      else status[id] = a.status;
    }
  }
}
const badF = f2p.filter((t) => status[t] !== "passed");
const badP = p2p.filter((t) => status[t] !== "passed");
mkdirSync(out, { recursive: true });
const report = { f2p_total: f2p.length, f2p_failed: badF, p2p_total: p2p.length, p2p_failed: badP.slice(0, 50),
  p2p_failed_count: badP.length, vitest_exit: r.status };
writeFileSync(join(out, "report.json"), JSON.stringify(report, null, 1));
const ok = !badF.length && !badP.length && Object.keys(status).length > 0;
writeFileSync(join(out, "reward.txt"), ok ? "1" : "0");
console.log(JSON.stringify({ ...report, f2p_failed: badF.slice(0, 10), p2p_failed: badP.slice(0, 10) }, null, 1));
'''

TEST_SH = """#!/bin/bash
# Verifier entrypoint. Restores the pristine tests (editing them cannot help), adds the task's own
# extra tests (feature tasks), runs the suite with vitest and writes the reward.
set -uo pipefail
mkdir -p /logs/verifier
cd /app
(cd /opt/pristine && find . -name '*.test.ts' | while read f; do mkdir -p "$(dirname "/app/$f")"; cp "$f" "/app/$f"; done)
if [ -d /tests/extra_tests ]; then cp -r /tests/extra_tests/. /app/; fi
node /tests/check.mjs /logs/verifier
"""

EXCLUDE_DIRS = ("/tests/", "/__tests__/")


class ZodAdapter(Adapter):
    run_hint = ("Run the tests with `cd /app && /node_modules/.bin/vitest run --config vitest.factory.config.ts "
                "<test-file>`.")

    # ---- environment ---------------------------------------------------
    @staticmethod
    def ensure_toolchain() -> Path:
        """One shared vitest/vite/typescript install; copies find it as a parent node_modules."""
        if not (TOOLS / "node_modules" / ".bin" / "vitest").exists():
            TOOLS.mkdir(parents=True, exist_ok=True)
            (TOOLS / "package.json").write_text('{"name":"zod-toolchain","private":true}\n')
            sh(["npx", "-y", "pnpm@10", "add", "--ignore-scripts"] + [f"{k}@{v}" for k, v in PINS.items()],
               cwd=TOOLS, timeout=900)
        link = WORK / "zod" / "node_modules"
        if not link.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to("../zodtools/node_modules")
        return TOOLS

    def prepare(self, wd: Path) -> None:
        self.ensure_toolchain()
        (wd / "vitest.factory.config.ts").write_text(VITEST_CONFIG)

    # ---- running tests -------------------------------------------------
    @staticmethod
    def parse_json(path: Path, strip: str) -> dict:
        status = {}
        if not path.exists():
            return status
        for f in json.loads(path.read_text())["testResults"]:
            rel = f["name"].replace(strip, "", 1)
            for a in f["assertionResults"]:
                tid = f"{rel}::{a['fullName']}"
                st = "FAILED" if a["status"] == "failed" or status.get(tid) == "FAILED" else (
                    "PASSED" if a["status"] == "passed" else a["status"].upper())
                status[tid] = st
        return status

    def run_tests(self, wd, fail_fast=False, ids=None, tb="no", timeout=600, workers=None):
        res = wd / "vitest-result.json"
        res.unlink(missing_ok=True)
        files = sorted({i.split("::")[0] for i in ids}) if ids else []
        cmd = [str(WORK / "zod" / "node_modules" / ".bin" / "vitest"), "run", "--config", "vitest.factory.config.ts",
               "--reporter=json", f"--outputFile={res}"]
        if workers:
            cmd.append(f"--maxWorkers={workers}")
        if fail_fast:
            cmd.append("--bail=1")
        cmd += files
        try:
            r = sh(cmd, cwd=wd, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return {}, "TIMEOUT"
        status = self.parse_json(res, str(wd) + "/")
        if ids:
            status = {k: v for k, v in status.items() if k in set(ids)} if tb == "no" else status
        out = ""
        if tb != "no" and res.exists():       # failure messages, one per line, for instruction building
            for f in json.loads(res.read_text())["testResults"]:
                for a in f["assertionResults"]:
                    if a["status"] == "failed" and a["failureMessages"]:
                        out += "FAILMSG " + a["failureMessages"][0].splitlines()[0] + "\n"
        return status, out or r.stdout

    def excerpt_from(self, out, wd):
        return [l[len("FAILMSG "):].strip()[:300] for l in out.splitlines() if l.startswith("FAILMSG ")]

    def docker_run_tests(self, tag):
        r = sh(["docker", "run", "--rm", tag, "bash", "-c",
                "cd /app && /node_modules/.bin/vitest run --config vitest.factory.config.ts --reporter=json "
                "--outputFile=/tmp/r.json >/dev/null 2>&1; cat /tmp/r.json"], check=False, timeout=1800)
        return {}, r.stdout

    def docker_status(self, tag):
        _, out = self.docker_run_tests(tag)
        p = WORK / "zod" / "docker-result.json"
        p.write_text(out)
        return self.parse_json(p, "/app/")

    # ---- mutation ------------------------------------------------------
    def mutation_candidates(self, wd):
        from .mutate import Mutation
        files = []
        for g in self.source_globs:
            for p in sorted(wd.glob(g)):
                rel = p.relative_to(wd).as_posix()
                if p.suffix == ".ts" and not rel.endswith((".test.ts", ".d.ts")) and not any(
                        d in "/" + rel for d in EXCLUDE_DIRS):
                    files.append(rel)
        r = sh(["node", str(ROOT / "factory" / "ts_mutate.mjs"), str(TOOLS / "node_modules" / "typescript"),
                str(wd)] + files, timeout=300)
        return [Mutation(file=m["file"], op=m["op"], line=m["line"], func=m["func"], start=m["start"],
                         end=m["end"], new=m["new"].encode()) for m in json.loads(r.stdout)]

    # ---- packaging -----------------------------------------------------
    def dockerfile(self, spec, has_setup_patch):
        pins = " ".join(f"{k}@{v}" for k, v in PINS.items())
        setup = ("COPY setup.patch /tmp/setup.patch\nRUN patch -p1 < /tmp/setup.patch && rm /tmp/setup.patch\n"
                 if has_setup_patch else "")
        return f"""FROM node:24-slim

RUN apt-get update && apt-get install -y --no-install-recommends git patch ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Test toolchain (pinned). Lives in /opt/tools and is found through the /node_modules symlink.
RUN npm install -g pnpm@10 && mkdir /opt/tools && cd /opt/tools && echo '{{"name":"tools","private":true}}' > package.json \\
    && pnpm add --ignore-scripts {pins} && ln -s /opt/tools/node_modules /node_modules

WORKDIR /app
# Baseline: exact upstream commit the task is defined against.
RUN git init -q . \\
    && git remote add origin {self.url}.git \\
    && git fetch -q --depth 1 origin {spec.base_commit} \\
    && git checkout -q FETCH_HEAD \\
    && rm -rf .git
# Pristine copy of the test files, used by the verifier to undo any tampering.
RUN mkdir /opt/pristine && find . -name '*.test.ts' -not -path './node_modules/*' | while read f; do mkdir -p "/opt/pristine/$(dirname "$f")"; cp "$f" "/opt/pristine/$f"; done
COPY vitest.factory.config.ts /app/vitest.factory.config.ts
{setup}RUN git init -q . && git add -A \\
    && git -c user.name=task -c user.email=task@example.com commit -qm "Task starting state"
"""

    def environment_files(self, spec):
        return {"vitest.factory.config.ts": VITEST_CONFIG}

    def verifier_files(self, spec):
        files = {"check.mjs": CHECK_MJS.encode(),
                 "f2p.txt": ("\n".join(spec.f2p) + "\n").encode(),
                 "p2p.txt.gz": gzip.compress(("\n".join(spec.p2p) + "\n").encode(), mtime=0)}
        for rel, content in spec.extra_tests.items():
            files["extra_tests/" + rel] = content.encode()
        return files

    def test_sh(self):
        return TEST_SH


def make() -> ZodAdapter:
    return ZodAdapter(
        name="zod", url="https://github.com/colinhacks/zod", language="typescript", license="MIT",
        source_globs=["packages/zod/src/v4/core/*.ts", "packages/zod/src/v4/classic/*.ts",
                      "packages/zod/src/v4/mini/*.ts"],
        test_dir="packages/zod/src", docker_image="node:24-slim")

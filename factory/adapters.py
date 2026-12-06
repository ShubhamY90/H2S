"""Repository adapters: everything that is repo/language specific lives here.

The rest of the factory (mining, selection, packaging, validation) only talks to the
`Adapter` interface, which is what makes the pipeline reusable across repositories.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .spec import ROOT

REPOS = ROOT / "repos"
WORK = ROOT / "work"

STATUS_RE = re.compile(r"^(PASSED|FAILED|ERROR) (\S.*?)(?: - .*)?$")


def sh(cmd, cwd=None, env=None, timeout=900, check=True, input=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, input=input)
    if check and r.returncode != 0:
        raise RuntimeError(f"command failed: {cmd}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return r


@dataclass
class Adapter:
    name: str
    url: str
    language: str
    license: str
    source_globs: list[str]      # files eligible for mutation / feature work
    test_dir: str
    docker_image: str

    # ---- repo handling -------------------------------------------------
    @property
    def clone_dir(self) -> Path:
        return REPOS / self.name

    def ensure_clone(self) -> Path:
        if not self.clone_dir.exists():
            REPOS.mkdir(exist_ok=True)
            sh(["git", "clone", "-q", self.url, str(self.clone_dir)], timeout=900)
        return self.clone_dir

    def checkout_copy(self, base_commit: str, dest: Path) -> Path:
        """Fresh working copy of the repo at base_commit (cheap local clone)."""
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        sh(["git", "clone", "-q", "--local", str(self.ensure_clone()), str(dest)])
        sh(["git", "checkout", "-q", base_commit], cwd=dest)
        self.prepare(dest)
        return dest

    def prepare(self, wd: Path) -> None:  # hook: make a working copy runnable
        pass

    def apply_patch(self, wd: Path, patch: str, reverse: bool = False) -> None:
        args = ["git", "apply", "--whitespace=nowarn"] + (["-R"] if reverse else []) + ["-"]
        sh(args, cwd=wd, input=patch)

    def write_files(self, wd: Path, files: dict[str, str]) -> None:
        for rel, content in files.items():
            p = wd / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)

    def docker_stable(self, base_commit: str, log=print) -> set[str] | None:
        """Run the *baseline* inside the task's Docker image; tests that pass there are the only ones
        a task may rely on (local-only passes, e.g. env- or version-dependent tests, are dropped)."""
        import json
        from types import SimpleNamespace
        cache = WORK / self.name / f"docker_stable_{base_commit[:12]}.json"
        if cache.exists():
            return set(json.loads(cache.read_text()))
        if sh(["docker", "info"], check=False).returncode != 0:
            log("docker unavailable: skipping environment calibration")
            return None
        ctx = WORK / self.name / "calib"
        shutil.rmtree(ctx, ignore_errors=True)
        ctx.mkdir(parents=True)
        calib = SimpleNamespace(base_commit=base_commit)
        (ctx / "Dockerfile").write_text(self.dockerfile(calib, False))
        for rel, content in getattr(self, "environment_files", lambda sp: {})(calib).items():
            (ctx / rel).write_text(content)
        tag = f"factory-{self.name}-base:{base_commit[:12]}"
        sh(["docker", "build", "-q", "-t", tag, str(ctx)], timeout=1800)
        status = self.docker_status(tag)
        stable = sorted(t for t, s in status.items() if s == "PASSED")
        cache.write_text(json.dumps(stable))
        log(f"docker baseline: {len(stable)} passing tests")
        return set(stable)

    def docker_run_tests(self, tag):
        raise NotImplementedError

    def docker_status(self, tag) -> dict:
        status = {}
        for line in self.docker_run_tests(tag)[1].splitlines():
            m = STATUS_RE.match(line)
            if m:
                status[m.group(2)] = m.group(1)
        return status

    # ---- to be implemented per language -------------------------------
    def run_tests(self, wd: Path, fail_fast=False, ids=None, tb="no", timeout=600) -> tuple[dict, str]:
        raise NotImplementedError

    def mutation_candidates(self, wd: Path) -> list:
        raise NotImplementedError

    def dockerfile(self, spec, has_setup_patch: bool) -> str:
        raise NotImplementedError

    def verifier_files(self, spec) -> dict[str, bytes]:
        raise NotImplementedError

    def test_sh(self) -> str:
        raise NotImplementedError


# ======================================================================
# Python / pytest family (pallets/click)
# ======================================================================
CHECK_PY = r'''#!/usr/bin/env python3
"""Verifier. Reward: 0.0 if any pass-to-pass (regression) test fails, else the share of fail-to-pass
(feature) tests that pass -> 1.0 only when the whole feature works."""
import json, os, re, subprocess, sys
out = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
f2p = json.load(open(os.path.join(here, "fail_to_pass.json")))
p2p = json.load(open(os.path.join(here, "pass_to_pass.json")))
r = subprocess.run(["python", "-m", "pytest", "tests", "-q", "-rA", "--tb=short", "-p", "no:cacheprovider",
                    "-p", "no:randomly", "-n", "4"], cwd="/app", capture_output=True, text=True)
status = {}
for line in r.stdout.splitlines():
    m = re.match(r"^(PASSED|FAILED|ERROR) (\S.*?)(?: - .*)?$", line)
    if m:
        status[m.group(2)] = m.group(1)
bad_f2p = [t for t in f2p if status.get(t) != "PASSED"]
bad_p2p = [t for t in p2p if status.get(t) != "PASSED"]
reward = 0.0 if (bad_p2p or not status) else (len(f2p) - len(bad_f2p)) / max(len(f2p), 1)
report = {"reward": reward, "f2p_total": len(f2p), "f2p_failed": bad_f2p, "p2p_total": len(p2p),
          "p2p_failed_count": len(bad_p2p), "p2p_failed": bad_p2p[:30], "pytest_exit": r.returncode}
os.makedirs(out, exist_ok=True)
json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=1)
open(os.path.join(out, "reward.txt"), "w").write(repr(float(reward)))
print(json.dumps({k: (v[:10] if isinstance(v, list) else v) for k, v in report.items()}, indent=1))
print(r.stdout[-3000:] if reward < 1 else "")
'''

TEST_SH = """#!/bin/bash
# Verifier entrypoint. Restores the pristine test-suite (so editing /app/tests cannot help),
# adds the task's own extra tests (feature tasks), runs the suite and writes the reward.
set -uo pipefail
mkdir -p /logs/verifier
cd /app
rm -rf /app/tests && cp -r /opt/pristine_tests /app/tests
if [ -d /tests/extra_tests ]; then cp -r /tests/extra_tests/. /app/tests/; fi
python /tests/check.py /logs/verifier
"""


class PytestAdapter(Adapter):
    workers = 4

    def prepare(self, wd: Path) -> None:
        # Tests call importlib.metadata for the package; fake dist-info avoids a pip install per copy.
        ver = re.search(r'^version\s*=\s*"([^"]+)"', (wd / "pyproject.toml").read_text(), re.M).group(1)
        d = wd / "src" / f"{self.name}-{ver}.dist-info"
        d.mkdir(parents=True, exist_ok=True)
        with open(wd / ".git" / "info" / "exclude", "a") as f:   # keep helper files out of every diff
            f.write("*.dist-info/\n__pycache__/\n*.pyc\n.pytest_cache/\n")
        (d / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {self.name}\nVersion: {ver}\n")

    def run_tests(self, wd, fail_fast=False, ids=None, tb="no", timeout=600, workers=None):
        env = {**os.environ, "PYTHONPATH": str(wd / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        cmd = [str(ROOT / "work/pyenv/bin/python"), "-m", "pytest"] + (list(ids) if ids else [self.test_dir])
        cmd += ["-q", "-rA", f"--tb={tb}", "-p", "no:cacheprovider", "-p", "no:randomly",
                "-n", str(self.workers if workers is None else workers)]
        if fail_fast:
            cmd.append("-x")
        try:
            r = sh(cmd, cwd=wd, env=env, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return {}, "TIMEOUT"
        status = {}
        for line in r.stdout.splitlines():
            m = STATUS_RE.match(line)
            if m:
                status[m.group(2)] = m.group(1)
        return status, r.stdout

    def docker_run_tests(self, tag):
        r = sh(["docker", "run", "--rm", tag, "python", "-m", "pytest", self.test_dir, "-q", "-rA", "--tb=no",
                "-p", "no:cacheprovider", "-p", "no:randomly", "-n", "4"], check=False, timeout=1800)
        return {}, r.stdout

    guidelines = (
        "This is a Python library (pytest). Source lives in src/, tests in tests/. Run tests with the helper "
        "script `{runner}` (it sets PYTHONPATH), e.g. `{runner} tests/test_feature_x.py -q` or "
        "`{runner} tests -q -n 4`. Do not pip install anything. New tests go in ONE new file "
        "`tests/test_feature_<slug>.py` and must import the new API lazily inside the test functions "
        "(not at module top) so the file always collects. Tests must be deterministic and need no network.")
    new_test_prefix = "tests/test_feature_"
    runner = "/Users/shubhamyadav/Downloads/Innodata/work/runtests.sh"

    def mutation_candidates(self, wd):
        from .mutate import python_candidates
        out = []
        for g in self.source_globs:
            for p in sorted(wd.glob(g)):
                if p.name == "__init__.py":
                    continue
                out += python_candidates(p, p.relative_to(wd).as_posix())
        return out

    def dockerfile(self, spec, has_setup_patch):
        setup = ("COPY setup.patch /tmp/setup.patch\nRUN patch -p1 < /tmp/setup.patch && rm /tmp/setup.patch\n"
                 if has_setup_patch else "")
        return f"""FROM {self.docker_image}

RUN apt-get update && apt-get install -y --no-install-recommends git patch less ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# Baseline: exact upstream commit the task is defined against.
RUN git init -q . \\
    && git remote add origin {self.url}.git \\
    && git fetch -q --depth 1 origin {spec.base_commit} \\
    && git checkout -q FETCH_HEAD \\
    && rm -rf .git
# Pristine copy of the tests, used by the verifier to undo any tampering.
RUN cp -r /app/tests /opt/pristine_tests
{setup}RUN pip install --no-cache-dir -e . pytest==9.2.0 pytest-xdist==3.8.0 \\
    && git init -q . && git add -A \\
    && git -c user.name=task -c user.email=task@example.com commit -qm "Task starting state"
"""

    def verifier_files(self, spec):
        files = {"check.py": CHECK_PY.encode(),
                 "fail_to_pass.json": (json.dumps(spec.f2p, indent=1) + "\n").encode(),
                 "pass_to_pass.json": (json.dumps(spec.p2p, indent=1) + "\n").encode()}
        for rel, content in spec.extra_tests.items():
            files["extra_tests/" + rel.split("/", 1)[1] if rel.startswith("tests/") else "extra_tests/" + rel] = content.encode()
        return files

    def test_sh(self):
        return TEST_SH


ADAPTERS: dict[str, Adapter] = {
    "click": PytestAdapter(
        name="click", url="https://github.com/pallets/click", language="python", license="BSD-3-Clause",
        source_globs=["src/click/*.py"], test_dir="tests", docker_image="python:3.12-slim"),
}


def get(name: str) -> Adapter:
    if name not in ADAPTERS:
        sys.exit(f"unknown repo adapter {name!r}; available: {', '.join(ADAPTERS)}")
    return ADAPTERS[name]


from .zod_adapter import make as _make_zod  # noqa: E402  (registered after the base classes exist)

ADAPTERS["zod"] = _make_zod()

"""Thin wrapper around the Claude Code CLI in headless mode (the pipeline's declared model/tool)."""
from __future__ import annotations

import json
import re
import subprocess

MODEL = None  # None = CLI default; set e.g. "sonnet"


def ask(prompt: str, cwd, tools: str = "Read,Grep,Glob", max_turns: int = 40, timeout: int = 1500) -> str:
    cmd = ["claude", "-p", "--output-format", "text", "--permission-mode", "acceptEdits",
           "--allowedTools", tools, "--max-turns", str(max_turns)]
    if MODEL:
        cmd += ["--model", MODEL]
    r = subprocess.run(cmd, cwd=cwd, input=prompt, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0 and not r.stdout.strip():
        raise RuntimeError(f"claude CLI failed: {r.stderr[-1500:]}")
    return r.stdout


def extract_json(text: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    cand = m.group(1) if m else text
    order = sorted((("[", "]"), ("{", "}")), key=lambda oc: cand.find(oc[0]) if oc[0] in cand else 10**9)
    for open_, close in order:
        i, j = cand.find(open_), cand.rfind(close)
        if i != -1 and j > i:
            try:
                return json.loads(cand[i:j + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("no JSON found in model output:\n" + text[:800])

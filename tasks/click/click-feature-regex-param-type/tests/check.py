#!/usr/bin/env python3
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

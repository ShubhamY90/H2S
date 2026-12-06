#!/bin/bash
# Verifier entrypoint. Restores the pristine test-suite (so editing /app/tests cannot help),
# adds the task's own extra tests (feature tasks), runs the suite and writes the reward.
set -uo pipefail
mkdir -p /logs/verifier
cd /app
rm -rf /app/tests && cp -r /opt/pristine_tests /app/tests
if [ -d /tests/extra_tests ]; then cp -r /tests/extra_tests/. /app/tests/; fi
python /tests/check.py /logs/verifier

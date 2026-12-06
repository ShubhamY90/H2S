#!/bin/bash
# Reference solution: applies the reference patch to the task's starting state.
set -euo pipefail
cd /app
patch -p1 < /solution/fix.patch

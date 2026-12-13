#!/usr/bin/env bash
# The demo: a clean build passes, then a private file is planted and the guard fails.
set -uo pipefail
cd "$(dirname "$0")"

python3 -m primer build --root .
python3 -m primer leak --root . --target dist/minimal.zip
echo "exit $?"

python3 plant_leak.py
python3 -m primer leak --root . --target dist/minimal.zip
echo "exit $?"

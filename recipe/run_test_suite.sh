#!/bin/bash

# Runs the whole test suite of graph-tool (see test/README.md), including the
# slow tests, on the installed package, as "make test" does: with
# pytest-xdist in a worker process for every core (16 on the Linux builders,
# 12 on the macOS ones), each using up to two OpenMP threads (the view tests
# run with one and with two).

set -ex

cd test

jobs=$(python -c "import os; print(os.cpu_count() or 1)")

export OMP_WAIT_POLICY=passive
export GT_TEST_PROFILE=ci

python -m pytest -n "${jobs}" --threads=1,2 --slow

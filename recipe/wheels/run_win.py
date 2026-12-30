#! /usr/bin/env python
# -*- coding: utf-8 -*-
#
# graph_tool -- a general graph manipulation python module
#
# Copyright (C) 2006-2026 Tiago de Paula Peixoto <tiago@skewed.de>
#
# This program is free software; you can redistribute it and/or modify it under
# the terms of the GNU Lesser General Public License as published by the Free
# Software Foundation; either version 3 of the License, or (at your option) any
# later version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU Lesser General Public License for more
# details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Convert the installed graph-tool into a wheel for Windows, and test it.

usage: run_win.py VERSION OUTPUT TESTS

This runs with the Python of the conda environment in which graph-tool is
installed. TESTS is the folder of the test suite. The wheel is tested as by a
user, with the dependencies from PyPI and without the libraries of conda:
without pycairo, and then with the one of PyPI. The last lines are WHEEL PASSED
or WHEEL FAILED (as in run_wheel.sh).
"""

import glob
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = ["test_draw.py", "test_structure_cores.py", "test_spectral.py"]

sys.path.insert(0, HERE)
import convert_win


def find_python():
    """Return a Python from python.org, if the runner has one, or this one."""
    version = "{}.{}".format(*sys.version_info)
    paths = glob.glob(os.path.join(os.environ.get("RUNNER_TOOL_CACHE",
                                                  "C:/hostedtoolcache/windows"),
                                   "Python", version + ".*", "x64",
                                   "python.exe"))
    return paths[-1] if paths else sys.executable


def clean_environment():
    """Return the environment variables without those of conda."""
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("PYTHON", "CONDA", "PIP_"))}
    root = os.environ.get("SystemRoot", "C:/Windows")
    env["PATH"] = os.pathsep.join([os.path.join(root, "System32"), root])
    env["PYTHONUTF8"] = "1"
    return env


def main():
    version, output, tests = sys.argv[1:]
    failed = []

    def run(name, *args, **kwargs):
        print(f"== {name}", flush=True)
        if subprocess.run(args, **kwargs).returncode != 0:
            failed.append(name)

    wheel = convert_win.convert(sys.prefix, version, output)
    base = find_python()
    print("tested with", base, flush=True)
    env = clean_environment()

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        subprocess.run([base, "-m", "venv", tmp], env=env, check=True)
        python = os.path.join(tmp, "Scripts" if os.name == "nt" else "bin",
                              "python")
        pip = [python, "-m", "pip", "install", "--quiet"]
        test = [python, "-X", "faulthandler",
                os.path.join(HERE, "test_wheel.py")]
        run("installation", *pip, os.path.abspath(wheel), env=env)
        run("short test", *test, env=env, cwd=tmp)
        run("installation of pycairo", *pip, "pycairo", env=env)
        run("short test with the pycairo of PyPI", *test, env=env, cwd=tmp)
        run("installation of pytest", *pip, "pytest", "pytest-xdist",
            "hypothesis", env=env)
        run("test suite", python, "-m", "pytest", "-n", "4", "--threads=1",
            *SUITE, env=env | {"GT_TEST_PROFILE": "ci",
                               "OMP_WAIT_POLICY": "passive"}, cwd=tests)

    for name in failed:
        print("WHEEL FAILED:", name)
    if failed:
        sys.exit(1)
    print("WHEEL PASSED")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main()

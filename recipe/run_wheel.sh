#!/bin/bash

# Converts the package that was just built into a wheel for pip, and tests it,
# with the pycairo and GTK of conda, and without any. The files in wheels/ are
# copies of those in release/wheels of graph-tool. The wheel is written next to
# the conda packages, in a folder that is stored with them ("osx-*", see
# .scripts/create_conda_build_artifacts.sh), but it is not uploaded.

set -ex

output="${CONDA_BLD_PATH}/osx-wheels"
package=("${CONDA_BLD_PATH}"/osx-arm64/graph-tool-base-"${PKG_VERSION}"-py"${CONDA_PY}"h*.conda)

# The tools of LLVM are hard links to the package cache, and macOS sometimes
# searches their libraries from there, where they are not found
DYLD_FALLBACK_LIBRARY_PATH="${PREFIX}/lib" python wheels/convert_osx.py "${package[0]}" "${output}"
wheel="${output}/graph_tool-${PKG_VERSION}-cp${CONDA_PY}-cp${CONDA_PY}-macosx_11_0_arm64.whl"

# The first environment has priority over the packages of conda, so that this
# tests the graph-tool of the wheel; the second one is that of a user without
# pycairo, with the dependencies from PyPI
python -m venv --system-site-packages env-gtk
env-gtk/bin/pip install --no-index --no-deps --ignore-installed "${wheel}"
python -m venv env
env/bin/pip install "${wheel}"

# All tests are run, even if one fails
failed=()
env-gtk/bin/python -c "import sys, graph_tool; assert graph_tool.__file__.startswith(sys.prefix)" || failed+=("import")
env-gtk/bin/python -X faulthandler wheels/test_wheel.py || failed+=("short test with GTK")
pushd test
GT_TEST_PROFILE=ci ../env-gtk/bin/python -m pytest -n 4 --threads=1 test_draw.py test_structure_cores.py test_spectral.py || failed+=("test suite")
popd
env/bin/python -X faulthandler wheels/test_wheel.py || failed+=("short test without GTK")

# TEMPORARY: where does the short test with GTK crash, and does it also with the
# graph-tool of conda?
python -X faulthandler wheels/test_wheel.py || failed+=("CONTROL: short test with the conda package")
cat > notwindow.py <<'EOF'
import re
s = open("wheels/test_wheel.py").read()
open("nowindow.py", "w").write(s.replace('if hasattr(gt, "interactive_window")', "if False"))
EOF
python notwindow.py
env-gtk/bin/python -X faulthandler nowindow.py || failed+=("DIAGNOSIS: without the window")
OMP_NUM_THREADS=1 env-gtk/bin/python -X faulthandler wheels/test_wheel.py || failed+=("DIAGNOSIS: with one thread")
sleep 15
python - <<'EOF'
import glob, json, os
for f in sorted(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/*.ips"))):
    try:
        d = json.loads(open(f).read().split("\n", 1)[1])
        im = d["usedImages"]
        print("CRASH", f, d.get("exception"), d.get("termination"))
        t = d["threads"][d["faultingThread"]]
        for x in t["frames"][:40]:
            i = im[x["imageIndex"]]
            print("   ", i.get("name"), "|", x.get("symbol"), x.get("symbolLocation"), "|", i.get("path"))
    except Exception as e:
        print("CRASH unreadable", f, e)
EOF

set +x
if test "${#failed[@]}" -gt 0; then
    printf 'WHEEL FAILED: %s\n' "${failed[@]}"
    exit 1
fi
echo "WHEEL PASSED"

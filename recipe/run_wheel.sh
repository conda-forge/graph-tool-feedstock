#!/bin/bash

# Converts the package that was just built into a wheel for pip, and tests it,
# with the pycairo and GTK of conda, and without any. The files in wheels/ are
# copies of those in release/wheels of graph-tool. The wheel is written next to
# the conda packages, in a folder that is stored with them ("osx-*", see
# .scripts/create_conda_build_artifacts.sh), but it is not uploaded.

set -ex

output="${CONDA_BLD_PATH}/osx-wheels"
package=("${CONDA_BLD_PATH}"/osx-arm64/graph-tool-base-"${PKG_VERSION}"-py"${CONDA_PY}"h*.conda)

python wheels/convert_osx.py "${package[0]}" "${output}"
wheel="${output}/graph_tool-${PKG_VERSION}-cp${CONDA_PY}-cp${CONDA_PY}-macosx_11_0_arm64.whl"

# The environment has priority over the packages of conda, so that this tests
# the graph-tool of the wheel
python -m venv --system-site-packages env-gtk
env-gtk/bin/pip install --no-index --no-deps --ignore-installed "${wheel}"
env-gtk/bin/python -c "import sys, graph_tool; assert graph_tool.__file__.startswith(sys.prefix)"
env-gtk/bin/python wheels/test_wheel.py
(cd test && GT_TEST_PROFILE=ci ../env-gtk/bin/python -m pytest -n 4 --threads=1 test_draw.py test_structure_cores.py test_spectral.py)

# As installed by a user without pycairo, with the dependencies from PyPI
python -m venv env
env/bin/pip install "${wheel}"
env/bin/python wheels/test_wheel.py

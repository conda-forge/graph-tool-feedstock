#!/bin/bash

# Converts the package that was just built into a wheel for pip, and tests it,
# with the pycairo and GTK of conda, and without any. Of the files in wheels/,
# convert_osx.py exists only here, and the others are the same as in
# release/wheels of graph-tool, which has the scripts of the wheels for
# GNU/Linux. The wheel is written next to the conda packages, in a folder that is
# stored with them ("osx-*", see .scripts/create_conda_build_artifacts.sh), but
# it is not uploaded.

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

# TEMPORARY: the interactive window without the SVG plugin, as published, and
# with the correction of graph-tool that ignores the missing icon
set +e
gdk-pixbuf-query-loaders | grep -i svg && echo "ICON: the SVG plugin is registered"
env-gtk/bin/python -X faulthandler wheels/test_wheel.py
echo "ICON: exit status without the correction: $?"
patch "$(env-gtk/bin/python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')/graph_tool/draw/gtk_draw.py" wheels/icon.patch
echo "ICON: exit status of patch: $?"
env-gtk/bin/python -X faulthandler wheels/test_wheel.py
status=$?
echo "ICON: exit status with the correction: ${status}"
exit ${status}

# The SVG plugin of librsvg, needed for the icon of the interactive window, is
# not registered by conda on macOS: gdk-pixbuf searches for "*.so", but its name
# ends in ".dylib". The paths are made absolute, since they would be relative to
# the virtual environment.
export GDK_PIXBUF_MODULE_FILE="${PWD}/loaders.cache"
gdk-pixbuf-query-loaders "${PREFIX}"/lib/gdk-pixbuf-2.0/*/loaders/libpixbufloader* | sed "s|^\"lib/|\"${PREFIX}/lib/|" > "${GDK_PIXBUF_MODULE_FILE}"
grep -i svg "${GDK_PIXBUF_MODULE_FILE}"

# All tests are run, even if one fails
failed=()
env-gtk/bin/python -c "import sys, graph_tool; assert graph_tool.__file__.startswith(sys.prefix)" || failed+=("import")
env-gtk/bin/python -X faulthandler wheels/test_wheel.py || failed+=("short test with GTK")
pushd test
GT_TEST_PROFILE=ci ../env-gtk/bin/python -m pytest -n 4 --threads=1 test_draw.py test_structure_cores.py test_spectral.py || failed+=("test suite")
popd
env/bin/python -X faulthandler wheels/test_wheel.py || failed+=("short test without GTK")

set +x
if test "${#failed[@]}" -gt 0; then
    printf 'WHEEL FAILED: %s\n' "${failed[@]}"
    exit 1
fi
echo "WHEEL PASSED"

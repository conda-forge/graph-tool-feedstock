#!/bin/bash

# TEMPORARY: a trial of the build for Windows, which goes on after failures, so
# that a run gives as much information as possible. Every step prints a line
# that starts with "TRIAL:", and all of them are repeated at the end.

# (clang and Python need the paths as C:/..., which are not converted by MSYS2)
here=$(cygpath -m "${RECIPE_DIR}")/trial
lib=$(cygpath -m "${LIBRARY_PREFIX}")
sp_dir=$(cygpath -m "${SP_DIR}")
work=$(cygpath -m "${PWD}")
out=${work}/trial-out
mkdir -p "${out}"
results=()

step()
{
    local name="$1" r t=${SECONDS}
    shift
    echo "::group::${name}"
    "$@"
    r=$?
    echo "::endgroup::"
    if [ ${r} = 0 ]; then r=PASSED; else r="FAILED (${r})"; fi
    results+=("TRIAL: ${name}: ${r}, $((SECONDS - t)) s")
    echo "${results[-1]}"
}

info()
{
    nproc; df -h . ; free -m 2>/dev/null
    clang++ --version && lld-link --version
    echo "VCToolsVersion=${VCToolsVersion} WindowsSDKVersion=${WindowsSDKVersion}"
    echo "VSINSTALLDIR=${VSINSTALLDIR}"
    git -C "${work}" log -1 --oneline
    return 0
}

builtins=$(clang++ --rtlib=compiler-rt -print-libgcc-file-name | tr -d '\r' | tr '\\' /)
cxx=(clang++ -std=gnu++23 -O3 -fopenmp -fvisibility=hidden
     -fms-runtime-lib=dll -isystem "${lib}/include")
ld=(-fuse-ld=lld -Wl,-nodefaultlib:libcmt "-L${lib}/lib" "${builtins}")

program()
{
    local name="$1"
    shift
    "${cxx[@]}" "$@" "${here}/${name}.cc" -o "${out}/${name}.exe" "${ld[@]}" &&
        "${out}/${name}.exe"
}

abi()
{
    cd "${out}" &&
    "${cxx[@]}" -DBUILD_CORE -shared "${here}/abi_core.cc" -o abi_core.pyd \
        "${ld[@]}" -Wl,-implib:abi_core.lib &&
    "${cxx[@]}" -shared "${here}/abi_mod.cc" abi_core.lib -o abi_mod.pyd "${ld[@]}" &&
    llvm-readobj --coff-exports abi_core.pyd | grep Name: &&
    "${PYTHON}" -c "
import ctypes, os, sys
ctypes.CDLL(os.path.abspath('abi_core.pyd'))
sys.exit(ctypes.CDLL(os.path.abspath('abi_mod.pyd')).run())"
    local r=$?
    cd "${work}"
    return ${r}
}

# whether the pycairo of PyPI exports the functions of its copy of cairo, and
# whether another cairo can draw on its contexts
cairo_pypi()
{
    local dir pyd
    dir=${out}/pypi
    # (conda-build switches the access to PyPI off)
    PIP_NO_INDEX=0 "${PYTHON}" -m pip install --no-deps --only-binary :all: --target "${dir}" pycairo || return 1
    pyd=$(ls "${dir}"/cairo/_cairo*.pyd)
    ls "${dir}" "${dir}"/cairo | head -60
    echo "exported functions of cairo: $(llvm-readobj --coff-exports "${pyd}" | grep -c 'Name: cairo_')"
    llvm-readobj --coff-exports "${pyd}" | grep Name: | head -5
    llvm-readobj --coff-imports "${pyd}" | grep '  Name:'
    PYTHONPATH="${dir}" "${PYTHON}" "${here}/cairo_pypi.py" "${lib}/bin/cairo.dll"
}

configure()
{
    bash build_win.sh configure
}

# Compiles a library, up to the time limit of the job, and lists the errors
deadline=$((SECONDS + ${TRIAL_MINUTES:-290} * 60))

compile()
{
    local log="${out}/make-$1.log" left=$((deadline - SECONDS)) r
    [ ${left} -gt 60 ] || { echo "no time left"; return 1; }
    # The largest module is compiled with less optimization, since the job may
    # only take six hours in total (this does not measure the performance)
    local flags=()
    [ "$1" = graph_tool_inference ] &&
        flags=("CXXFLAGS=$(sed -n 's/^CXXFLAGS = //p' Makefile) -O1")
    timeout ${left} make -k V=1 -j "${CPU_COUNT}" "lib$1.la" "${flags[@]}" \
        EXTRA_CXXFLAGS="-ferror-limit=8 -fno-color-diagnostics" > "${log}" 2>&1
    r=$?
    echo "compiled: $(grep -c '^libtool: .* -c ' "${log}"), failed: $(grep -c '^make.*Error' "${log}"), warnings: $(grep -c 'warning:' "${log}")"
    grep '^make.*Error' "${log}" | head -40
    grep -E 'error:|undefined symbol|duplicate symbol' "${log}" | sort | uniq -c | sort -rn | cut -c1-400 | head -40
    [ ${r} = 0 ] || tail -n 30 "${log}" | cut -c1-600
    grep 'warning:' "${log}" | sed 's/.*warning:/warning:/' | sort | uniq -c | sort -rn | head -10
    ls -l .libs/"lib$1".* 2>/dev/null
    return ${r}
}

install_library()
{
    make "install-lib$1LTLIBRARIES"
}

install_python()
{
    local t
    for t in $(grep -oE '^install-(dist_)?graph_tool[A-Za-z_]*(PYTHON|DATA):' Makefile | tr -d :); do
        make "${t}" || return 1
    done
}

import_module()
{
    "${PYTHON}" -X faulthandler -c "import graph_tool.$1"
}

suite()
{
    cd "${work}/test" || return 1
    OMP_WAIT_POLICY=passive GT_TEST_PROFILE=ci timeout 2400 "${PYTHON}" -m pytest \
        -n "${CPU_COUNT}" --threads=1,2 "$@" 2>&1 | tee "${out}/pytest.log" | tail -n 150
    local r=${PIPESTATUS[0]}
    cd "${work}"
    return ${r}
}

# The wheel for pip, which is stored with the packages (the folder "win-*")
wheel()
{
    local bld
    bld=$(dirname "$(dirname "${work}")")
    "${PYTHON}" "$(cygpath -m "${RECIPE_DIR}")/wheels/run_win.py" \
        "${PKG_VERSION}" "${bld}/win-wheels" "${work}/test"
}

step "environment" info
step "standard library" program stl
step "integers of 128 bits" program int128
step "types across libraries" abi
step "AVX2" program avx -march=x86-64-v3
step "AVX-512" program avx -march=x86-64-v4
step "pycairo of PyPI" cairo_pypi
step "configure" configure

if [ -f Makefile ]; then
    modules=(util stats correlations clustering search spectral centrality flow
             draw dynamics layout generation structure inference)
    step "compile core" compile graph_tool_core

    for m in "${modules[@]}"; do
        step "compile ${m}" compile "graph_tool_${m}"
    done

    step "compile pycairo_aux" compile gt_pycairo_aux
    step "install Python files" install_python
    installed=()

    for m in core "${modules[@]}"; do
        [ -f ".libs/libgraph_tool_${m}.pyd" ] || continue
        step "install ${m}" install_library "graph_tool_${m}"
        [ "${m}" = core ] || installed+=("${m}")
    done

    [ -f .libs/libgt_pycairo_aux.pyd ] &&
        step "install pycairo_aux" install_library gt_pycairo_aux

    # (the library of the layouts belongs to graph_tool.draw)
    for m in "${installed[@]}"; do
        [ "${m}" = layout ] || step "import ${m}" import_module "${m}"
    done

    if [ ${#installed[@]} = ${#modules[@]} ]; then
        step "checks" "${PYTHON}" -X faulthandler "${here}/check.py"
        step "wheel" wheel
        step "test suite" suite test_core.py test_util.py test_stats.py \
            test_draw.py test_centrality.py test_structure_cores.py \
            test_structure_polynomials.py test_generation.py test_flow.py \
            test_inference_partitions.py
    fi
fi

echo "==== summary"
printf '%s\n' "${results[@]}"

if printf '%s\n' "${results[@]}" | grep -q FAILED; then
    echo "TRIAL FAILED"
    exit 1
fi
echo "TRIAL PASSED"

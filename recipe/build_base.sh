#!/bin/bash

set -x

if [[ ${target_platform} = osx* ]]; then
    export CXX=clang++
fi

# The headers of the dependencies (Boost, CGAL, ...) are included as system
# headers, so that the compiler does not report the warnings in them; the
# compilers then ignore the -I of the same directory (from conda and from
# configure).
export CPPFLAGS="${CPPFLAGS} -isystem ${PREFIX}/include"

# We do want -O3 (the default CXXFLAGS imposes -O2)
export CXXFLAGS="${CXXFLAGS} -std=gnu++23 -O3"
export LDFLAGS="${LDFLAGS} -L${PREFIX}/lib"

export BOOST_ROOT="${PREFIX}"

# Explicitly set this, which is used in configure.
# (We patched away the auto-detection of this variable.)
export BOOST_PYTHON_LIB=boost_python${CONDA_PY}

# Note about PYTHON_LIBS:
# If left unset, the configure script will set PYTHON_LIBS as follows:
#
#   PYTHON_LIBS="-L${PREFIX}/lib -lpython3.7m"
#
# ...but we never want to link against libpython in a conda environment.
# That's because conda's python executable is STATICALLY linked.
# It does not link against libpython3.7.dylib and therefore no
# python extension modules should link against libpython3.7, either!
# In fact, if we link against libpython, we'll end up with segfaults.
# Instead, all python symbols should be loaded by python executable itself.
#
# So, we don't want to set PYTHON_LIBS, but we can't leave it empty.
# This is a suitable no-op.
PYTHON_LIBS=" "

if [[ $target_platform == osx* ]]; then
    # https://github.com/conda-forge/graph-tool-feedstock/pull/111#issuecomment-1614192174
    # https://conda-forge.org/docs/maintainer/knowledge_base.html#newer-c-features-with-old-sdk
    export CXXFLAGS="${CXXFLAGS} -D_LIBCPP_DISABLE_AVAILABILITY"
    # configure adds -fno-semantic-interposition, which clang ignores for
    # macOS (Mach-O has no symbol interposition), with a warning for every
    # compilation
    export CXXFLAGS="${CXXFLAGS} -Wno-unused-command-line-argument"
fi

if [[ "${microarch_level}" == "4" ]]; then
    CXXFLAGS="${CXXFLAGS} -march=x86-64-v4"
fi

CPPFLAGS=$(echo "${CPPFLAGS}" | sed "s/-O2/-O3/g")
CFLAGS=$(echo "${CFLAGS}" | sed "s/-O2/-O3/g")
CXXFLAGS=$(echo "${CXXFLAGS}" | sed "s/-O2/-O3/g")
LDFLAGS=$(echo "${LDFLAGS}" | sed "s/-O2/-O3/g")

# fix for missing xproto pkgconfig
export PKG_CONFIG_LIBDIR=/usr/lib64/pkgconfig:/usr/share/pkgconfig

./autogen.sh

# Get an updated config.sub and config.guess
cp ${BUILD_PREFIX}/share/gnuconfig/config.* build-aux/

# LTO reduces both memory usage and compilation time
if [[ ${target_platform} = osx* ]]; then
    MOD_CXXFLAGS="" # clang crashes on some platforms with LTO
else
    MOD_CXXFLAGS="-flto=${CPU_COUNT}"
fi

./configure \
    --prefix="${PREFIX}" \
    --with-boost="${BOOST_ROOT}" \
    --with-boost-libdir="${BOOST_ROOT}/lib" \
    --with-expat="${PREFIX}" \
    --with-cgal="${PREFIX}" \
    --enable-tbb \
    --disable-debug \
    --disable-dependency-tracking \
    PYTHON=${PYTHON} \
    PYTHON_VERSION=${PY_VER} \
    PYTHON_LIBS="${PYTHON_LIBS}" \
    --with-python-prefix=${PREFIX} \
    MOD_CXXFLAGS=${MOD_CXXFLAGS} \
|| { cat config.log ; exit 1 ; }

echo "[all] Starting make"

make -j 8

# Test
#LD_LIBRARY_PATH=${PREFIX}/lib make check
#DYLD_FALLBACK_LIBRARY_PATH=${PREFIX}/lib make check

make install

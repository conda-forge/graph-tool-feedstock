#!/bin/bash

# Build for Windows, with clang and the Microsoft ABI. It is called by
# build_base.bat in the bash of MSYS2.
#
# usage: build_win.sh [configure]
#
# With "configure", the library is only configured, and not compiled.

set -ex

# the paths as C:/..., which both MSYS2 and the programs of Windows accept
prefix=$(cygpath -m "${PREFIX}")
lib=$(cygpath -m "${LIBRARY_PREFIX}")
sp_dir=$(cygpath -m "${SP_DIR}")

# Python writes line endings and paths that the configure script does not
# understand
mkdir -p wrappers
cat > wrappers/python <<EOF
#!/bin/bash
"$(cygpath -u "${PYTHON}")" "\$@" | tr -d '\r' | tr '\\\\' /
exit \${PIPESTATUS[0]}
EOF
chmod +x wrappers/python
export PYTHON="${PWD}/wrappers/python"

export CC=clang
export CXX=clang++
export AR=llvm-ar
export NM=llvm-nm
export RANLIB=llvm-ranlib
export LD="$(cygpath -u "$(command -v lld-link)")"  # only for the checks of libtool

export CFLAGS="-O3"
export CXXFLAGS="-O3"
export CPPFLAGS="-isystem ${lib}/include"
export LDFLAGS="-L${lib}/lib"

export PYTHON_CPPFLAGS="-I$("${PYTHON}" -c "import sysconfig; print(sysconfig.get_path('include'))")"
export PYTHON_LIBS="-L${prefix}/libs -lpython${CONDA_PY}"
export PYTHON_SITE_PKG="${sp_dir}"
export PYTHON_EXTRA_LIBS=" "
export PYTHON_EXTRA_LDFLAGS=" "

# not all packages have files for pkg-config, or they have other names
export EXPAT_CFLAGS=" " EXPAT_LIBS="-lexpat"
export ZSTD_CFLAGS=" " ZSTD_LIBS="-lzstd"
export LZMA_CFLAGS=" " LZMA_LIBS="-llzma"
export TBB_CFLAGS=" " TBB_LIBS="-ltbb12"
export CAIROMM_CFLAGS="-isystem ${lib}/include/cairomm-1.16 -isystem ${lib}/lib/cairomm-1.16/include -isystem ${lib}/include/sigc++-3.0 -isystem ${lib}/lib/sigc++-3.0/include -isystem ${lib}/include/cairo"
export CAIROMM_LIBS="-lcairomm-vc142-1.16 -lsigc-3.0 -lcairo"

# the detection by configure expects other file names
boost=()
for name in iostreams json regex context coroutine graph thread; do
    boost+=("--with-boost-${name}=boost_${name}")
done

# git writes the symbolic links of the source as text files that contain a
# relative path, without a line break (git itself does not work here)
{ set +x; } 2> /dev/null
shopt -s globstar
links=0

for link in doc/_templates/**/*.rst src/graph/**/*.{cc,hh}; do
    if [ -L "${link}" ] || read -r target < "${link}"; then
        continue
    fi
    if [[ "${target}" =~ ^\.\.?/[^\ ]+$ && -f "${link%/*}/${target}" ]]; then
        cp "${link%/*}/${target}" "${link}"
        links=$((links + 1))
    fi
done

echo "symbolic links replaced: ${links}"
set -x

./autogen.sh

./configure \
    --build=x86_64-w64-mingw32 \
    --host=x86_64-w64-mingw32 \
    --prefix="${lib}" \
    --with-python-module-path="${sp_dir}" \
    --with-boost="${lib}" \
    --with-boost-libdir="${lib}/lib" \
    --with-boost-python="boost_python${CONDA_PY}" \
    "${boost[@]}" \
    --with-cgal="${lib}" \
    --enable-tbb \
    --disable-debug \
    --disable-dependency-tracking \
    MOD_CXXFLAGS="${MOD_CXXFLAGS}" \
|| { cat config.log; exit 1; }

if [ "$1" = configure ]; then
    exit 0
fi

make -j "${CPU_COUNT}"
make install

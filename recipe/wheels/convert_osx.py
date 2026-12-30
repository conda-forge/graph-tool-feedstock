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

"""Convert the packages of graph-tool in conda-forge into wheels for macOS
(arm64).

usage: convert_osx.py VERSION OUTPUT PYTHON_VERSION ...
       convert_osx.py PACKAGE.conda OUTPUT

The first form downloads the packages of graph-tool, and the second one
converts a local package, e.g. in the CI of conda-forge, before it is published.

The libraries that graph-tool needs are taken from the very packages with
which it was built, according to its recipe. Everything runs with the tools of
LLVM, on GNU/Linux or macOS.
"""

import glob
import hashlib
import http.client
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

import common

try:
    from compression import zstd
    open_zstd = zstd.open
except ImportError:  # Python < 3.14
    import zstandard
    open_zstd = zstandard.open

API = "https://api.anaconda.org/package/conda-forge/{}/files"
CHANNEL = "https://conda.anaconda.org/conda-forge/"
PLATFORM = "macosx_11_0_arm64"
SYSTEM = ("/usr/lib/", "/System/")
CAIRO = "libcairo.2.dylib"
ATTEMPTS = 6


def tool(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          text=True).stdout


def download(url):
    """Return the contents of ``url``.

    Errors of the server or of the connection are often temporary, and a build
    takes too long to be lost because of them, so the download is repeated
    after increasing times (10 s to 160 s).
    """
    for attempt in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:
            if (attempt == ATTEMPTS - 1 or
                (isinstance(e, urllib.error.HTTPError) and
                 e.code < 500 and e.code not in (408, 429))):
                raise
            wait = 10 * 2 ** attempt
            print(f"{url}: {e!r}, trying again in {wait} s", flush=True)
            time.sleep(wait)


def list_files(name):
    return [f for f in json.loads(download(API.format(name)))
            if f["basename"].endswith(".conda")]


def unpack(path, folder):
    """Unpack a conda package into ``folder``."""
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.endswith(".tar.zst"):
                with (z.open(name) as f, open_zstd(f) as d,
                      tarfile.open(fileobj=d, mode="r|") as tar):
                    tar.extractall(folder, filter="data")


def fetch(entry, folder):
    """Download a conda package, check it and unpack it into ``folder``."""
    data = download(CHANNEL + entry["basename"])
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise RuntimeError(f"{entry['basename']}: wrong checksum")
    path = folder + ".conda"
    with open(path, "wb") as f:
        f.write(data)
    unpack(path, folder)
    os.remove(path)
    print("fetched", entry["basename"], flush=True)


class Libraries:
    """The libraries of the packages with which graph-tool was built."""

    def __init__(self, package, cache):
        with open(package + "/info/recipe/meta.yaml", encoding="utf-8") as f:
            host = re.search(r"^  host:\n((?:    - .*\n)+)", f.read(), re.M)
        self.packages = [line.split()[1:4] for line in
                         host.group(1).splitlines()]
        self.cache = cache

    def package(self, name):
        """Return the folder of a package, downloading it if necessary."""
        version, build = next(p[1:] for p in self.packages if p[0] == name)
        folder = os.path.join(self.cache, f"{name}-{version}-{build}")
        if not os.path.exists(folder):
            entry = next(f for f in list_files(name)
                         if f["version"] == version
                         and f["attrs"]["build"] == build
                         and f["attrs"]["subdir"] in ("osx-arm64", "noarch"))
            fetch(entry, folder)
        return folder

    # packages of the build environment that are tried in this order for a
    # library, so that no other ones have to be downloaded
    ORDER = ["libboost", "libboost-python", "libcxx", "llvm-openmp", "gmp",
             "libexpat", "liblzma", "zstd", "tbb", "cairomm-1.16", "cairo",
             "sigcpp-3.0", "icu", "libzlib", "bzip2", "pixman", "fontconfig",
             "libfreetype6", "libpng", "libintl", "libiconv", "libbrotlidec",
             "libbrotlicommon"]

    def find(self, name):
        """Return the package and the path of a library."""
        names = [p[0] for p in self.packages]
        for package in self.ORDER:
            if package in names:
                path = os.path.join(self.package(package), "lib", name)
                if os.path.exists(path):
                    return package, os.path.realpath(path)
        raise RuntimeError(f"{name}: not found in the known packages")


def needed(path):
    """Return the libraries needed by ``path``, without the system's."""
    names = [line.split()[0] for line in
             tool("llvm-otool", "-L", path).splitlines()[1:]]
    own = tool("llvm-otool", "-D", path).splitlines()[1:]
    return [n for n in names if n not in own and not n.startswith(SYSTEM)]


def bind_opcodes(data):
    """Iterate over the offsets of the binding opcodes in ``data``."""
    # number of (U)LEB128 numbers that follow each opcode
    numbers = {0x20: 1, 0x60: 1, 0x70: 1, 0x80: 1, 0xa0: 1, 0xc0: 2}
    pos = 0
    while pos < len(data):
        yield pos
        opcode = data[pos] & 0xf0
        pos += 1
        if opcode == 0x40:  # name of the symbol
            pos = data.index(0, pos) + 1
        elif opcode > 0xc0:
            raise RuntimeError("unknown binding opcode")
        for _ in range(numbers.get(opcode, 0)):
            while data[pos] & 0x80:
                pos += 1
            pos += 1


def share_cairo(path):
    """Take the functions of cairo from the copy that is already loaded.

    On macOS, a function is searched only in the library that was given to the
    linker, identified by its path. With this, graph-tool would draw to the
    contexts of the user's pycairo (or GTK) with another copy of cairo, the one
    in the wheel. The functions are marked to be searched in all libraries
    instead ("flat lookup"), so that those of the pycairo that was imported are
    found. The link to cairo itself is removed by relocate().
    """
    with open(path, "rb") as f:
        data = bytearray(f.read())
    if struct.unpack_from("<I", data)[0] != 0xfeedfacf:
        raise RuntimeError(f"{path}: not a 64-bit Mach-O file")

    libs = []
    streams = []
    symbols = None
    pos = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        cmd, size = struct.unpack_from("<II", data, pos)
        cmd &= 0x7fffffff
        if cmd in (0xc, 0x18, 0x1f, 0x20, 0x23):  # LC_LOAD_DYLIB, etc.
            start = pos + struct.unpack_from("<I", data, pos + 8)[0]
            libs.append(data[start:data.index(0, start)].decode())
        elif cmd == 0x22:  # LC_DYLD_INFO: bind, and lazy_bind
            streams += [struct.unpack_from("<II", data, pos + 16),
                        struct.unpack_from("<II", data, pos + 32)]
        elif cmd == 0x2:  # LC_SYMTAB
            symbols = struct.unpack_from("<II", data, pos + 8)
        pos += size
    if not streams:
        raise RuntimeError(f"{path}: unknown format of the bindings")

    ordinal, = [i + 1 for i, lib in enumerate(libs)
                if os.path.basename(lib) == CAIRO]
    if ordinal > 15:
        raise RuntimeError(f"{path}: too many libraries")
    for offset, size in streams:
        for i in bind_opcodes(data[offset:offset + size]):
            if data[offset + i] == 0x10 | ordinal:
                data[offset + i] = 0x3e  # BIND_SPECIAL_DYLIB_FLAT_LOOKUP

    # the same in the table of symbols
    offset, count = symbols
    for i in range(offset, offset + 16 * count, 16):
        kind, desc = data[i + 4], data[i + 7]
        if kind & 0xef == 0x1 and desc == ordinal:
            data[i + 7] = 0xfe  # DYNAMIC_LOOKUP_ORDINAL

    with open(path, "wb") as f:
        f.write(data)


def separate_openmp(path):
    """Let the OpenMP library be loaded together with other copies of it.

    Other packages may bring their own copy, e.g. PyTorch or the numpy of conda.
    There are two obstacles:

    1. The library registers itself in the process under a fixed name, and
       aborts if there is another copy already. It is given another name.

    2. Although functions are otherwise searched only in the library that was
       given to the linker, macOS merges the weak symbols (here instances of C++
       templates) of all libraries, so that the threads of one copy would call
       functions of the other one, and crash. The library is excluded from this;
       its pointers refer to its own functions already.
    """
    with open(path, "rb") as f:
        data = bytearray(f.read())
    name = b"\0__KMP_REGISTERED_LIB_%d\0"
    if data.count(name) != 1:
        raise RuntimeError(f"{path}: name of the registration not found")
    data = data.replace(name, name.replace(b"KMP", b"GRT"))

    weak = 0x8000 | 0x10000  # MH_WEAK_DEFINES | MH_BINDS_TO_WEAK
    flags = struct.unpack_from("<I", data, 24)[0]
    struct.pack_into("<I", data, 24, flags & ~weak)
    done = False
    pos = 32
    for _ in range(struct.unpack_from("<I", data, 16)[0]):
        cmd, size = struct.unpack_from("<II", data, pos)
        if cmd & 0x7fffffff == 0x22:  # LC_DYLD_INFO: weak_bind
            struct.pack_into("<II", data, pos + 24, 0, 0)
            done = True
        pos += size
    if not done:
        raise RuntimeError(f"{path}: unknown format of the bindings")

    with open(path, "wb") as f:
        f.write(data)


def relocate(path, libs):
    """Make ``path`` refer to the libraries in the folder ``libs``."""
    commands = tool("llvm-otool", "-l", path)
    if "LC_REEXPORT_DYLIB" in commands:
        # libc++, which LLVM cannot edit; it needs only system libraries
        if needed(path):
            raise RuntimeError(f"{path}: cannot be relocated")
        return
    args = []
    for rpath in set(re.findall(r"LC_RPATH\n.*\n\s+path (\S+)", commands)):
        args += ["-delete_rpath", rpath]
    folder = os.path.dirname(path)
    for name in needed(path):
        if (os.path.basename(name) == CAIRO
            and "/_vendor/cairo/" not in path):
            # not used any more, see share_cairo(); replaced by a library that
            # is always there, since the other ones are numbered by position
            args += ["-change", name, "/usr/lib/libz.1.dylib"]
            continue
        new = os.path.relpath(os.path.join(libs, os.path.basename(name)),
                              folder)
        args += ["-change", name, "@loader_path/" + new]
    if folder == libs:
        # unique, so that it is never taken for the library of another package
        args += ["-id", "/DLC/graph_tool.dylibs/" + os.path.basename(path)]
    # this also renews the (ad hoc) signature
    tool("llvm-install-name-tool", *args, path)


def convert(package, libraries, version, python, output, tmp):
    root = os.path.join(tmp, "wheel")
    site = "lib/python{}/site-packages".format(python)
    pycairo = os.path.join(libraries.package("pycairo"), site, "cairo")
    common.copy_package(os.path.join(package, site), pycairo, root)

    # libtool installs name.so as a link to name.0.so, but there are no links
    # in wheels
    modules = glob.glob(root + "/graph_tool/_vendor/cairo/*.so")
    for path in glob.glob(root + "/graph_tool/**/*.so", recursive=True):
        if os.path.islink(path):
            target = os.path.realpath(path)
            os.remove(path)
            os.rename(target, path)
            modules.append(path)
    if len(modules) < 10:
        raise RuntimeError("modules not found")

    libs = os.path.join(root, "graph_tool.dylibs")
    os.makedirs(libs)
    licenses = {"graph-tool": package + "/info/licenses",
                "pycairo": libraries.package("pycairo") + "/info/licenses"}
    todo = list(modules)
    while todo:
        for name in needed(todo.pop()):
            path = os.path.join(libs, os.path.basename(name))
            if not os.path.exists(path):
                owner, source = libraries.find(os.path.basename(name))
                shutil.copyfile(source, path)
                todo.append(path)
                text = libraries.package(owner) + "/info/licenses"
                if os.path.isdir(text):
                    licenses[owner] = text

    for path in modules:
        tool("llvm-strip", "-x", path)
    # before relocate(), which renews the signatures
    separate_openmp(os.path.join(libs, "libomp.dylib"))
    for path in modules + glob.glob(libs + "/*"):
        if ("/_vendor/cairo/" not in path
            and CAIRO in map(os.path.basename, needed(path))):
            share_cairo(path)
        relocate(path, libs)

    # nothing may refer to a file that is not in the wheel
    for path in modules + glob.glob(libs + "/*"):
        for name in needed(path):
            target = os.path.join(os.path.dirname(path),
                                  name.replace("@loader_path/", ""))
            if (not name.startswith("@loader_path/")
                or not os.path.exists(target)):
                raise RuntimeError(f"{path}: {name} not found")

    tag = "cp{0}-cp{0}-{1}".format(python.replace(".", ""), PLATFORM)
    common.write_dist_info(root, version, tag, licenses)
    common.pack(root, output, version, tag)
    shutil.rmtree(root)


def convert_local(path, output):
    """Convert the package in the file ``path``."""
    m = re.fullmatch(r"graph-tool-base-(.+)-py(3)(\d+)h[^-]*\.conda",
                     os.path.basename(path))
    if m is None:
        raise SystemExit(f"{path}: not a package of graph-tool-base")
    with tempfile.TemporaryDirectory() as tmp:
        package = os.path.join(tmp, "graph-tool")
        unpack(path, package)
        convert(package, Libraries(package, tmp), m[1], f"{m[2]}.{m[3]}",
                output, tmp)


def main():
    if len(sys.argv) == 3 and sys.argv[1].endswith(".conda"):
        convert_local(*sys.argv[1:])
        return

    version, output, *pythons = sys.argv[1:]
    builds = {}
    for f in list_files("graph-tool-base"):
        m = re.search(r"-py(3)(\d+)h[^-]*$", f["basename"])
        if (f["version"] == version and f["attrs"]["subdir"] == "osx-arm64"
            and m is not None):
            python = f"{m[1]}.{m[2]}"
            if (python not in builds or f["attrs"]["build_number"]
                > builds[python]["attrs"]["build_number"]):
                builds[python] = f
    if missing := [p for p in pythons if p not in builds]:
        raise SystemExit(f"conda-forge has no macOS packages of graph-tool "
                         f"{version} (yet) for Python {', '.join(missing)}")

    with tempfile.TemporaryDirectory() as tmp:
        for python in pythons:
            package = os.path.join(tmp, "graph-tool-" + python)
            fetch(builds[python], package)
            libraries = Libraries(package, tmp)
            convert(package, libraries, version, python, output, tmp)
            shutil.rmtree(package)


if __name__ == "__main__":
    main()

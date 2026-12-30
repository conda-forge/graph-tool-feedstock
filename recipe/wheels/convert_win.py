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

"""Convert an installed graph-tool of conda-forge into a wheel for Windows.

usage: convert_win.py PREFIX VERSION OUTPUT

PREFIX is the conda environment in which graph-tool and pycairo are installed.
The libraries that they need are taken from there, and are added to the wheel
by delvewheel, under unique names, since Windows does not load two libraries
with the same name.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import pefile

import common

PLATFORM = "win_amd64"
CORE = "libgraph_tool_core.pyd"
# part of Python itself
PYTHON = re.compile(r"(python\d+|vcruntime140(_1)?)\.dll")


def imports(path):
    """Return the names of the libraries needed by ``path``, in lowercase."""
    with pefile.PE(path, fast_load=True) as pe:
        pe.parse_data_directories(
            [pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
             pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        entries = (getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) +
                   getattr(pe, "DIRECTORY_ENTRY_DELAY_IMPORT", []))
        return [entry.dll.decode().lower() for entry in entries]


def separate_openmp(source, path):
    """Copy the OpenMP library, so that it can be loaded together with others.

    The library registers itself in the process under a fixed name, and aborts
    if there is another copy already, e.g. the one of PyTorch. It is given
    another name (see also convert_osx.py).
    """
    with open(source, "rb") as f:
        data = f.read()
    name = b"\0__KMP_REGISTERED_LIB_%d\0"
    if data.count(name) != 1:
        raise RuntimeError(f"{source}: name of the registration not found")
    with open(path, "wb") as f:
        f.write(data.replace(name, name.replace(b"KMP", b"GRT")))


def get_owners(prefix):
    """Return the folder of the package of each library, by its name."""
    owners = {}
    for path in glob.glob(os.path.join(prefix, "conda-meta", "*.json")):
        with open(path, encoding="utf-8") as f:
            meta = json.load(f)
        for name in meta["files"]:
            if name.lower().endswith(".dll"):
                owners[os.path.basename(name).lower()] = \
                    (meta["name"], meta["extracted_package_dir"])
    return owners


def convert(prefix, version, output):
    site = os.path.join(prefix, "Lib", "site-packages")
    cairo = os.path.join(site, "cairo")
    module, = glob.glob(os.path.join(cairo, "_cairo.*.pyd"))
    python = re.search(r"\.(cp\d+)-", os.path.basename(module))[1]
    tag = f"{python}-{python}-{PLATFORM}"
    owners = get_owners(prefix)

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "wheel")
        common.copy_package(site, cairo, root)
        for path in glob.glob(root + "/**/*.lib", recursive=True):
            os.remove(path)

        common.write_dist_info(root, version, tag, {})
        path = common.pack(root, os.path.join(tmp, "bare"), version, tag)

        dlls = os.path.join(tmp, "dlls")
        os.makedirs(dlls)
        library = os.path.join(prefix, "Library", "bin")
        separate_openmp(os.path.join(library, "libomp.dll"),
                        os.path.join(dlls, "libomp.dll"))

        # the modules find the core library since it is loaded before them
        subprocess.run([sys.executable, "-m", "delvewheel", "repair", path,
                        "--wheel-dir", os.path.join(tmp, "repaired"),
                        "--add-path", os.pathsep.join([dlls, library, prefix]),
                        "--exclude", CORE], check=True)

        path, = glob.glob(os.path.join(tmp, "repaired", "*.whl"))
        shutil.rmtree(root)
        with zipfile.ZipFile(path) as z:
            z.extractall(root)

        # the licenses of all that is in the wheel
        info = os.path.join(root, f"graph_tool-{version}.dist-info")
        packages = {"graph-tool": None, "pycairo": None}
        for name in os.listdir(os.path.join(root, "graph_tool.libs")):
            if not name.lower().endswith(".dll"):
                continue
            original = re.sub(r"-[0-9a-f]{32}(?=\.dll$)", "", name.lower())
            if original not in owners:
                raise RuntimeError(f"{name}: not from a package of conda")
            package, folder = owners[original]
            packages[package] = folder
            print(f"{name}: from {package}")
        for path in glob.glob(os.path.join(prefix, "conda-meta", "*.json")):
            with open(path, encoding="utf-8") as f:
                meta = json.load(f)
            name = {"graph-tool-base": "graph-tool"}.get(meta["name"],
                                                          meta["name"])
            if name in packages and packages[name] is None:
                packages[name] = meta["extracted_package_dir"]
        for name, folder in packages.items():
            source = os.path.join(folder or "", "info", "licenses")
            if folder is not None and os.path.isdir(source):
                shutil.copytree(source, os.path.join(info, "licenses", name))
            else:
                print(f"{name}: no license found")

        # nothing may need a library of conda that is not in the wheel
        files = [path for path in glob.glob(root + "/**/*", recursive=True)
                 if path.lower().endswith((".pyd", ".dll"))]
        present = {os.path.basename(path).lower() for path in files}
        for path in files:
            for name in imports(path):
                if (name in owners and name not in present
                    and not PYTHON.fullmatch(name)):
                    raise RuntimeError(f"{path}: needs {name}")

        return common.pack(root, output, version, tag)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    convert(*sys.argv[1:])

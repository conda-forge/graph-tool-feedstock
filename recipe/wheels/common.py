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

"""Common parts of the wheels for GNU/Linux (pack_linux.py), macOS, and Windows
(convert_osx.py and convert_win.py, in the feedstock of conda-forge)."""

import base64
import csv
import hashlib
import io
import os
import shutil
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))

# The wheels contain a private copy of pycairo, for which there are no wheels
# on PyPI. It is used only if the user has none.
CAIRO_IMPORT = '''\
import sys as _sys
try:
    import cairo as _cairo
except ImportError:
    _p = os.path.abspath(os.path.join(os.path.dirname(__file__), "../_vendor"))
    _sys.path.insert(0, _p)
    try:
        import cairo as _cairo
    finally:
        _sys.path.remove(_p)
'''


def copy_package(site_packages, cairo, root):
    """Copy the installed graph_tool and pycairo to the tree of the wheel."""
    shutil.copytree(os.path.join(site_packages, "graph_tool"),
                    os.path.join(root, "graph_tool"), symlinks=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.la"))
    shutil.copytree(cairo, os.path.join(root, "graph_tool/_vendor/cairo"),
                    ignore=shutil.ignore_patterns("__pycache__"))

    path = os.path.join(root, "graph_tool/draw/__init__.py")
    with open(path, encoding="utf-8") as f:
        source = f.read()
    anchor = "from .. dl_import import dl_import\n"
    if source.count(anchor) != 1:
        raise RuntimeError(f"{path}: no single place for the import of cairo")
    with open(path, "w", encoding="utf-8") as f:
        f.write(source.replace(anchor, CAIRO_IMPORT + anchor))


def write_dist_info(root, version, tag, licenses):
    """Write the metadata; ``licenses`` maps names to files or folders."""
    path = os.path.join(root, f"graph_tool-{version}.dist-info")
    os.makedirs(os.path.join(path, "licenses"))
    with open(os.path.join(HERE, "METADATA.in"), encoding="utf-8") as f:
        metadata = f.read().replace("@VERSION@", version)
    with open(os.path.join(path, "METADATA"), "w", encoding="utf-8") as f:
        f.write(metadata)
    with open(os.path.join(path, "WHEEL"), "w", encoding="utf-8") as f:
        f.write("Wheel-Version: 1.0\nGenerator: graph-tool\n"
                f"Root-Is-Purelib: false\nTag: {tag}\n")
    for name, src in licenses.items():
        dst = os.path.join(path, "licenses", name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(src):
            shutil.copytree(src, dst)
        else:
            shutil.copyfile(src, dst)


def pack(root, output, version, tag):
    """Write the wheel with the contents of ``root``, and return its path."""
    os.makedirs(output, exist_ok=True)
    path = os.path.join(output, f"graph_tool-{version}-{tag}.whl")
    record_name = f"graph_tool-{version}.dist-info/RECORD"
    record = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED,
                         compresslevel=9) as z:
        for folder, dirs, files in os.walk(root):
            dirs.sort()
            for name in sorted(files):
                src = os.path.join(folder, name)
                rel = os.path.relpath(src, root).replace(os.sep, "/")
                if rel == record_name:
                    continue
                with open(src, "rb") as f:
                    data = f.read()
                digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                z.write(src, rel)
                record.append((rel, "sha256=" + digest.rstrip(b"=").decode(),
                               len(data)))
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(
            record + [(record_name, "", "")])
        z.writestr(record_name, buf.getvalue())
    print(f"{path}: {os.path.getsize(path) / 1e6:.1f} MB")
    return path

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

"""Short test of an installed wheel: every module is loaded, and the main
functionality that depends on bundled libraries is used.

usage: test_wheel.py [LEVEL]

LEVEL is the instruction set for which the libraries should be loaded.
"""

import ctypes
import os
import sys
import tempfile

import graph_tool.all as gt
import cairo  # after graph_tool, which provides it if it is not installed


def loaded_libraries():
    """Return the paths of the libraries in the current process."""
    if sys.platform == "darwin":
        dyld = ctypes.CDLL(None)
        dyld._dyld_get_image_name.restype = ctypes.c_char_p
        return {dyld._dyld_get_image_name(i).decode()
                for i in range(dyld._dyld_image_count())}
    if sys.platform == "win32":
        return set()
    with open("/proc/self/maps") as f:
        return {line.split()[-1] for line in f if ".so" in line}


gt.show_config()
gt.seed_rng(42)

g = gt.collection.data["football"]

# inference, and the parallel triangulation of the layout (CGAL and TBB)
state = gt.minimize_nested_blockmodel_dl(g)
assert 5 < len(set(state.levels[0].b.a)) < 20
pos = gt.hfd_layout(g)
gt.sfdp_layout(g)
gt.adjacency(g)
gt.random_graph(100, lambda: 5, directed=False)

with tempfile.TemporaryDirectory() as tmp:
    # drawing
    for ext in ("png", "pdf", "svg"):
        path = os.path.join(tmp, "g." + ext)
        gt.graph_draw(g, pos=pos, output=path)
        assert os.path.getsize(path) > 1000

    # compressed files
    for ext in ("gt", "gt.gz", "gt.bz2", "gt.xz", "gt.zst", "graphml"):
        path = os.path.join(tmp, "g." + ext)
        g.save(path)
        u = gt.load_graph(path)
        assert u.num_edges() == g.num_edges()

# the interactive window, if GTK is installed
if hasattr(gt, "interactive_window"):
    from gi.repository import Gtk
    gt.interactive_window(g, pos=pos, main=False)
    window, = [w for w in Gtk.Window.list_toplevels()
               if isinstance(w, gt.GraphWindow)]
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    assert window.get_mapped()
    print("interactive window: OK")

# C++ exceptions of another library
try:
    gt.shortest_distance(g, source=g.vertex(0), weights=g.new_ep("string"))
except (ValueError, TypeError):
    pass
else:
    raise AssertionError("no exception")

# generators (Boost.Coroutine)
assert sum(1 for _ in gt.all_shortest_paths(g, 0, 50)) > 0

# only one copy of cairo, either the user's or the private one (on Windows,
# pycairo contains its own copy, which cannot be used by others)
libs = loaded_libraries()
if sys.platform != "win32":
    assert sum("libcairo." in os.path.basename(lib) for lib in libs) == 1, libs

if sys.platform == "linux":
    # all libraries have the same level
    levels = {os.path.basename(os.path.dirname(lib)) for lib in libs
              if "/graph_tool/_cpu/" in lib}
    print("instruction set:", *levels)
    if len(sys.argv) > 1:
        expected = "_cpu" if sys.argv[1] == "x86-64" else sys.argv[1]
        assert levels == {expected}, levels

print("OK, with cairo from", os.path.dirname(cairo.__file__))

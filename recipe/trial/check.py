"""Checks of the parts of graph-tool that are specific to Windows."""

import ctypes
import ctypes.wintypes as wt
import os
import sys
import tempfile
import traceback

import numpy as np
import graph_tool.all as gt

bad = 0


def check(f):
    global bad
    try:
        f()
        print(f"{f.__name__}: ok", flush=True)
    except Exception:
        traceback.print_exc()
        print(f"{f.__name__}: WRONG", flush=True)
        bad += 1


def loaded_libraries():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wt.HANDLE
    k.K32EnumProcessModules.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD,
                                        ctypes.c_void_p]
    k.GetModuleFileNameW.argtypes = [wt.HMODULE, wt.LPWSTR, wt.DWORD]
    mods = (wt.HMODULE * 4096)()
    n = wt.DWORD()
    k.K32EnumProcessModules(k.GetCurrentProcess(), mods, ctypes.sizeof(mods),
                            ctypes.byref(n))
    names = []
    for m in mods[:n.value // ctypes.sizeof(wt.HMODULE)]:
        buf = ctypes.create_unicode_buffer(1024)
        k.GetModuleFileNameW(m, buf, 1024)
        names.append(buf.value)
    return names


tmp = tempfile.mkdtemp()
g = gt.collection.data["football"]


@check
def files():
    for name in ["a.gt", "a.gt.gz", "a.gt.bz2", "a.gt.xz", "a.gt.zst", "a.gml",
                 "a.graphml", "a.dot", "gr\u00e4ph \u7db2\u7d61.gt"]:
        path = os.path.join(tmp, name)
        # the second time, an existing file is replaced
        for i in range(2):
            g.save(path)
            u = gt.load_graph(path)
            assert (u.num_vertices(), u.num_edges()) == (115, 613), name
    assert not [f for f in os.listdir(tmp) if f.startswith(".graph-tool")]


@check
def text():
    u = gt.Graph([(0, 1)])
    u.vp.s = u.new_vp("string", vals=["\U0001f600 \u00e4", "&\""])
    u.vp.x = u.new_vp("double", vals=[0.1, 1e-300])
    u.vp.y = u.new_vp("long double", vals=[0.1, 3])
    path = os.path.join(tmp, "t.gml")
    u.save(path)
    w = gt.load_graph(path)
    assert list(w.vp.s) == list(u.vp.s), list(w.vp.s)
    assert list(w.vp.x) == list(u.vp.x), list(w.vp.x)


@check
def int64():
    u = gt.Graph([(0, 1)])
    x = u.new_vp("int64_t", vals=[2**62, -2**62])
    assert list(x) == [2**62, -2**62]
    assert x.a.dtype == np.int64
    # the coefficients do not fit into 32 bits
    k = gt.complete_graph(16)
    p = gt.chromatic_polynomial(k)
    assert max(abs(int(c)) for c in p) > 2**32, p


@check
def exceptions():
    try:
        gt.load_graph(os.path.join(tmp, "missing.gt"))
    except OSError:
        pass
    try:
        gt.shortest_distance(g, weights=g.new_ep("double", val=-1),
                             negative_weights=True)
    except ValueError:
        pass


@check
def parallel():
    print("OpenMP:", gt.openmp_enabled(), gt.openmp_get_num_threads())
    u = gt.random_graph(20000, lambda: 5, directed=False)
    r = []
    for n in [1, 4]:
        gt.openmp_set_num_threads(n)
        r.append(gt.pagerank(u).a.copy())
    assert np.allclose(*r)


@check
def inference():
    gt.seed_rng(42)
    state = gt.minimize_nested_blockmodel_dl(g)
    assert 5 < len(set(state.levels[0].b.a)) < 20


@check
def layouts():
    # with the triangulation of CGAL and TBB
    gt.hfd_layout(g)
    gt.sfdp_layout(g)


@check
def drawing():
    import cairo
    pos = gt.sfdp_layout(g)
    for ext in ["png", "svg", "pdf"]:
        path = os.path.join(tmp, "g." + ext)
        gt.graph_draw(g, pos, vertex_text=g.vertex_index, output=path)
        assert os.path.getsize(path) > 5000, ext
    surface = cairo.ImageSurface.create_from_png(os.path.join(tmp, "g.png"))
    assert len(set(bytes(surface.get_data()))) > 20


gt.show_config()
libs = [x for x in loaded_libraries()
        if any(s in os.path.basename(x).lower()
               for s in ["omp", "cairo", "boost", "graph_tool", "tbb", "msvcp",
                         "vcruntime", "gmp", "gcc", "winpthread", "mkl",
                         "blas"])]
print("\n".join(sorted(libs, key=str.lower)))
sys.exit(bad)

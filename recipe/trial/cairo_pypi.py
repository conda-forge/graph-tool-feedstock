"""Test of the pycairo of PyPI, which contains its own copy of cairo: whether the
cairo library of another package can draw on its contexts, as graph-tool would do
if both were installed with pip.

usage: cairo_pypi.py CAIRO_DLL    (with the pycairo of PyPI on PYTHONPATH)
"""

import ctypes
import sys

import cairo

print("pycairo", cairo.version, cairo.__file__, "with cairo",
      cairo.cairo_version_string())

lib = ctypes.CDLL(sys.argv[1])
lib.cairo_version_string.restype = ctypes.c_char_p
print("other cairo", lib.cairo_version_string().decode())


class PycairoContext(ctypes.Structure):
    """The start of the structure in the header of pycairo."""
    _fields_ = [("refcnt", ctypes.c_ssize_t), ("type", ctypes.c_void_p),
                ("ctx", ctypes.c_void_p)]


p, d = ctypes.c_void_p, ctypes.c_double
lib.cairo_set_source_rgb.argtypes = [p, d, d, d]
lib.cairo_rectangle.argtypes = [p, d, d, d, d]
lib.cairo_fill.argtypes = [p]
lib.cairo_status.argtypes = [p]
lib.cairo_reference.argtypes = [p]
lib.cairo_reference.restype = p
lib.cairo_destroy.argtypes = [p]
lib.cairo_pattern_create_linear.argtypes = [d] * 4
lib.cairo_pattern_create_linear.restype = p
lib.cairo_pattern_add_color_stop_rgb.argtypes = [p, d, d, d, d]
lib.cairo_pattern_destroy.argtypes = [p]
lib.cairo_set_source.argtypes = [p, p]
lib.cairo_select_font_face.argtypes = [p, ctypes.c_char_p, ctypes.c_int,
                                       ctypes.c_int]
lib.cairo_set_font_size.argtypes = [p, d]
lib.cairo_move_to.argtypes = [p, d, d]
lib.cairo_show_text.argtypes = [p, ctypes.c_char_p]

surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 100, 100)
ctx = cairo.Context(surface)
cr = PycairoContext.from_address(id(ctx)).ctx


def pixel(x, y):
    surface.flush()
    i = y * surface.get_stride() + 4 * x
    return tuple(surface.get_data()[i:i + 4])


bad = 0


def check(what, ok):
    global bad
    ok = ok and lib.cairo_status(cr) == 0
    print(f"{what}: {'ok' if ok else 'WRONG'}", flush=True)
    bad += not ok


lib.cairo_reference(cr)
lib.cairo_set_source_rgb(cr, 1, 0, 0)
lib.cairo_rectangle(cr, 0, 0, 50, 50)
lib.cairo_fill(cr)
check("rectangle", pixel(10, 10) == (0, 0, 255, 255))

pat = lib.cairo_pattern_create_linear(0, 0, 100, 0)
lib.cairo_pattern_add_color_stop_rgb(pat, 0, 0, 1, 0)
lib.cairo_pattern_add_color_stop_rgb(pat, 1, 0, 1, 0)
lib.cairo_set_source(cr, pat)
lib.cairo_pattern_destroy(pat)
lib.cairo_rectangle(cr, 50, 50, 50, 50)
lib.cairo_fill(cr)
check("gradient created by the other library",
      pixel(75, 75) == (0, 255, 0, 255))

lib.cairo_set_source_rgb(cr, 0, 0, 1)
lib.cairo_select_font_face(cr, b"sans-serif", 0, 0)
lib.cairo_set_font_size(cr, 40)
lib.cairo_move_to(cr, 0, 95)
lib.cairo_show_text(cr, b"MM")
check("text", any(pixel(x, y)[0] > 100 for x in range(5, 45)
                  for y in range(70, 95)))
lib.cairo_destroy(cr)
sys.exit(bad)

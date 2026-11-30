#!/usr/bin/env python3
"""
Runs the GUI-independent kerfly.core directly (no Tk, no display) and checks
that it produces the same EGV bytes as the baseline recorded from the
unmodified K40 Whisperer 0.71.

Usage:
    .venv/bin/python tests/test_core.py
"""
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
from dataclasses import replace

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, TESTS_DIR)

from kerfly.core.design import Design          # noqa: E402
from kerfly.core.settings import JobSettings   # noqa: E402
from kerfly.core import config, job, loaders, raster  # noqa: E402
from regression import synthetic_image, SVG, DXF, NGC, MANIFEST  # noqa: E402

INKSCAPE = shutil.which("inkscape")

# baseline case name -> (source, operation, JobSettings overrides)
CASES = {
    "png_reng_halftone":      ("png", "Raster_Eng", {}),
    "png_reng_grayscale":     ("png", "Raster_Eng", {"halftone": False}),
    "png_reng_negate":        ("png", "Raster_Eng", {"negate": True}),
    "png_reng_rotate_mirror": ("png", "Raster_Eng", {"rotate": True, "mirror": True}),
    "png_reng_up_step":       ("png", "Raster_Eng", {"engrave_up": True, "raster_step": 0.004}),
    "png_reng_feed":          ("png", "Raster_Eng", {"raster_feed": 200.0}),
    "ngc_gcode":              ("ngc", "Gcode_Cut",  {}),
    "dxf_vcut":               ("dxf", "Vector_Cut", {}),
    "dxf_veng":               ("dxf", "Vector_Eng", {}),
    "svg_vcut":               ("svg", "Vector_Cut", {}),
    "svg_raster_vector_cut":  ("svg", "Raster_Eng+Vector_Eng+Vector_Cut", {}),
    "svg_vcut_no_inside_first": ("svg", "Vector_Cut", {"inside_first": False}),
    "svg_all_b1":             ("svg", "Raster_Eng+Vector_Eng+Vector_Cut", {"board_name": "LASER-B1"}),
}

# Settings given as a K40 Whisperer settings file (upstream spacing quirks
# included), read back through kerfly.core.config.
SETTINGS_FILE_CASES = {
    "svg_vcut_rotate_mirror": ("svg", "Vector_Cut", [
        "( K40 Whisperer Settings: 0.71 )",
        "(k40_whisperer_set mirror        1 )",
        "(k40_whisperer_set rotate        1 )",
        "(k40_whisperer_set designfile    \"/tmp/rotate/mirror/halftone.svg\" )",
    ]),
    "svg_vcut_passes2": ("svg", "Vector_Cut", [
        "(k40_whisperer_set Vcut_passes   2 )",
        "(k40_whisperer_set rapid_feed   0.0 )",
    ]),
    "png_reng_up_step": ("png", "Raster_Eng", [
        "(k40_whisperer_set engraveUP     1 )",
        "(k40_whisperer_set rast_step     0.004 )",
    ]),
}


def load_png(design):
    im = synthetic_image()
    design.reset()
    design.input_dpi = 1000.0
    w, h = im.size
    design.bounds = (0.0, w / design.input_dpi, 0.0, h / design.input_dpi)
    design.raster.set_image(im)


def run_case(name, source, operation, settings, baseline):
    design = Design()
    if source == "png":
        load_png(design)
    elif source == "ngc":
        loaders.load_gcode(NGC, design)
    elif source == "dxf":
        loaders.load_dxf(DXF, design)
    elif source == "svg":
        loaders.load_svg(SVG, design, inkscape_path=INKSCAPE)
    if "Raster_Eng" in operation:
        raster.make_raster_coords(design, settings)
    chunks = job.build_job(design, settings, operation)
    data = job.egv_file_bytes(chunks[0].data)
    digest = hashlib.sha256(data).hexdigest()
    if digest == baseline[name]["sha256"]:
        print("OK    %-26s %8d B" % (name, len(data)))
        return 0
    print("DIFF  %-26s %8d B (baseline %d B)" % (name, len(data), baseline[name]["size"]))
    return 1


def test_settings_file():
    """Round trip and parsing quirks of the settings file."""
    errors = []
    values = {"mirror": True, "rotate": 0, "Vcut_feed": "12.5", "Gcode_power": "0.4",
              "designfile": "/home/u/mirror rotate/a b.svg", "units": "mm"}
    lines = config.format_settings(values, "test")
    back = config.parse_settings(lines)
    expected = {"mirror": "1", "rotate": "0", "Vcut_feed": "12.5", "Gcode_power": "0.4",
                "designfile": "/home/u/mirror rotate/a b.svg", "units": "mm"}
    if back != expected:
        errors.append("round trip: %r" % back)
    s = config.job_settings_from_values(back)
    if not (s.mirror and not s.rotate and s.vcut_feed == 12.5 and s.gcode_power == 0.4):
        errors.append("job settings: %r" % s)
    try:
        config.job_settings_from_values({"Vcut_feed": "abc"})
        errors.append("invalid number accepted")
    except ValueError as e:
        if "Vcut_feed" not in str(e):
            errors.append("error does not name the setting: %s" % e)
    if config.job_settings_from_values({}) != JobSettings():
        errors.append("empty settings differ from defaults")
    for e in errors:
        print("ERROR settings file: " + e)
    if not errors:
        print("OK    settings file parse/format/round trip")
    return len(errors)


def test_images(baseline):
    """Bitmap import: a 1000 dpi PNG must give exactly the baseline laser data;
    transparency, resolution and EXIF orientation are handled."""
    from PIL import Image
    errors = 0
    tmp = tempfile.mkdtemp()
    png = os.path.join(tmp, "synthetic.png")
    synthetic_image().save(png, dpi=(1000, 1000))
    w, h, dpi = loaders.read_image_info(png)
    for name, overrides in (("png_reng_halftone", {}), ("png_reng_grayscale", {"halftone": False}),
                            ("png_reng_negate", {"negate": True})):
        design = Design()
        loaders.load_image(png, design, dpi)
        settings = JobSettings(**overrides)
        raster.make_raster_coords(design, settings)
        data = job.egv_file_bytes(job.build_job(design, settings, "Raster_Eng")[0].data)
        ok = hashlib.sha256(data).hexdigest() == baseline[name]["sha256"]
        print("%-5s image import %-17s == baseline" % ("OK" if ok else "DIFF", name))
        errors += 0 if ok else 1

    # transparency counts as white; 300 dpi image is resampled to 1000 dpi
    rgba = Image.new("RGBA", (300, 150), (0, 0, 0, 0))
    for x in range(100):
        for y in range(150):
            rgba.putpixel((x, y), (0, 0, 0, 255))
    path = os.path.join(tmp, "alpha.png")
    rgba.save(path, dpi=(300, 300))
    design = Design()
    loaders.load_image(path, design, loaders.read_image_info(path)[2])
    im = design.raster.image
    ok = (im.size == (1000, 500) and im.getpixel((100, 250)) == 0 and im.getpixel((900, 250)) == 255
          and abs(design.bounds[1] - 1.0) < 1e-9 and abs(design.bounds[3] - 0.5) < 1e-9)
    print("%-5s image import: transparency is white, 300 dpi -> 1 x 0.5 in at 1000 dpi" % ("OK" if ok else "FAIL"))
    errors += 0 if ok else 1

    # EXIF orientation 6 (rotate 90 degrees) swaps width and height
    jpg = os.path.join(tmp, "rotated.jpg")
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (200, 100), "white").save(jpg, exif=exif, dpi=(100, 100))
    info = loaders.read_image_info(jpg)
    design = Design()
    loaders.load_image(jpg, design, 100)
    ok = info[:2] == (100, 200) and design.raster.image.size == (1000, 2000)
    print("%-5s image import: EXIF rotation applied %s" % ("OK" if ok else "FAIL", info))
    errors += 0 if ok else 1
    shutil.rmtree(tmp)
    return errors


def test_layout(baseline):
    """Element placement and compiling several elements into one job."""
    from kerfly.core.layout import Element, compile_layout
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s layout: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    # a single unchanged element is passed through: identical laser data
    d = Design()
    loaders.load_dxf(DXF, d)
    e = Element(d, x=1.0, y=-2.0)
    out, origin = compile_layout([e])
    data = job.egv_file_bytes(job.build_job(out, JobSettings(), "Vector_Cut")[0].data)
    check("single element passes through", out is d and origin == (1.0, -2.0)
          and hashlib.sha256(data).hexdigest() == baseline["dxf_vcut"]["sha256"])

    # geometry: 60 x 40 mm DXF rotated 90 degrees -> 40 x 60 mm, corners mapped
    d = Design()
    loaders.load_dxf(DXF, d)
    w0, h0 = d.bounds[1] - d.bounds[0], d.bounds[3] - d.bounds[2]
    e = Element(d, x=0.5, y=-0.5, rotation=90)
    w, h = e.size
    f = e.transform()
    xmin, xmax, ymin, ymax = d.bounds
    tl = f(xmin, ymax)        # source top-left -> after +90 (ccw) it is bottom-left
    check("rotate 90 swaps size", abs(w - h0) < 1e-9 and abs(h - w0) < 1e-9, "(%.3f x %.3f in)" % (w, h))
    check("rotate 90 maps corner", abs(tl[0] - 0.5) < 1e-9 and abs(tl[1] - (-0.5 - h)) < 1e-9, "(%s)" % (tl,))
    e.set_size(2.0, 1.0)
    check("set_size with 90 degree rotation", abs(e.size[0] - 2.0) < 1e-9 and abs(e.size[1] - 1.0) < 1e-9)

    # two elements: union bounds, loops kept apart, rasters composited
    a = Design()
    loaders.load_dxf(DXF, a)
    b = Design()
    load_png(b)                               # 0.6 x 0.4 in raster at 1000 dpi
    ea = Element(a, x=0.0, y=0.0)
    eb = Element(b, x=3.0, y=-1.0, scale_x=2.0, scale_y=2.0)
    out, origin = compile_layout([ea, eb])
    # the merged design has its own frame from (0, 0), like a loaded file; origin = bed top-left
    xmin, ymax = origin
    w, h = out.bounds[1] - out.bounds[0], out.bounds[3] - out.bounds[2]
    ymin = ymax - h
    cut_loops = len({row[2] for row in out.vector_cut.ecoords})
    src_loops = len({row[2] for row in a.vector_cut.ecoords})
    im = out.raster.image
    ok_bounds = out.bounds[0] == 0.0 and out.bounds[2] == 0.0 and abs(xmin) < 1e-9 \
        and abs(w - 4.2) < 1e-9 and abs(ymax) < 1e-9 and abs(ymin - min(-1.8, ea.bounds[2])) < 1e-9
    check("two elements: bounds", ok_bounds, "(%s, origin %s)" % (out.bounds, origin))
    check("two elements: vector loops kept", cut_loops == src_loops)
    # the dark disc of the synthetic image (centre 300,200 px) lands at
    # x = 3.0 + 2*0.3 in, y = -1.0 - 2*0.2 in
    px = int(round((3.6 - xmin) * 1000))
    py = int(round((ymax - (-1.4)) * 1000))
    check("two elements: raster placed and scaled", im.size == (4200, max(1800, int(round(-ea.bounds[2] * 1000))))
          and im.getpixel((px, py)) == 0 and im.getpixel((100, 100)) == 255, "(%s)" % (im.size,))
    settings = JobSettings()
    raster.make_raster_coords(out, settings)
    chunks = job.build_job(out, settings, "Raster_Eng+Vector_Eng+Vector_Cut")
    check("two elements: job generated", len(chunks) == 1 and len(chunks[0].data) > 1000)
    return errors


def test_shapes():
    """Drawn shapes: sizes, operations, even-odd fill, job generation."""
    import math
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s shapes: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def size_mm(d):
        b = d.bounds
        return round((b[1] - b[0]) * 25.4, 6), round((b[3] - b[2]) * 25.4, 6)

    d = build_design(ShapeSpec("rectangle", 40, 20, corner_radius=5))
    check("rectangle 40 x 20 mm, rounded, cut", size_mm(d) == (40.0, 20.0) and d.vector_cut.ecoords
          and not d.vector_engrave.ecoords)
    d = build_design(ShapeSpec("ellipse", 30, 10, operation="engrave"))
    check("ellipse 30 x 10 mm, engrave", size_mm(d) == (30.0, 10.0) and d.vector_engrave.ecoords)
    d = build_design(ShapeSpec("polygon", 25, 25, sides=6))
    loops = {row[2] for row in d.vector_cut.ecoords}
    check("hexagon: one closed loop with 7 points", len(loops) == 1 and len(d.vector_cut.ecoords) == 7)
    d = build_design(ShapeSpec("line", 30, -10))
    check("line 30 x 10 mm (up-right)", size_mm(d) == (30.0, 10.0) and len(d.vector_cut.ecoords) == 2)
    outer = [(10 + 10 * math.cos(a / 60 * 2 * math.pi), 10 + 10 * math.sin(a / 60 * 2 * math.pi)) for a in range(60)]
    inner = [(10 + 4 * math.cos(a / 60 * 2 * math.pi), 10 + 4 * math.sin(a / 60 * 2 * math.pi)) for a in range(60)]
    d = build_design(ShapeSpec("text", operation="fill", text_outlines=[outer, inner]))
    im = d.raster.image
    check("fill keeps holes (even-odd)", im.getpixel((im.width // 2, im.height // 2)) == 255
          and im.getpixel((im.width // 2, int(im.height * 0.15))) == 0)
    settings = JobSettings()
    raster.make_raster_coords(d, settings)
    check("filled shape gives a raster job", len(job.build_job(d, settings, "Raster_Eng")[0].data) > 100)
    tri = [(0.0, 0.0), (30.0, 0.0), (15.0, 20.0)]
    closed = build_design(ShapeSpec(kind="polyline", points=tri, closed_path=True))
    opened = build_design(ShapeSpec(kind="polyline", points=tri, closed_path=False))
    filled = build_design(ShapeSpec(kind="polyline", points=tri, closed_path=True, operation="fill"))
    no_fill_open = build_design(ShapeSpec(kind="polyline", points=tri, closed_path=False, operation="fill"))
    check("polyline: closed has 3 sides, open 2, closed can be filled, open cannot",
          len(closed.vector_cut.ecoords) == 4 and len(opened.vector_cut.ecoords) == 3
          and filled.raster.image is not None and no_fill_open.raster.image is None
          and abs(size_mm(closed)[0] - 30) < 1e-6 and abs(size_mm(closed)[1] - 20) < 1e-6,
          "(points: closed %d, open %d)" % (len(closed.vector_cut.ecoords), len(opened.vector_cut.ecoords)))
    return errors


def test_layers(baseline):
    """Default layers give byte-identical laser data; extra layers add stages."""
    from kerfly.core.layers import CUT, Layer, build_layers_job, default_layers
    from kerfly.core.layout import Element
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s layers: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def run(source, settings, layers=None, extra=None):
        d = Design()
        if source == "svg":
            loaders.load_svg(SVG, d, inkscape_path=INKSCAPE)
        elif source == "dxf":
            loaders.load_dxf(DXF, d)
        elif source == "png":
            load_png(d)
        elements = [Element(d, x=1.0, y=-1.0)]
        if extra is not None:
            extra(elements, layers)
        return build_layers_job(elements, layers or default_layers(), settings)

    def egv_digest(chunks):
        return hashlib.sha256(job.egv_file_bytes(chunks[0].data)).hexdigest()

    if INKSCAPE:
        chunks, origin = run("svg", JobSettings())
        check("default layers, SVG raster+engrave+cut == baseline",
              egv_digest(chunks) == baseline["svg_raster_vector_cut"]["sha256"] and origin == (1.0, -1.0))
        layers = default_layers()
        for layer in layers:
            layer.power = {"raster": 0.3, "engrave": 0.6, "cut": 0.9, "gcode": 0.5}[layer.kind]
        chunks, _o = run("svg", JobSettings(power_per_stage=True), layers)
        expected = open(os.path.join(TESTS_DIR, "baseline", "usb_m3_power_levels.usb"), "rb").read()
        sent = b"".join(bytes(c.data) for c in chunks)
        powers = [round(c.power, 6) for c in chunks]
        check("M3 power per layer matches baseline data", powers == [9.0, 18.0, 27.0]
              and all(bytes(c.data) in expected for c in chunks) and len(sent) > 1000)
    chunks, _o = run("dxf", JobSettings(), default_layers())
    check("default layers, DXF == baseline (cut + engrave stages)",
          egv_digest(chunks) == hashlib.sha256(job.egv_file_bytes(
              job.build_job(_dxf_design(), JobSettings(), "Vector_Eng+Vector_Cut")[0].data)).hexdigest())
    chunks, _o = run("png", JobSettings())
    check("default layers, PNG raster == baseline", egv_digest(chunks) == baseline["png_reng_halftone"]["sha256"])

    # two cut layers: a second element on its own, slower cut layer
    def two_cut_layers(elements, layers):
        d2 = Design()
        loaders.load_dxf(DXF, d2)
        e2 = Element(d2, x=4.0, y=-1.0)
        slow = Layer(CUT, name="slow", speed=3.0, passes=2)
        layers.append(slow)
        e2.layers[CUT] = slow.id
        elements.append(e2)
    layers = default_layers()
    chunks, origin = run("dxf", JobSettings(), layers, two_cut_layers)
    data = bytes(chunks[0].data)
    check("two cut layers: one job, both stages, origin at the layout corner",
          len(chunks) == 1 and origin == (1.0, -1.0) and data.count(b"@") >= 2, "(%d bytes)" % len(data))
    # a layer with one untransformed element among others: its data in bed coordinates
    from kerfly.core.layers import compile_layer, default_layers
    from kerfly.core.shapes import ShapeSpec, build_design
    c = ShapeSpec(kind="ellipse", width=20, height=20, operation="cut")
    r = ShapeSpec(kind="rectangle", width=40, height=10, operation="engrave")
    ce = Element(build_design(c), x=1.0, y=-3.0, shape=c)
    re_ = Element(build_design(r), x=4.0, y=-0.5, shape=r)
    lay = default_layers()
    cut_layer = [l for l in lay if l.kind == "cut"][0]
    d, o = compile_layer([ce, re_], cut_layer, lay)
    # design frame -> bed: the design's top-left corner is at the origin
    xs = [row[0] - d.bounds[0] + o[0] for row in d.vector_cut.ecoords]
    ys = [row[1] - d.bounds[3] + o[1] for row in d.vector_cut.ecoords]
    ok = abs(min(xs) - 1.0) < 1e-6 and abs(max(ys) + 3.0) < 1e-6 and d.bounds[0] == 0.0 and o == (1.0, -0.5)
    print("%-5s layers: lone untransformed part of a bigger layout keeps its bed position %s"
          % ("OK" if ok else "FAIL", (round(min(xs), 4), round(max(ys), 4))))
    errors += 0 if ok else 1
    return errors


def test_job_position():
    """The laser data put every part where the layout shows it. The raster scan
    lines are measured from the bottom of the image, so a merged layout whose
    frame does not start at y = 0 was engraved too high (real laser test,
    November 2026: the head ran up into the frame)."""
    from PIL import Image
    from kerfly.core.layers import RASTER, compile_layer, default_layers
    from kerfly.core.layout import Element, compile_layout
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s job position: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def photo(x, y, **kw):
        d = Design()
        d.input_dpi = 1000.0
        d.raster.set_image(Image.new("L", (1000, 500), 0))          # 1 x 0.5 in, all black
        d.bounds = (0.0, 1.0, 0.0, 0.5)
        return Element(d, x=x, y=y, **kw)

    def cut(x, y):
        d = Design()
        d.vector_cut.set_ecoords([[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1], [0, 0, 1]])
        d.bounds = (0.0, 1.0, 0.0, 1.0)
        return Element(d, x=x, y=y)

    layers = default_layers()
    raster_layer = [l for l in layers if l.kind == RASTER][0]
    settings = JobSettings()
    cases = [("photo alone", [photo(2.0, -3.0)]),
             ("photo below a cut shape", [photo(2.0, -2.0), cut(4.0, -1.0)]),
             ("scaled photo", [photo(2.0, -3.0, scale_x=0.5, scale_y=0.5)]),
             ("rotated photo with a cut shape", [photo(2.0, -3.0, rotation=90), cut(0.5, -0.5)])]
    for name, elements in cases:
        d, origin = compile_layer(elements, raster_layer, layers)
        raster.make_raster_coords(d, settings)
        xmin, _xmax, _ymin, ymax = d.origin_bounds(settings)
        # where the job sends the head for the first scan line (as build_job / egv do it)
        first_y = origin[1] + d.raster.ecoords[0][1] - ymax
        first_x = origin[0] + min(r[0] for r in d.raster.ecoords)
        top, left = elements[0].bounds[3], elements[0].bounds[0]
        check("raster starts at the photo: " + name,
              abs(first_y - top) < 0.003 and abs(first_x - left) < 0.003,
              "(head %.3f, %.3f in; photo top-left %.3f, %.3f in)" % (first_x, first_y, left, top))

    # trace boundary of a photo and a cut shape stays around them (it used to reach far above)
    elements = [photo(2.0, -2.0), cut(4.0, -1.0)]
    d, origin = compile_layout(elements)
    raster.make_raster_coords(d, settings)
    trace = job.make_trace_path(d, settings)
    xmin, _xmax, _ymin, ymax = d.origin_bounds(settings)
    ys = [origin[1] + p[1] - ymax for p in trace]
    check("trace stays within the layout", max(ys) < -1.0 + 0.003 and min(ys) > -2.5 - 0.003,
          "(y %.3f .. %.3f in, layout -2.500 .. -1.000)" % (min(ys), max(ys)))

    # the trace loop starts at the corner where the head is (top-left), with and without
    # pyclipper (pyclipper started it at the upper right: the head ran along the top edge first)
    rect = Design()
    rect.vector_cut.set_ecoords([[0, 0, 1], [2, 0, 1], [2, 1, 1], [0, 1, 1], [0, 0, 1]])
    rect.bounds = (0.0, 2.0, 0.0, 1.0)
    starts = []
    saved = job.PYCLIPPER
    for clip in (False, saved):
        job.PYCLIPPER = clip
        try:
            t = job.make_trace_path(rect, replace(settings, trace_from_corner=True))
        finally:
            job.PYCLIPPER = saved
        starts.append((round(t[0][0], 3), round(t[0][1], 3)) + ((t[0][:2] == t[-1][:2]),))
    check("trace starts at the top-left corner", all(st == (0.0, 1.0, True) for st in starts),
          "(start, closed: %s)" % (starts,))

    # safety check before sending: the whole job stays on a 12 x 8 in bed ...
    from kerfly.core.layers import build_layers_job
    chunks, origin = build_layers_job([photo(2.0, -2.0), cut(4.0, -1.0)], default_layers(), settings)
    reach = chunks[0].reach
    check("safety check: a correct job passes", reach is not None
          and job.reach_problem(reach, origin, 12.0, 8.0, settings) is None
          and abs(origin[1] + reach[3] - (-1.0)) < 0.003, "(reach %s)" % (reach,))
    # ... and stops the old fault: a raster design in bed coordinates (bottom not at 0)
    bad = Design()
    bad.input_dpi = 1000.0
    bad.raster.set_image(Image.new("L", (1000, 500), 0))
    bad.bounds = (2.0, 3.0, -2.5, -2.0)
    raster.make_raster_coords(bad, settings)
    reach = job.build_job(bad, settings, job.RASTER_ENG)[0].reach
    problem = job.reach_problem(reach, (2.0, -2.0), 12.0, 8.0, settings)
    # bug report form address (field ids of .github/ISSUE_TEMPLATE/*.yml)
    from urllib.parse import parse_qs, urlparse
    from kerfly.core import diag
    q = parse_qs(urlparse(diag.issue_url("laser", "9.9.9", "LASER-M3")).query)
    forms = os.path.join(ROOT_DIR, ".github", "ISSUE_TEMPLATE")
    ok = q.get("template") == ["laser_problem.yml"] and q.get("version") == ["9.9.9"] \
        and q.get("board") == ["LASER-M3"] and q.get("system", [""])[0] != ""
    for kind, fname in diag.ISSUE_TEMPLATES.items():
        text = open(os.path.join(forms, fname), encoding="utf-8").read()
        ok = ok and all("id: %s\n" % f in text for f in ("version", "system", "board", "report"))
    check("bug report form: version, system and board filled in", ok, "(%s)" % q)
    # the user guide address points to a page that exists in docs/ (the website)
    pages = {lang: diag.guide_url(lang)[len(diag.WEBSITE_URL):] for lang in ("en", "pl", "de")}
    check("user guide: page in the language, English otherwise",
          pages == {"en": "guide.html", "pl": "pl/guide.html", "de": "guide.html"}
          and all(os.path.exists(os.path.join(ROOT_DIR, "docs", p.replace(".html", ".md"))) for p in pages.values()),
          "(%s)" % pages)
    check("safety check: a job running above the bed is refused",
          problem is not None and problem[0] == "top", "(%s)" % (problem,))
    return errors


def test_materials():
    """Material library: export, import, merge by name."""
    from kerfly.core import materials as ml
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "lib.json")
    lib = ml.example_materials()
    ml.export_library(lib, path)
    back = ml.import_library(path)
    same = [(m.name, m.thickness_mm, {k: vars(v) for k, v in m.settings.items()}) for m in lib] == \
        [(m.name, m.thickness_mm, {k: vars(v) for k, v in m.settings.items()}) for m in back]
    changed = ml.import_library(path)
    changed[0].settings["cut"].speed = 99.0
    changed.append(ml.Material("MDF 3 mm", 3.0))
    changed[0].name = changed[0].name.upper()            # same name, other case: replaces
    merged, added, replaced = ml.merge_materials(lib, changed)
    ok = same and added == 1 and replaced == len(lib) and len(merged) == len(lib) + 1 \
        and merged[0].settings["cut"].speed == 99.0
    print("%-5s materials: export / import / merge (added %d, replaced %d)" % ("OK" if ok else "FAIL", added, replaced))
    shutil.rmtree(tmp)
    return 0 if ok else 1


def _dxf_design():
    d = Design()
    loaders.load_dxf(DXF, d)
    return d


def test_arrange():
    """Mirror, align and distribute elements on the bed."""
    from PIL import Image, ImageChops
    from kerfly.core.layout import Element, align, compile_layout, distribute, mirror, selection_bounds
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s arrange: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def near(a, b, tol=1e-9):
        return all(abs(p - q) < tol for p, q in zip(a, b))

    d = Design()
    loaders.load_dxf(DXF, d)
    e = Element(d, x=1.0, y=-1.0, rotation=30)
    before = e.bounds
    def bed_rows(design, origin):                              # design frame -> bed coordinates
        return [(r[0] - design.bounds[0] + origin[0], r[1] - design.bounds[3] + origin[1])
                for r in design.vector_cut.ecoords]
    plain, o1 = compile_layout([Element(d, x=1.0, y=-1.0, rotation=30, scale_x=1.0000001)])
    mirror(e, horizontal=True)
    flipped, o2 = compile_layout([e])
    # every point is reflected about the vertical line through the centre
    cx = (before[0] + before[1]) / 2.0
    a = sorted((round(2 * cx - x, 6), round(y, 6)) for x, y in bed_rows(plain, o1))
    b = sorted((round(x, 6), round(y, 6)) for x, y in bed_rows(flipped, o2))
    check("horizontal mirror of a rotated element reflects every point", near(e.bounds, before, 1e-6)
          and len(a) == len(b) and all(near(p, q, 1e-5) for p, q in zip(a, b)))
    mirror(e, horizontal=True)
    check("mirroring twice gives the original placement",
          near((e.x, e.y, e.scale_x, e.scale_y, e.rotation), (1.0, -1.0, 1.0, 1.0, 30.0), 1e-9))

    img = Image.new("L", (40, 20), 255)
    img.paste(0, (0, 0, 10, 20))                              # black stripe on the left quarter
    png = os.path.join(tempfile.mkdtemp(), "stripe.png")
    img.save(png, dpi=(100, 100))
    r = Design()
    loaders.load_image(png, r, 100)                          # 0.4 x 0.2 in
    re = Element(r, x=0.5, y=-0.5)
    mirror(re, horizontal=True)
    out, _o = compile_layout([re, Element(d, x=3.0, y=-0.5)])  # two elements: the raster is redrawn
    im = out.raster.image
    px = im.width * 0.4 / (out.bounds[1] - out.bounds[0])    # pixels across the image element
    row = int(im.height * 0.1 / (out.bounds[3] - out.bounds[2]))   # 0.1 in below the top: inside the image
    black = [x for x in range(int(px)) if im.getpixel((x, row)) < 128]
    check("raster mirror moves the stripe to the right", bool(black) and min(black) >= 0.7 * px
          and max(black) <= px + 2, "(stripe %s..%s of %d px)" % (min(black or [0]), max(black or [0]), px))

    a1, a2, a3 = Element(d, x=0.2, y=-0.3), Element(d, x=1.7, y=-1.1, scale_x=0.5), Element(d, x=4.0, y=-0.6)
    frame = selection_bounds([a1, a2, a3])
    align([a1, a2, a3], "left", frame)
    left_ok = all(abs(e.bounds[0] - 0.2) < 1e-9 for e in (a1, a2, a3))
    align([a1, a2, a3], "vcenter", (0.0, 10.0, -8.0, 0.0))
    mid_ok = all(abs((e.bounds[2] + e.bounds[3]) / 2.0 + 4.0) < 1e-9 for e in (a1, a2, a3))
    check("align left and to the middle of a frame", left_ok and mid_ok)

    b1, b2, b3 = Element(d, x=0.0, y=-1.0), Element(d, x=3.5, y=-1.0, scale_x=0.5), Element(d, x=6.0, y=-1.0)
    distribute([b3, b1, b2], horizontal=True)
    g1 = b2.bounds[0] - b1.bounds[1]
    g2 = b3.bounds[0] - b2.bounds[1]
    check("distribute: equal gaps, ends stay", abs(g1 - g2) < 1e-9 and b1.x == 0.0 and b3.x == 6.0,
          "(gaps %.4f, %.4f in)" % (g1, g2))
    c1, c2, c3 = Element(d, x=0.0, y=0.0), Element(d, x=0.5, y=-2.0), Element(d, x=3.0, y=-4.0)
    how = distribute([c1, c2, c3], horizontal=True)          # too wide for gaps: centres spaced evenly
    cs = [(e.bounds[0] + e.bounds[1]) / 2.0 for e in (c1, c2, c3)]
    check("distribute overlapping elements by their centres", how[0] == "centres"
          and abs((cs[1] - cs[0]) - (cs[2] - cs[1])) < 1e-9 and c1.x == 0.0 and c3.x == 3.0)
    s1, s2, s3 = Element(d, x=1.0, y=0.0), Element(d, x=1.0, y=-2.0), Element(d, x=1.0, y=-4.0)
    check("distribute along a line they are centred on: nothing moves",
          distribute([s1, s2, s3], horizontal=True) == ("in_line", 0.0) and (s1.x, s2.x, s3.x) == (1.0, 1.0, 1.0))
    from kerfly.core.layout import mirror_about, rotate_about, units
    g1, g2, lone = Element(d, x=0.0, y=0.0, group="g"), Element(d, x=3.0, y=0.0, group="g"), Element(d, x=6.0, y=-2.0)
    parts = units([g1, lone, g2])
    check("units: a group is one unit", len(parts) == 2 and hasattr(parts[0], "elements"))
    align(parts, "bottom", (0.0, 10.0, -5.0, 0.0))
    check("align moves a group as a whole", abs(g1.y - g2.y) < 1e-12 and abs(min(g1.bounds[2], g2.bounds[2]) + 5) < 1e-9
          and abs(lone.bounds[2] + 5) < 1e-9)
    c0 = (g1.centre, g2.centre)
    rotate_about([g1, g2], 90, 3.0, -1.0)
    rotate_about([g1, g2], -90, 3.0, -1.0)
    back = all(abs(a - b) < 1e-9 for p, q in zip(c0, (g1.centre, g2.centre)) for a, b in zip(p, q))
    mirror_about([g1, g2], True, 0.0, 0.0)
    mirrored = abs(g1.centre[0] + c0[0][0]) < 1e-9 and g1.scale_x < 0
    check("rotate a group about a point and back; mirror about an axis", back and mirrored)
    return errors


def test_curves():
    """Paths with Bezier curves: arcs, node edits, joining, reading SVG / DXF curves."""
    import math
    from kerfly.core import curves as C
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s curves: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    circle = C.join_segments(C.arc_segments(0, 0, 10, 0, 360), 1e-9)
    err = max(abs(math.hypot(x, y) - 10) for x, y in C.flatten(circle)[0])
    check("circle from Bezier arcs is round and closed", circle[0]["closed"] and err < 0.025, "(error %.4f mm)" % err)
    b = C.bulge_segments(0, 0, 2, 0, 1.0)
    bottom = b[len(b) // 2 - 1][3]                                   # half way round
    check("DXF bulge +1 is a half circle below the chord", abs(b[-1][3][0] - 2) < 1e-9
          and abs(bottom[0] - 1) < 1e-9 and abs(bottom[1] + 1) < 1e-9)
    sq = C.from_polylines([[(0, 0), (10, 0), (10, 10), (0, 10)]], [True])
    i = C.insert_node(sq, 0, 0, 0.5)
    check("insert a node in a line", i == 1 and sq[0]["nodes"][1][:2] == [5.0, 0.0])
    C.make_curve(sq, 0, 1)
    curvy = C.segments_of(sq[0])
    check("make curve gives handles", C.is_curve(curvy[0]) and C.is_curve(curvy[1]))
    C.smooth_node(sq, 0, 1, symmetric=True)
    n = sq[0]["nodes"][1]
    check("symmetric node: handles in line, same length", C._is_smooth(n)
          and abs(math.hypot(n[2] - n[0], n[3] - n[1]) - math.hypot(n[4] - n[0], n[5] - n[1])) < 1e-9)
    C.move_handle(sq, 0, 1, "out", n[0] + 3, n[1] + 3)
    check("moving one handle of a smooth node turns the other", C._is_smooth(sq[0]["nodes"][1]))
    seg = C.segments_of(sq[0])[0]
    left, right = C.split_cubic(seg, 0.3)
    check("splitting a curve keeps its shape", all(
        math.hypot(*(a - b for a, b in zip(C.bezier_point(left, t), C.bezier_point(seg, 0.3 * t)))) < 1e-9
        for t in (0.0, 0.5, 1.0)))
    C.make_line(sq, 0, 1)
    check("make line removes the handles", not any(C.is_curve(s) for s in C.segments_of(sq[0])[:2]))
    check("delete keeps at least a triangle", C.delete_node(sq, 0, 1) and not C.delete_node(
        C.from_polylines([[(0, 0), (1, 0), (0, 1)]], [True]), 0, 0))
    C.break_at(sq, 0, 2)
    check("break a closed path opens it at the node", not sq[0]["closed"] and len(sq[0]["nodes"]) == 5)
    line = [(x * 0.1, 0.001 * ((-1) ** x)) for x in range(100)]
    check("simplify drops points on a straight line", len(C.simplify(line, 0.01)) == 2)
    sm = C.smooth_path([(0, 0), (10, 5), (20, 0), (30, 5)], False)
    check("smooth path passes through the points", [n[:2] for n in sm[0]["nodes"]] == [[0, 0], [10, 5], [20, 0], [30, 5]]
          and sm[0]["nodes"][1][4] is not None)
    from kerfly.core.hatch import hatch_lines
    sq = [[(0, 0), (10, 0), (10, 10), (0, 10)]]
    ring = sq + [[(3, 3), (7, 3), (7, 7), (3, 7)]]
    lines = hatch_lines(sq, 1.0, 0)
    check("hatch: 10 mm square, 1 mm spacing -> 10 lines, zigzag", len(lines) == 10
          and lines[0][0][0] < lines[0][1][0] and lines[1][0][0] > lines[1][1][0])
    holed = hatch_lines(ring, 1.0, 0)
    check("hatch keeps holes empty", len(holed) == 14 and not any(3 < (a[0] + b[0]) / 2 < 7 and 3 < a[1] < 7
                                                                  for a, b in holed))
    hd = build_design(ShapeSpec(kind="rectangle", width=10, height=10, operation="hatch",
                                hatch_spacing=1.0, hatch_angle=0.0))
    check("hatched rectangle: engrave lines, no cut, no raster", hd.vector_engrave.ecoords and not hd.vector_cut.ecoords
          and hd.raster.image is None and abs(hd.bounds[1] * 25.4 - 10) < 1e-9)
    from kerfly.core.shapes import with_tabs
    pieces = with_tabs([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)], 4, 1.0)
    cut_len = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for p in pieces for a, b in zip(p, p[1:]))
    check("bridges: 4 x 1 mm leave 36 mm of a 40 mm square", len(pieces) == 4 and abs(cut_len - 36) < 1e-9)
    tabbed = build_design(ShapeSpec(kind="rectangle", width=10, height=10, operation="cut", tabs=4, tab_width=1.0))
    loops = {r[2] for r in tabbed.vector_cut.ecoords}
    check("rectangle with bridges is cut in 4 pieces", len(loops) == 4)
    design = build_design(ShapeSpec(kind="path", subpaths=circle, operation="fill"))
    check("a closed path can be filled", design.raster.image is not None)
    found = C.svg_segments(SVG)
    check("SVG curves: red and blue strokes", len(found["cut"]) > 4 and len(found["engrave"]) > 2)
    dx = C.dxf_segments(DXF, 1 / 25.4)
    check("DXF curves: arcs stay curves", any(s[1] is not None for s in dx["cut"] + dx["engrave"]))
    return errors


def test_pattern_fill():
    """Pattern fills: every pattern stays inside the shape, out of its holes and
    `margin` away from the outline; the outline keeps its own part; saved in projects."""
    import math
    from kerfly.core import patterns, project
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design, element_contains
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s pattern fill: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    outer = [(0, 0), (100, 0), (100, 60), (0, 60), (0, 0)]
    hole = [(30, 20), (70, 20), (70, 40), (30, 40), (30, 20)]

    def dist_to_outline(x, y):
        best = 1e9
        for ring in (outer, hole):
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                ex, ey = x2 - x1, y2 - y1
                t = max(0.0, min(1.0, ((x - x1) * ex + (y - y1) * ey) / (ex * ex + ey * ey)))
                best = min(best, math.hypot(x1 + t * ex - x, y1 + t * ey - y))
        return best

    for code in patterns.PATTERN_CODES:
        for margin in (0.0, 2.0):
            lines = patterns.pattern_lines(code, [outer, hole], 5.0, 20.0, margin)
            pts = [p for line in lines for p in line]
            # points on the polylines and in the middle of every piece
            mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for line in lines for a, b in zip(line, line[1:])]
            bad_hole = [p for p in mids if 30 < p[0] < 70 and 20 < p[1] < 40]
            bad_out = [p for p in pts + mids if not (-1e-6 <= p[0] <= 100 + 1e-6 and -1e-6 <= p[1] <= 60 + 1e-6)]
            near = min((dist_to_outline(*p) for p in pts + mids), default=0.0)
            ok = len(lines) > 3 and not bad_hole and not bad_out and (margin == 0 or near >= margin - 0.02)
            check("%s, margin %g mm: inside, holes empty" % (code, margin), ok,
                  "(%d lines, closest %.3f mm)" % (len(lines), near))

    # the same pattern every time (Truchet's tiles look random but are fixed: the laser data do not change)
    again = [patterns.pattern_lines(c, [outer, hole], 5.0, 20.0, 0.0) == patterns.pattern_lines(c, [outer, hole], 5.0,
                                                                                             20.0, 0.0)
             for c in ("truchet", "spiral", "hilbert", "scales")]
    check("patterns are the same every time (Truchet, spiral, Hilbert, scales); %d patterns"
          % len(patterns.PATTERN_CODES), all(again) and len(patterns.PATTERN_CODES) == 19, "(%s)" % again)

    # shapes: the cut outline stays a cut part, the pattern is an engrave part
    cut = build_design(ShapeSpec(kind="ellipse", width=60, height=40, operation="cut",
                                 fill_pattern="waves", fill_spacing=3.0))
    plain = build_design(ShapeSpec(kind="ellipse", width=60, height=40, operation="cut"))
    no_outline = build_design(ShapeSpec(kind="ellipse", width=60, height=40, operation="cut",
                                        fill_pattern="waves", fill_spacing=3.0, fill_outline=False))
    line = build_design(ShapeSpec(kind="line", width=30, height=0, operation="cut", fill_pattern="waves"))
    check("cut outline + engraved pattern; outline can be left out",
          cut.vector_cut.ecoords == plain.vector_cut.ecoords and len(cut.vector_engrave.ecoords) > 100
          and not no_outline.vector_cut.ecoords and len(no_outline.vector_engrave.ecoords) > 100
          and not line.vector_engrave.ecoords and cut.bounds == plain.bounds)

    # the Fill tool finds shapes by point, not inside their holes
    ring = ShapeSpec(kind="path", subpaths=[], operation="cut")
    rect = ShapeSpec(kind="rectangle", width=20, height=10, operation="cut")
    e = Element(build_design(rect), x=1.0, y=-1.0, shape=rect)
    check("point inside a shape", element_contains(e, 1.2, -1.1) and not element_contains(e, 0.9, -1.1)
          and not element_contains(Element(build_design(ring), shape=ring), 0.0, 0.0))

    # hatch shapes (0.4-0.16) became "lines / cross-hatch without the outline": same laser data,
    # and old projects open as such
    from kerfly.core.shapes import hatch_as_fill
    same = True
    for cross in (False, True):
        h = ShapeSpec(kind="ellipse", width=40, height=25, operation="hatch", hatch_spacing=0.3,
                      hatch_angle=30.0, hatch_cross=cross)
        a, b = build_design(h), build_design(hatch_as_fill(h))
        same = same and a.vector_engrave.ecoords == b.vector_engrave.ecoords and not b.vector_cut.ecoords
    old = project._shape_from_dict({"kind": "rectangle", "operation": "hatch", "hatch_spacing": 0.4,
                                    "hatch_angle": 15.0, "hatch_cross": True})
    check("old hatch: same laser data as cross-hatch / lines without outline, opens as a fill", same
          and (old.operation, old.fill_pattern, old.fill_spacing, old.fill_angle, old.fill_outline)
          == ("engrave", "cross", 0.4, 15.0, False))

    # living hinges (the user's test 2026-11-20): the cuts reach the outline along their direction (a solid
    # border there kept the sheet from bending), the margin only at the hinge's ends; at the outline only
    # the short cuts (halves), the long ones keep a bridge at both ends; no cut from outline to outline;
    # neighbouring rows' bridges not in line; are cut before the outline (the part must not fall out
    # first), are cut even when the outline is engraved; open lines get none
    rect = [(0, 0), (120, 0), (120, 60), (0, 60), (0, 0)]
    for code in patterns.HINGE_CODES:
        cuts = patterns.hinge_lines(code, [rect], 20.0, 3.0, 1.5, 90.0, 4.0)
        pts = [p for line in cuts for p in line]
        ends_solid = all(4.0 - 0.02 <= x <= 116.0 + 0.02 and -0.02 <= y <= 60.02 for x, y in pts)
        lengths = [math.hypot(l[-1][0] - l[0][0], l[-1][1] - l[0][1]) for l in cuts]
        at_edge = [abs(min(l[0][1], l[-1][1])) < 0.02 or abs(max(l[0][1], l[-1][1]) - 60) < 0.02 for l in cuts]
        through = any(abs(min(l[0][1], l[-1][1])) < 0.02 and abs(max(l[0][1], l[-1][1]) - 60) < 0.02
                      for l in cuts)
        short_at_edge = all(ln < 15.0 for ln, e in zip(lengths, at_edge) if e) and any(at_edge)
        long_inside = any(ln > 15.0 for ln in lengths) and all(not e for ln, e in zip(lengths, at_edge) if ln > 15)
        check("hinge %s: cuts reach the outline (short ones), long ones inside, margin at the ends only, none "
              "through" % code, len(cuts) > 100 and ends_solid and short_at_edge and long_inside and not through,
              "(%d cuts)" % len(cuts))
    # bridges of neighbouring rows: those of one row lie halfway along the other's cuts
    cuts = patterns.hinge_lines("straight", [rect], 20.0, 3.0, 1.5, 90.0, 0.0)
    rows = {}
    for l in cuts:
        rows.setdefault(round(l[0][0], 3), []).append(sorted((l[0][1], l[-1][1])))
    xs = sorted(rows)
    gaps = [sorted(round((a[1] + b[0]) / 2.0, 1) for a, b in zip(sorted(rows[x]), sorted(rows[x])[1:])) for x in xs]
    apart = all(not set(g0) & set(g1) for g0, g1 in zip(gaps, gaps[1:]))
    check("hinge: neighbouring rows' bridges not in line (the sheet bends)", apart and len(xs) > 50)
    hspec = ShapeSpec(kind="rectangle", width=120, height=60, operation="cut", hinge_pattern="straight")
    hd = build_design(hspec)
    plain_cut = build_design(ShapeSpec(kind="rectangle", width=120, height=60, operation="cut"))
    first_loop = hd.vector_cut.ecoords[0][2]
    outline_rows = [r for r in hd.vector_cut.ecoords if r[2] == max(q[2] for q in hd.vector_cut.ecoords)]
    he = build_design(ShapeSpec(kind="rectangle", width=120, height=60, operation="engrave", hinge_pattern="wave"))
    hl = build_design(ShapeSpec(kind="line", width=50, height=0, operation="cut", hinge_pattern="straight"))
    check("hinge: cut before the outline, engraved outline still cut hinge, none on lines, same size",
          len(hd.vector_cut.ecoords) > len(plain_cut.vector_cut.ecoords) and len(outline_rows) >= 4
          and first_loop != outline_rows[0][2] and he.vector_engrave.ecoords and he.vector_cut.ecoords
          and not hl.vector_cut.ecoords[5:] and hd.bounds == plain_cut.bounds)
    # a hinge band: only part of the shape, its middle moved right (upright cuts) or left
    spans = []
    for offset in (0.0, 30.0, -30.0):
        sp = ShapeSpec(kind="rectangle", width=120, height=60, operation="cut", hinge_pattern="straight",
                       hinge_band=40.0, hinge_band_offset=offset)
        cuts = patterns.hinge_lines("straight", [rect], 20.0, 3.0, 1.5, -sp.hinge_angle, 4.0, 40.0, offset)
        xs = [p[0] for line in cuts for p in line]
        spans.append((round(min(xs)), round(max(xs))))
    check("hinge band: 40 mm wide, in the middle, moved right and left",
          all(abs(a - b) <= 1 for s1, s2 in zip(spans, [(40, 80), (70, 110), (10, 50)]) for a, b in zip(s1, s2)),
          "(%s)" % spans)
    back = project._shape_from_dict(project._shape_to_dict(ShapeSpec(kind="ellipse", hinge_pattern="zigzag",
                                                                     hinge_cut=15.0, hinge_spacing=2.0)))
    check("hinge settings saved in projects", (back.hinge_pattern, back.hinge_cut, back.hinge_spacing)
          == ("zigzag", 15.0, 2.0))

    # saved and opened with a project
    spec = ShapeSpec(kind="rectangle", operation="engrave", fill_pattern="honeycomb", fill_spacing=4.5,
                     fill_angle=30.0, fill_margin=1.0, fill_outline=False)
    back = project._shape_from_dict(project._shape_to_dict(spec))
    check("fill settings saved in projects", (back.fill_pattern, back.fill_spacing, back.fill_angle, back.fill_margin,
                                              back.fill_outline) == ("honeycomb", 4.5, 30.0, 1.0, False))
    return errors


def test_cut_order():
    """Within a layer the elements are cut in the order of the element list
    (K40 Whisperer's path sorting mixed them by distance: triangle, rectangle,
    ellipse instead of triangle, ellipse, rectangle on the second laser test).
    Inside an element, inner shapes still come first."""
    from kerfly.core.layers import CUT, build_layers_job, default_layers
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0
    specs = [("triangle", ShapeSpec(kind="polygon", width=30, height=30, sides=3), 60, 50),
             ("ellipse", ShapeSpec(kind="ellipse", width=25, height=25), 220, 20),
             ("rectangle", ShapeSpec(kind="rectangle", width=20, height=20), 100, 90)]
    elements = [Element(build_design(sp), x=x / 25.4, y=-y / 25.4, shape=sp) for _n, sp, x, y in specs]
    # a ring (outer and inner circle) as one element: the inner circle must be cut first
    ring = Element(build_design(ShapeSpec(kind="ellipse", width=40, height=40)), x=150 / 25.4, y=-120 / 25.4)
    hole = build_design(ShapeSpec(kind="ellipse", width=10, height=10)).vector_cut.ecoords
    ring.design.vector_cut.set_ecoords(ring.design.vector_cut.ecoords
                                       + [[r[0] + 10 / 25.4, r[1] + 10 / 25.4, r[2] + 100] for r in hole])
    elements.append(ring)
    layers = default_layers()
    cache = {}
    build_layers_job(elements, layers, JobSettings(), cache=cache)
    cut_layer = [l for l in layers if l.kind == CUT][0]
    rows = cache[cut_layer.id][1].vector_cut.ecoords
    loops = []
    for r in rows:
        if not loops or loops[-1][0] != r[2]:
            loops.append((r[2], []))
        loops[-1][1].append(r)
    names = []
    for _loop, pts in loops:
        w = (max(p[0] for p in pts) - min(p[0] for p in pts)) * 25.4
        names.append({30: "triangle", 25: "ellipse", 20: "rectangle", 10: "ring hole", 40: "ring outside"}.get(round(w),
                                                                                           "ring outside"))
    expected = ["triangle", "ellipse", "rectangle", "ring hole", "ring outside"]
    ok = names == expected and len({l for l, _p in loops}) == len(loops)
    print("%-5s cut order: as in the element list, holes first inside an element %s"
          % ("OK" if ok else "FAIL", names))
    errors += 0 if ok else 1

    # a square drawn first and a circle drawn after it inside the square, grouped (the user's test on
    # 2026-11-20): the circle is cut first; a shape beside them keeps its place in the list's order
    sq = ShapeSpec(kind="rectangle", width=50, height=50)
    ci = ShapeSpec(kind="ellipse", width=20, height=20)
    side = ShapeSpec(kind="polygon", width=15, height=15, sides=3)
    group = [Element(build_design(sq), x=10 / 25.4, y=-10 / 25.4, shape=sq, group="g"),
             Element(build_design(ci), x=25 / 25.4, y=-25 / 25.4, shape=ci, group="g"),
             Element(build_design(side), x=80 / 25.4, y=-10 / 25.4, shape=side)]
    g_layers = default_layers()
    g_cache = {}
    build_layers_job(group, g_layers, JobSettings(), cache=g_cache)
    rows = g_cache[[l for l in g_layers if l.kind == CUT][0].id][1].vector_cut.ecoords
    order = []
    for r in rows:
        if not order or order[-1][0] != r[2]:
            order.append((r[2], []))
        order[-1][1].append(r)
    widths = [round((max(p[0] for p in pts) - min(p[0] for p in pts)) * 25.4) for _l, pts in order]
    ok = widths == [20, 50, 15]
    print("%-5s cut order: a shape inside another element's cut goes first (circle in a square drawn before "
          "it), the rest as listed %s" % ("OK" if ok else "FAIL", widths))
    errors += 0 if ok else 1

    # an open line drawn from right to left is cut from its left end, the one nearer to where
    # the head starts (the design's top-left corner), not after a run to its right end
    line = ShapeSpec(kind="polyline", points=[(80, 0), (40, 15), (0, 5)], closed_path=False)
    box = ShapeSpec(kind="rectangle", width=10, height=10)
    elements = [Element(build_design(box), x=0.0, y=0.0, shape=box),
                Element(build_design(line), x=0.0, y=-1.0, shape=line)]
    cache = {}
    build_layers_job(elements, layers, JobSettings(), cache=cache)
    rows = cache[cut_layer.id][1].vector_cut.ecoords
    line_rows = [r for r in rows if r[2] == rows[-1][2]]
    ok = line_rows[0][0] < line_rows[-1][0]
    print("%-5s cut order: an open line starts at its end nearer the head (x %.2f -> %.2f in)"
          % ("OK" if ok else "FAIL", line_rows[0][0], line_rows[-1][0]))
    errors += 0 if ok else 1

    # trace boundary as the bounding rectangle (Kerfly), the hull in K40 Whisperer
    from dataclasses import replace as _replace
    import math
    d = Design()
    d.vector_cut.set_ecoords([[i / 10.0, 1 - math.sin(i / 20.0 * math.pi) * 0.8, 1] for i in range(21)])
    d.bounds = (0, 2, 0.2, 1)
    rect = job.make_trace_path(d, _replace(JobSettings(), trace_from_corner=True, trace_rectangle=True))
    hull = job.make_trace_path(d, JobSettings())
    ok = [(round(p[0], 3), round(p[1], 3)) for p in rect] == [(0, 1), (2, 1), (2, 0.2), (0, 0.2), (0, 1)] \
        and len(hull) > 5
    print("%-5s trace: rectangle in Kerfly, outline (hull) as in K40 Whisperer" % ("OK" if ok else "FAIL"))
    errors += 0 if ok else 1
    return errors


def test_usblib():
    """Windows: libusb0.dll is looked for in System32 and next to the program,
    the first one that loads is used, and the log says where Kerfly looked."""
    import usb.backend.libusb0 as libusb0
    from kerfly.core import usblib
    errors = 0
    tmp = tempfile.mkdtemp()
    fake_dll = os.path.join(tmp, "libusb0.dll")
    open(fake_dll, "wb").close()
    saved = (os.name, usblib.sys.platform, libusb0.get_backend, usblib.candidates, usblib._result)
    calls = []

    def fake_get_backend(find_library=None):
        calls.append(find_library("libusb0") if find_library else None)
        return object() if find_library and find_library("libusb0") == fake_dll else None
    try:
        usblib.os.name = "nt"
        usblib.sys.platform = "win32"                 # also when the tests run on macOS
        libusb0.get_backend = fake_get_backend
        usblib.candidates = lambda: [os.path.join(tmp, "System32", "libusb0.dll"), fake_dll]
        usblib._result = None
        found, text = usblib.ensure_libusb()
        ok1 = found and fake_dll in text and calls[-1] == fake_dll
        usblib.candidates = lambda: [os.path.join(tmp, "nowhere", "libusb0.dll")]
        usblib._result = None
        found2, text2 = usblib.ensure_libusb()
        ok2 = not found2 and "nowhere" in text2 and "missing" in text2
    finally:
        usblib.os.name, usblib.sys.platform, libusb0.get_backend, usblib.candidates, usblib._result = saved
    # macOS: libusb-1.0 from inside Kerfly.app first, the log says where
    import usb.backend.libusb1 as libusb1
    fake_dylib = os.path.join(tmp, "libusb-1.0.0.dylib")
    open(fake_dylib, "wb").close()
    saved_mac = (usblib.sys.platform, libusb1.get_backend, usblib.mac_candidates, usblib._result)
    try:
        usblib.sys.platform = "darwin"
        libusb1.get_backend = lambda find_library=None: object() if find_library and \
            find_library("usb-1.0") == fake_dylib else None
        usblib.mac_candidates = lambda: [os.path.join(tmp, "nowhere.dylib"), fake_dylib]
        usblib._result = None
        found3, text3 = usblib.ensure_libusb()
        ok3 = found3 and fake_dylib in text3
    finally:
        usblib.sys.platform, libusb1.get_backend, usblib.mac_candidates, usblib._result = saved_mac
    for name, ok, detail in (("USB library loaded from the first place that works", ok1, ""),
                             ("USB library missing: the log lists where Kerfly looked", ok2, ""),
                             ("macOS: libusb-1.0 loaded from inside the app", ok3, "")):
        print("%-5s usb: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1
    return errors


def test_udev():
    """Linux: the USB rule is written through pkexec with the rule as an argument (no
    quoting problems), a closed password window is "cancelled", without pkexec the
    commands are given; a permission error is told from other USB errors."""
    from kerfly.core import udev
    errors = 0
    calls = []

    class Done:
        def __init__(self, rc):
            self.returncode, self.stdout, self.stderr = rc, "", "denied" if rc else ""

    def run(rc):
        def fake(cmd, **kw):
            calls.append((cmd, kw.get("env", {})))
            return Done(rc)
        return fake
    os.environ["LD_LIBRARY_PATH"] = "/tmp/_MEIxyz"                   # as a packaged Kerfly sets it
    try:
        ok, why = udev.install(run=run(0), which=lambda name: "/usr/bin/pkexec")
    finally:
        os.environ.pop("LD_LIBRARY_PATH", None)
    cmd, env = calls[-1]
    rule_line = [l for l in open(os.path.join(ROOT_DIR, "packaging", "linux", "99-kerfly-k40.rules"))
                 if l.startswith("SUBSYSTEM")][0].strip()
    good = ok and cmd[:3] == ["/usr/bin/pkexec", "sh", "-c"] and cmd[-1] == udev.RULE and \
        udev.RULE == rule_line and "LD_LIBRARY_PATH" not in env and udev.RULE_FILE in cmd[3]
    cancelled = udev.install(run=run(126), which=lambda n: "/usr/bin/pkexec") == (False, "cancelled")
    failed = udev.install(run=run(1), which=lambda n: "/usr/bin/pkexec") == (False, "denied")
    no_pkexec = udev.install(run=run(0), which=lambda n: None) == (False, "no pkexec") and \
        any("udevadm control" in c for c in udev.manual_commands())
    perm = udev.permission_problem("USB error: [Errno 13] Access denied (insufficient permissions)") and \
        not udev.permission_problem("USB error: No backend available")
    tmp = tempfile.mkdtemp()
    open(os.path.join(tmp, "50-other.rules"), "w").write('ATTRS{idVendor}=="0403"\n')
    found_none = not udev.installed(dirs=[tmp])
    open(os.path.join(tmp, "97-ctc-lasercutter.rules"), "w").write(
        'SUBSYSTEM=="usb", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="5512", GROUP="lasercutter"\n')
    found_ctc = udev.installed(dirs=[tmp])
    # the .deb brings the rule into /usr/lib/udev/rules.d: Kerfly knows it came with the package
    pkg_rule = os.path.join(tmp, "99-kerfly-k40.rules")
    shutil.copy(os.path.join(ROOT_DIR, "packaging", "linux", "99-kerfly-k40.rules"), pkg_rule)
    from_pkg = udev.from_package(pkg_rule) and not udev.from_package(os.path.join(tmp, "none.rules")) and \
        udev.PACKAGE_RULE == "/usr/lib/udev/rules.d/99-kerfly-k40.rules"
    for name, ok_ in (("rule written by pkexec, packaged libraries left out", good),
                      ("password window closed: cancelled", cancelled), ("error text passed on", failed),
                      ("no pkexec: the commands to type", no_pkexec), ("permission error recognised", perm),
                      ("an existing K40 rule (also the K40 Whisperer one) is found", found_none and found_ctc),
                      ("the rule of the .deb is told apart (no Allow USB access then)", from_pkg)):
        print("%-5s udev: %s" % ("OK" if ok_ else "FAIL", name))
        errors += 0 if ok_ else 1
    return errors


def _inside(pt, polys):
    """Even-odd point in polygons (lists of points, closed or not)."""
    x, y = pt
    inside = False
    for poly in polys:
        n = len(poly)
        for i in range(n):
            (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def test_generators():
    """Generators: the material test grid and its layers; the box's fingers interlock
    with the next part (no gap, no overlap), each part one outline, the kerf grows
    them; kerf test slots = thickness + clearance; gear size; puzzle and ruler counts;
    the QR outline gives back the code's modules; the test card."""
    from kerfly.core import generators as g
    errors = 0
    results = []
    mt = g.material_test("engrave", 10, 50, 5, "power", 20, 60, 1, 3, 3, labels=True, legend="x")
    fields = [it for it in mt.items if it.name == "Field"]
    speeds = sorted({l.speed for l in mt.layers})
    powers = sorted({round(l.power, 3) for l in mt.layers})
    results.append(("material test: 5 x 3 fields, each on its own layer, speeds and powers spread evenly",
                    len(fields) == 15 and len(mt.layers) == 15 and speeds == [10, 20, 30, 40, 50]
                    and powers == [0.2, 0.4, 0.6] and len({it.layer for it in fields}) == 15))
    mp = g.material_test("cut", 5, 5, 1, "passes", passes_min=1, passes_max=4, rows=4, labels=False)
    results.append(("material test by passes: 1 to 4 passes, no labels",
                    [l.passes for l in mp.layers] == [1, 2, 3, 4] and all(it.name == "Field" for it in mp.items)))

    box = g.finger_box(100, 80, 50, 3, 10, kerf=0, lid=True)
    parts = {it.name: it for it in box.items}
    one_each = sorted(parts) == ["Back", "Bottom", "Front", "Left", "Lid", "Right"] and len(box.items) == 6

    def outline(name):
        it = parts[name]
        return [[(x + 0, y + 0) for x, y in it.spec.points]], it.spec.width, it.spec.height
    t = 3.0

    def strip(name, side, depth_at):
        """Material along one edge, sampled at the middle of every millimetre."""
        polys, w, h = outline(name)
        length = w if side in ("top", "bottom") else h
        out = []
        for k in range(int(length)):
            u = k + 0.5
            pt = {"top": (u, depth_at), "bottom": (u, h - depth_at), "left": (depth_at, u),
                  "right": (w - depth_at, u)}[side]
            out.append(_inside(pt, polys))
        return out
    # front's bottom edge against the bottom's top edge, front's left edge against the left side's
    # front edge (right edge of "Left"), left side's bottom edge against the bottom's left edge
    pairs = [(("Front", "bottom"), ("Bottom", "top")), (("Front", "left"), ("Left", "right")),
             (("Left", "bottom"), ("Bottom", "left")), (("Front", "top"), ("Lid", "top"))]
    interlock = True
    for (a, sa), (b, sb) in pairs:
        ma, mb = strip(a, sa, t / 2), strip(b, sb, t / 2)
        if sb == "left":
            mb = mb                                      # both run top to bottom / left to right
        inner = range(int(t) + 1, len(ma) - int(t) - 1)  # leave out the corners
        if any(ma[k] == mb[k] for k in inner):
            interlock = False
    kerfed = g.finger_box(100, 80, 50, 3, 10, kerf=0.2, lid=True)
    grow = abs(kerfed.items[0].spec.width - (box.items[0].spec.width + 0.2)) < 1e-6
    results.append(("finger box: six parts, one outline each, fingers interlock, the kerf grows the parts",
                    one_each and interlock and grow))
    try:
        g.finger_box(10, 10, 10, 5, 3)
        too_small = False
    except ValueError:
        too_small = True
    results.append(("finger box: too small for the material is refused", too_small))
    # a box bigger than the bed: the parts in rows that fit it, the rest on next sheets (each sheet a group,
    # on the cut layer, sheets 2+ out of the job at first); a small box stays on one sheet; each part on its own
    # layer on request
    big = g.finger_box(200, 150, 120, 3, 10, 0.15, True, bed=(325, 220))
    by_sheet = {}
    for it in big.items:
        by_sheet.setdefault(it.group[0][0], []).append(it)

    def fits(items):
        return (max(it.left + it.spec.width for it in items) <= 325 and
                max(it.top + it.spec.height for it in items) <= 220)
    small = g.finger_box(100, 80, 50, 3, 10, 0.15, True, bed=(325, 220))
    each = g.finger_box(100, 80, 50, 3, 10, 0.15, True, bed=(325, 220), each_layer=True)
    results.append(("finger box on a small bed: %d sheets that fit it, each a group, sheets 2+ out of the job at "
                    "first; a small box on one sheet; each part on its own layer" % big.sheets,
                    big.sheets > 1 and len(by_sheet) == big.sheets and not big.layers
                    and all(it.active == (key == "sheet 1") for key, items in by_sheet.items() for it in items)
                    and all(fits(items) for items in by_sheet.values()) and small.sheets == 1
                    and not small.layers and len(each.layers) == 6))

    kt = g.kerf_test(50, 10, 10, 3.0, -0.2, 0.1, 7, 10, labels=False)
    cuts = [it for it in kt.items if it.name == "Comb cut"]
    plate = [it for it in kt.items if it.name == "Slot plate"][0]
    xs = sorted({round(x, 4) for x, y in plate.spec.points})
    widths = [round(b - a, 3) for a, b in zip(xs[1:-1:2], xs[2:-1:2])]
    results.append(("kerf test: 9 comb cuts, slots 2.8 to 3.1 mm", len(cuts) == 9 and
                    widths == [2.8, 2.85, 2.9, 2.95, 3.0, 3.05, 3.1]))

    gr = g.gear(20, 2.0, 20, 5)
    teeth = gr.items[0].spec
    results.append(("gear: tip diameter = module x (teeth + 2), axle hole",
                    abs(teeth.width - 44.0) < 0.05 and abs(teeth.height - 44.0) < 0.05 and len(gr.items) == 2))
    pz = g.puzzle(150, 100, 5, 4, seed=3)
    results.append(("puzzle: 4 + 3 inner lines in one shape, outline",
                    len(pz.items[0].spec.subpaths) == 7 and pz.items[1].spec.width == 150))
    # the tabs are round (a head wider than its neck, a user's report), as high as the tab size:
    # the first vertical cut at x = 30 mm, pieces 25 mm high, tab 22 %
    first = [(n[0], n[1]) for n in pz.items[0].spec.subpaths[0]["nodes"]]
    top_tab = [(x, y) for x, y in first if y <= 25.0]
    depth = max(abs(x - 30.0) for x, y in top_tab)

    def width_at(fraction):
        level = [y for x, y in top_tab if abs(abs(x - 30.0) - depth * fraction) < depth * 0.06]
        return max(level) - min(level) if level else 0.0
    results.append(("puzzle: round tabs (head wider than neck), %.1f mm deep for 22 %% of 25 mm" % depth,
                    abs(depth - 0.22 * 25.0) < 0.15 and width_at(0.57) > 1.5 * width_at(0.19) > 0
                    and len(first) > 4 * 30))
    rl = g.ruler(150, 25)
    results.append(("ruler: 151 marks, 16 numbers", len(rl.items[0].spec.subpaths) == 151 and
                    sum(1 for it in rl.items if it.name == "Number") == 16))

    try:
        import segno
        qr = g.qr_code("Kerfly", 30, "m", 2)
        matrix = segno.make("Kerfly", error="m", micro=False).matrix
        n = len(matrix)
        cell = 30.0 / (n + 4)
        sp = qr.items[0].spec.subpaths
        polys = [[(nd[0] + qr.items[0].left, nd[1] + qr.items[0].top) for nd in p["nodes"]] for p in sp]
        same = all(_inside(((2 + c + 0.5) * cell, (2 + r + 0.5) * cell), polys) == bool(matrix[r][c])
                   for r in range(n) for c in range(n))
        results.append(("QR code: the outline gives back every module of the code", same))
    except ImportError:
        print("SKIP  generators: QR code (segno not installed)")
    card = g.test_card()
    results.append(("test card: 16 shapes, a text on the circle",
                    len(card.items) == 16 and any(it.on_path_of >= 0 for it in card.items)))
    for name, ok in results:
        print("%-5s generators: %s" % ("OK" if ok else "FAIL", name))
        errors += 0 if ok else 1
    return errors


def test_offset():
    """Offset of closed outlines, kerf compensation of cut layers."""
    from kerfly.core import offset, project
    from kerfly.core.layers import CUT, compile_layer, default_layers
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s offset: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    if not offset.available():
        print("SKIP  offset: pyclipper not installed")
        return 0

    def box(rings):
        xs = [x for r in rings for x, _y in r]
        ys = [y for r in rings for _x, y in r]
        return round(min(xs), 4), round(max(xs), 4), round(min(ys), 4), round(max(ys), 4)

    sq = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    hole = [(3, 3), (7, 3), (7, 7), (3, 7), (3, 3)]
    out = offset.offset_polygons([sq, hole], 0.5, "miter")
    outer = [r for r in out if box([r])[1] > 8]
    inner = [r for r in out if box([r])[1] < 8]
    check("square grows, its hole shrinks", len(out) == 2 and box(outer) == (-0.5, 10.5, -0.5, 10.5)
          and box(inner) == (3.5, 6.5, 3.5, 6.5), str([box([r]) for r in out]))
    check("rings come back closed", all(r[0] == r[-1] for r in out))
    shrunk = offset.offset_polygons([sq], -2.0, "miter")
    check("negative distance shrinks", box(shrunk) == (2.0, 8.0, 2.0, 8.0), str(box(shrunk)))
    check("shrinking past the middle leaves nothing", offset.offset_polygons([sq], -6.0) == [])
    rnd = offset.offset_polygons([sq], 1.0, "round")
    check("round corners: more points than sharp ones", len(rnd[0]) > len(offset.offset_polygons([sq], 1.0, "miter")[0]))
    rings = offset.concentric_rings([sq], 1.0)
    check("concentric rings: 5 in a 10 mm square every 1 mm", len(rings) == 5, "(%d)" % len(rings))
    # file loops (inches): closed loops move, open lines stay as they are
    rows = [[x / 25.4, y / 25.4, 1] for x, y in sq] + [[0.0, 1.0, 2], [0.5, 1.2, 2]]
    moved = offset.offset_ecoord_loops(rows, 0.1 / 25.4)
    kept = [r for r in moved if r[2] == 1]
    check("file loops: the open line is kept", [r[:2] for r in kept] == [[0.0, 1.0], [0.5, 1.2]])
    check("file loops: the closed loop grows by the distance",
          abs(min(r[0] for r in moved if r[2] == 2) * 25.4 + 0.1) < 0.003)

    def cut_size(kerf, spec, x=1.0, y=-1.0):
        from kerfly.core.layout import Element
        from kerfly.core.shapes import ShapeSpec, build_design
        e = Element(build_design(spec), x=x, y=y, shape=spec)
        r = ShapeSpec(kind="rectangle", width=5, height=5, operation="engrave")
        other = Element(build_design(r), x=3.0, y=-0.2, shape=r)
        lay = default_layers()
        cut = [l for l in lay if l.kind == CUT][0]
        cut.kerf = kerf
        d, o = compile_layer([e, other], cut, lay)
        rows = d.vector_cut.ecoords
        xs = [row[0] - d.bounds[0] + o[0] for row in rows]
        ys = [row[1] - d.bounds[3] + o[1] for row in rows]
        return rows, round((max(xs) - min(xs)) * 25.4, 4), round((max(ys) - min(ys)) * 25.4, 4)

    from kerfly.core.shapes import ShapeSpec
    rect = ShapeSpec(kind="rectangle", width=20, height=10, operation="cut")
    plain_rows, w0, h0 = cut_size(0.0, rect)
    _rows, w, h = cut_size(0.2, rect)
    check("kerf 0.2 mm: the cut rectangle is 20.2 x 10.2 mm", (w0, h0, w, h) == (20.0, 10.0, 20.2, 10.2),
          "(%s x %s)" % (w, h))
    again, _w, _h = cut_size(0.0, rect)
    check("kerf 0: the cut is exactly as drawn", again == plain_rows)
    tabbed = ShapeSpec(kind="rectangle", width=20, height=10, operation="cut", tabs=4, tab_width=1.0)
    rows, w, h = cut_size(0.2, tabbed)
    check("kerf with bridges: still 4 gaps, grown outline", len({r[2] for r in rows}) == 4 and (w, h) == (20.2, 10.2),
          "(%d pieces, %s x %s)" % (len({r[2] for r in rows}), w, h))
    # saved with the project and in the materials library
    lay = default_layers()
    [l for l in lay if l.kind == CUT][0].kerf = 0.15
    data = {"layers": [project._layer_to_dict(l) for l in lay]}
    back, _ids = project.layers_from_data(data)
    check("kerf saved with the project", [l.kerf for l in back if l.kind == CUT] == [0.15])
    from kerfly.core import materials
    m = materials.example_materials()[0]
    m.settings["cut"] = replace(m.settings["cut"], kerf=0.12)
    m2 = materials.from_json(materials.to_json([m]))[0]
    check("kerf saved in the materials library", m2.settings["cut"].kerf == 0.12)
    return errors


def test_file_encodings():
    """Files with Polish letters open whatever the system's text encoding is
    (Kerfly issue #1: an SVG with "Ł", "Ę" or "Ń" in a layer name did not open on a
    Polish Windows, whose text encoding is cp1250, not UTF-8)."""
    import builtins
    import inkex
    import svg_reader
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s encodings: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    tmp = tempfile.mkdtemp()
    svg = os.path.join(tmp, "warstwy.svg")
    with open(svg, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<svg xmlns="http://www.w3.org/2000/svg" '
                'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="50mm" height="30mm" '
                'viewBox="0 0 50 30"><g inkscape:groupmode="layer" inkscape:label="WNĘTRZE ŁÓDŹ ŃĄ">'
                '<rect x="5" y="5" width="40" height="20" style="fill:none;stroke:#ff0000"/></g></svg>')

    def windows_open(name, mode="r", *args, **kwargs):          # text mode as on a Polish Windows
        if "b" not in mode:
            kwargs.setdefault("encoding", "cp1250")
        return builtins.open(name, mode, *args, **kwargs)
    inkex.open = windows_open
    try:
        reader = svg_reader.SVG_READER()
        reader.parse_svg(svg)
        labels = [g.get("{http://www.inkscape.org/namespaces/inkscape}label") for g in reader.document.getroot()]
        check("SVG with Ł, Ę, Ń in a layer name, system encoding cp1250", labels == ["WNĘTRZE ŁÓDŹ ŃĄ"],
              str(labels))
    except Exception as e:
        check("SVG with Ł, Ę, Ń in a layer name, system encoding cp1250", False, "(%s)" % e)
    finally:
        del inkex.open
    # a DXF with a comment in another encoding than the system's still opens
    dxf = os.path.join(tmp, "komentarz.dxf")
    with open(DXF, "rb") as f:
        data = f.read()
    with open(dxf, "wb") as f:
        f.write("999\nZażółć gęślą jaźń\n".encode("cp1250") + data)
    try:
        d = Design()
        loaders.load_dxf(dxf, d)
        check("DXF with a comment in cp1250", bool(d.vector_cut.ecoords or d.vector_engrave.ecoords))
    except Exception as e:
        check("DXF with a comment in cp1250", False, "(%s)" % e)
    shutil.rmtree(tmp, ignore_errors=True)
    return errors


def test_job_cache():
    """The job sent to the laser is always the one on the screen (a user's report
    2026-11-11): after opening another file, moving an element to another layer or
    leaving an element out of the job, Start sent the job compiled before."""
    from kerfly.core.layers import ENGRAVE, Layer, build_layers_job, default_layers, layer_times
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s job cache: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def outline(w, x):
        spec = ShapeSpec(kind="rectangle", width=w, height=10, operation="engrave")
        return Element(build_design(spec), x=x, y=-0.5, shape=spec)

    def sent(elements, layers, cache):
        chunks, _origin = build_layers_job(elements, layers, JobSettings(), cache=cache)
        return bytes(chunks[0].data)

    def fresh(elements, layers):
        return sent(elements, layers, None)

    layers = default_layers()
    cache = {}
    a = outline(20, 1.0)
    first = sent([a], layers, cache)
    layer_times([a], layers, JobSettings(), cache)          # the window fills the cache too
    # 1. another file opened in place of the first one, nothing else touched
    b = outline(40, 1.0)
    check("another file opened: its job is sent, not the one before",
          sent([b], layers, cache) == fresh([b], layers) != first)
    # 2. an element moved to a second engrave layer: each layer sends only its own
    second = Layer(ENGRAVE, name="Outline 2", color="#2e7d32", speed=20.0)
    layers.append(second)
    c = outline(30, 3.0)
    sent([b, c], layers, cache)
    c.layers = {ENGRAVE: second.id}
    check("element moved to another layer: the layers send what they have now",
          sent([b, c], layers, cache) == fresh([b, c], layers))
    # 3. an element left out of the job (unticked in the element list)
    c.visible = False
    check("element left out of the job: not sent", sent([b, c], layers, cache) == fresh([b], layers))
    c.visible = True
    check("ticked again: sent again", sent([b, c], layers, cache) == fresh([b, c], layers))
    # unchanged elements: the cached design is used again (no compiling)
    d1 = cache[second.id][1]
    sent([b, c], layers, cache)
    check("nothing changed: the cached design is reused", cache[second.id][1] is d1)
    return errors


def test_home_upper_right_layout():
    """Home in the upper right: several elements come out where the bed view shows
    them (a user's report 2026-11-11: the letters were right, but the layout was
    mirrored). The job mirrors the whole design (the machine's x axis runs from
    the right), so in the design before that mirroring the element next to the
    home must be on the right."""
    from kerfly.core.layers import CUT, build_layers_job, compile_layer, default_layers, job_elements
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s home upper right: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    def cut(w, x):
        spec = ShapeSpec(kind="rectangle", width=w, height=10, operation="cut")
        return Element(build_design(spec), x=x, y=-0.5, shape=spec)
    near, far = cut(10, 0.2), cut(40, 3.0)          # x measured from the home (the right edge)
    ur = replace(JobSettings(), home_upper_right=True)
    layers = default_layers()
    layer = [l for l in layers if l.kind == CUT][0]
    design, _o = compile_layer(job_elements([near, far], ur), layer, layers)
    loops = {}
    for x, y, n in design.vector_cut.ecoords:
        loops.setdefault(n, []).append(x)
    spans = sorted((max(v) - min(v), min(v), max(v)) for v in loops.values())
    (w_near, near_min, _), (w_far, _, far_max) = spans[0], spans[1]
    flip = design.bounds[0] + design.bounds[1]          # the job's mirroring: x -> flip - x
    check("the element next to the home is next to the head's start after the mirroring",
          near_min > far_max and flip - near_min < flip - far_max,
          "(near %.3f..., far ...%.3f in)" % (near_min, far_max))
    chunks, origin = build_layers_job([near, far], layers, ur)
    check("the job starts at the layout's corner on the bed", origin == (0.2, -0.5), str(origin))
    one = job_elements([near], ur)
    check("a single element is passed as it is (laser data as K40 Whisperer's)", one[0] is near)
    check("home in the upper left: the elements as they are", job_elements([near, far], JobSettings())[1] is far)
    return errors


def test_box_dividers():
    """Finger box dividers (beta): every divider tab has its slot (walls, bottom) at the same place and
    size, crossing dividers have matching half-height slots, no part without dividers changes."""
    from kerfly.core import generators as gen
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s box dividers: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok
    plain = gen.finger_box(120, 90, 50, 3, 10, 0.0, True)
    same = gen.finger_box(120, 90, 50, 3, 10, 0.0, True, dividers_across=0, dividers_along=0)
    check("no dividers: the same parts as before",
          [(i.name, i.left, i.top, i.spec.points) for i in plain.items] ==
          [(i.name, i.left, i.top, i.spec.points) for i in same.items])
    g = gen.finger_box(120, 90, 50, 3, 10, 0.0, True, dividers_across=2, dividers_along=1)

    def loops(name):
        return [i for i in g.items if i.name == name]

    def holes(name):                       # inner loops (slots) of a part, in its own frame
        parts = loops(name)
        outer = parts[0]
        return sorted((round(i.left - outer.left, 3), round(i.top - outer.top, 3),
                       round(max(x for x, _ in i.spec.points), 3), round(max(y for _, y in i.spec.points), 3))
                      for i in parts[1:])
    t, H, lid_t = 3.0, 50.0, 3.0
    Hd = H - t - lid_t
    bottom = holes("Bottom")
    across = loops("Divider across 1")[0]
    pts = across.spec.points
    tabs = sorted({round(x, 3) for x, y in pts if abs(y - (Hd + t)) < 1e-6})     # x of the bottom tab ends
    slot_x = sorted({v for h in bottom if abs(h[3] - t) < 1e-6 for v in (h[0], h[0] + h[2])})
    matched = all(any(abs(x - v) < 0.01 for v in slot_x) for x in tabs)
    check("bottom: one slot per bottom tab of the across dividers, at the same x (no along tabs: they cross)",
          len(bottom) == 2 * (len(tabs) // 2) and matched,
          "(%d slots, tabs %s, slots %s)" % (len(bottom), tabs, slot_x))
    left = holes("Left")
    front = holes("Front")
    check("walls: slots for the side tabs (left: 2 across dividers, front: 1 along divider), t wide, "
          "half the divider height", len(left) == 2 and len(front) == 1
          and all(abs(h[2] - t) < 1e-6 and abs(h[3] - Hd / 2) < 1e-6 for h in left + front),
          "(%s %s)" % (left, front))
    along = loops("Divider along 1")[0].spec.points
    from_top = [p for p in pts if abs(p[1] - Hd / 2.0) < 1e-6]
    from_bottom = [p for p in along if abs(p[1] - Hd / 2.0) < 1e-6]
    check("crossing: the across divider has a slot from the top, the along divider from the bottom, both to half "
          "height", len(from_top) == 2 and len(from_bottom) == 4, "(%s %s)" % (from_top, from_bottom))
    return failures


def test_sliding_lid():
    """Finger box with a sliding lid (beta): a lower front with as many fingers as the side walls have
    slots for it, the lid as wide as the inside less the play, four level rails whose tabs have their
    slots in the side walls (the upper ones under a strip of the wall at least 3 mm high, for strength),
    dividers below the lower rail."""
    from kerfly.core import generators as gen
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s sliding lid: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok
    W, D, H, t, c = 120.0, 90.0, 50.0, 3.0, 0.5
    g = gen.finger_box(W, D, H, t, 10.0, 0.0, True, sliding=True, clearance=c, dividers_across=1)
    names = [i.name for i in g.items]

    def size(name):
        pts = next(i for i in g.items if i.name == name).spec.points
        return max(x for x, _ in pts) - min(x for x, _ in pts), max(y for _, y in pts) - min(y for _, y in pts)
    groove = t + c
    above = max(3.0, t)
    Hf = H - above - t - groove
    front_w, front_h = size("Front")
    lid_w, lid_h = size("Lid")
    check("front %.1f mm high (the lid slides over it), lid %.1f x %.1f mm" % (Hf, W - 2 * t - c, D - t - c),
          abs(front_h - Hf) < 0.01 and abs(lid_w - (W - 2 * t - c)) < 0.01 and abs(lid_h - (D - t - c)) < 0.01,
          "(front %s, lid %s)" % ((front_w, front_h), (lid_w, lid_h)))
    rails = [i for i in g.items if i.name in ("Upper rail", "Lower rail")]
    check("four rails, no engraved marks", len(rails) == 4 and "Rail marks" not in names
          and not any(i.spec.operation == "engrave" for i in g.items), "(%s)" % names)
    # rail tabs: x ranges on its wall side; side wall: slots under the top strip and under the groove;
    # the top edge itself is straight (no notches)
    rp = rails[0].spec.points
    rail_y = max(y for _, y in rp)
    tabs = sorted({round(x, 3) for x, y in rp if abs(y - rail_y) < 1e-6})
    left_parts = [i for i in g.items if i.name == "Left"]
    outer = left_parts[0]
    lp = outer.spec.points
    top_y = min(q[1] for q in lp)
    top_edge_straight = len([1 for x, y in lp if abs(y - top_y) < 1e-6]) == 2
    slots = [i for i in left_parts[1:]]

    def slot_x(row):
        return sorted({round(i.left - outer.left - t + v, 3) for i in row
                       for v in (0.0, max(x for x, _ in i.spec.points))})
    upper = [i for i in slots if abs((i.top - outer.top) - above) < 1e-6]
    lower = [i for i in slots if abs((i.top - outer.top) - (above + t + groove)) < 1e-6]
    check("rail tabs have their slots (under a %.0f mm strip of the wall, under the groove) at the same places, "
          "the top edge straight" % above,
          tabs and top_edge_straight and len(upper) == len(lower) == len(tabs) // 2
          and all(any(abs(x - v) < 0.01 for v in slot_x(upper)) for x in tabs)
          and all(any(abs(x - v) < 0.01 for v in slot_x(lower)) for x in tabs),
          "(tabs %s, straight %s, upper %s, lower %s)" % (tabs, top_edge_straight, slot_x(upper), slot_x(lower)))
    left = left_parts[0].spec.points
    front = next(i for i in g.items if i.name == "Front").spec.points
    fx = min(x for x, _ in front)
    front_runs = sorted(round(y, 3) for x, y in front if abs(x - fx) < 1e-6)
    lx = min(x for x, _ in left)
    left_runs = sorted(round(y - (H - Hf), 3) for x, y in left if abs(x - lx) < 1e-6 and y > H - Hf - 1e-6)
    inner = [y for y in left_runs if 0.01 < y < Hf - 0.01]
    check("the side walls' slots for the front match its fingers",
          inner and all(any(abs(y - v) < 0.01 for v in front_runs) for y in inner), "(%s / %s)" % (inner, front_runs))
    div_h = size("Divider across 1")[1]
    check("dividers end below the lower rail", div_h <= H - above - 2 * t - groove - t + t + 0.01, "(%s)" % div_h)
    try:
        gen.finger_box(60, 60, 18, 3, 10, 0.0, True, sliding=True)
        refused = False
    except ValueError:
        refused = True
    check("a box too low for a sliding lid is refused", refused)
    return failures


def test_box_assembly():
    """The 3D preview's assembly: every part of the box in its place, the whole inside W x D x H and filling it
    (each wall a slab of the material's thickness at its side, the lid on top, the band of a rounded box)."""
    from kerfly.core import generators as gen
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s box 3D: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok

    def points(part):
        if part.get("kind") == "band":
            return [(x + nx * d, y + ny * d, z + h) for (x, y, z), (nx, ny, _nz) in zip(part["path"], part["out"])
                    for d in (0.0, part["t"]) for h in (0.0, part["height"])]
        o, u, v, n = part["origin"], part["u"], part["v"], part["n"]
        return [tuple(o[i] + u[i] * x + v[i] * y + n[i] * d for i in range(3))
                for loop in part["loops"] for x, y in loop for d in (0.0, part["t"])]

    def span(pts, i):
        return round(min(p[i] for p in pts), 3), round(max(p[i] for p in pts), 3)
    W, D, H, t = 100.0, 80.0, 50.0, 3.0
    slabs = {"Bottom": (2, (0.0, t)), "Lid": (2, (H - t, H)), "Front": (1, (0.0, t)), "Back": (1, (D - t, D)),
             "Left": (0, (0.0, t)), "Right": (0, (W - t, W))}
    for kw in ({}, dict(sliding=True), dict(sliding=True, dividers_across=1, dividers_along=2), dict(lid=False)):
        lid = kw.pop("lid", True)
        g = gen.finger_box(W, D, H, t, 10.0, 0.0, lid, **kw)
        names = [p["name"] for p in g.assembly]
        everything = [q for p in g.assembly for q in points(p)]
        whole = [span(everything, i) for i in range(3)] == [(0.0, W), (0.0, D), (0.0, H)]
        wrong = []
        for p in g.assembly:
            if p["name"] in slabs and not (p["name"] == "Lid" and kw.get("sliding")):
                axis, (lo, hi) = slabs[p["name"]]
                if span(points(p), axis) != (lo, hi):
                    wrong.append((p["name"], span(points(p), axis)))
        sliding_lid = [p for p in g.assembly if p.get("slides")]
        if kw.get("sliding"):                     # a strip of the side walls stays above the upper rails
            rail_top = max(span(points(p), 2)[1] for p in g.assembly if p["name"] == "Upper rail")
            if abs(rail_top - (H - max(3.0, t))) > 1e-6:
                wrong.append(("Upper rail top", rail_top))
        check("finger box %s: %d parts, inside and filling %gx%gx%g, walls at their sides"
              % (kw or ("no lid" if not lid else "plain"), len(names), W, D, H),
              whole and not wrong and len(names) >= 5 + lid and
              (len(sliding_lid) == 1 if kw.get("sliding") else not sliding_lid),
              "(%s, %s, %s)" % (names, [span(everything, i) for i in range(3)], wrong))
    for lid in (True, False):
        g = gen.hinge_box(120.0, 90.0, 50.0, 20.0, t, 10.0, 0.0, lid)
        names = [p["name"] for p in g.assembly]
        everything = [q for p in g.assembly for q in points(p)]
        band = next((p for p in g.assembly if p.get("kind") == "band"), None)
        check("rounded box %s: bottom, %s and the wall band inside 120x90x50" % ("with lid" if lid else "with rim",
                                                                                  "lid" if lid else "rim"),
              [span(everything, i) for i in range(3)] == [(0.0, 120.0), (0.0, 90.0), (0.0, 50.0)] and
              band is not None and band["closed"] and len(names) == 3,
              "(%s, %s)" % (names, [span(everything, i) for i in range(3)]))
    return failures


def test_box_sheets():
    """Box parts on the bed: no part over another, all inside the bed, as few sheets as fit (parts turned
    and put into the room left on earlier sheets); a part on a later sheet is in that sheet's group."""
    from kerfly.core import generators as gen
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s box sheets: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok
    bed = (325.0, 220.0)
    cases = [((120, 90, 50), dict(sliding=True, dividers_across=1), 1), ((200, 150, 80), {}, 2),
             ((250, 180, 60), dict(sliding=True), 3), ((160, 120, 70), {}, 2)]
    for (W, D, H), extra, most in cases:
        g = gen.finger_box(W, D, H, 3, 10, 0.15, True, bed=bed, **extra)
        boxes = []                         # every loop: (layer, name, bounding box); slots lie inside their part
        for i in g.items:
            pts = [(i.left + x, i.top + y) for x, y in i.spec.points]
            sheet = next((k for k, _n in i.group if k.startswith("sheet ")), "sheet 1")
            boxes.append((sheet, i.name, (min(x for x, _ in pts), min(y for _, y in pts),
                                                  max(x for x, _ in pts), max(y for _, y in pts))))
        inside = all(b[0] >= -0.2 and b[1] >= -0.2 and b[2] <= bed[0] and b[3] <= bed[1] for _l, _n, b in boxes)

        def contains(p_, q):
            return p_[0] <= q[0] + 1e-6 and p_[1] <= q[1] + 1e-6 and q[2] <= p_[2] + 1e-6 and q[3] <= p_[3] + 1e-6
        overlaps = []
        for n, (la, na, p_) in enumerate(boxes):
            for lb, nb, q in boxes[n + 1:]:
                if la != lb or contains(p_, q) or contains(q, p_):
                    continue
                if p_[0] < q[2] - 0.5 and q[0] < p_[2] - 0.5 and p_[1] < q[3] - 0.5 and q[1] < p_[3] - 0.5:
                    overlaps.append((na, nb))
        check("%dx%dx%d %s: %d sheets (at most %d), inside the bed, nothing over another"
              % (W, D, H, extra or "", g.sheets, most), g.sheets <= most and inside and not overlaps,
              "(%s)" % overlaps[:3])
    g = gen.hinge_box(120, 90, 50, 20, 3, 10, 0.1, False, bed=bed)
    rim = [i for i in g.items if i.name == "Rim"]
    check("rounded box without a lid: a rim (outline and opening) holds the top", len(rim) == 2 and g.sheets == 1,
          "(%d rim loops, %d sheets)" % (len(rim), g.sheets))
    return failures


def test_hinge_box():
    """Rounded box (beta): each wall strip is half the plate's perimeter, has one slot per tab of the bottom
    and of the lid that falls on it, slots as long as the tabs, hinge cuts only on the bends."""
    import math
    from kerfly.core import generators as gen
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s hinge box: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok
    W, D, H, r, t = 120.0, 90.0, 50.0, 20.0, 3.0
    g = gen.hinge_box(W, D, H, r, t, 10.0, 0.0, True)
    walls = [i for i in g.items if i.name == "Wall"]
    outlines = [i for i in walls if max(y for _, y in i.spec.points) > H - 0.01]
    slots = [i for i in walls if i not in outlines]
    rp = r - t
    half_perimeter = (W - 2 * t - 2 * rp) + (D - 2 * t - 2 * rp) + math.pi * rp
    lengths = [max(x for x, _ in i.spec.points) for i in outlines]
    check("two strips, each half the perimeter of the plates (%.1f mm)" % half_perimeter,
          len(outlines) == 2 and all(abs(L - half_perimeter) < 0.01 for L in lengths), "(%s)" % lengths)
    bottom = next(i for i in g.items if i.name == "Bottom").spec.points
    tab_widths = []
    # tabs of the plate: runs of the outline t out from the plate (top edge: y = -t, relative to the plate)
    ys = [y for _, y in bottom]
    top_y = min(ys)
    xs_top = sorted(x for x, y in bottom if abs(y - top_y) < 1e-6)
    tab_widths += [round(b - a, 3) for a, b in zip(xs_top[0::2], xs_top[1::2])]
    right_x = max(x for x, _ in bottom)
    ys_right = sorted(y for x, y in bottom if abs(x - right_x) < 1e-6)
    tab_widths += [round(b - a, 3) for a, b in zip(ys_right[0::2], ys_right[1::2])]       # the sides
    slot_lengths = sorted({round(max(x for x, _ in i.spec.points), 3) for i in slots})
    check("slots as long as the tabs, two rows (bottom and lid)", set(slot_lengths) <= set(tab_widths) and
          len(slots) % 2 == 0, "(slots %s, tabs %s)" % (slot_lengths, tab_widths))
    hinges = [i for i in g.items if i.name == "Hinge"]
    check("hinge cuts on both bends of each strip", len(hinges) == 2 and all(len(i.spec.subpaths) > 20 for i in hinges),
          "(%s)" % [len(i.spec.subpaths) for i in hinges])
    try:
        gen.hinge_box(60, 60, 50, 2, 3)
        refused = False
    except ValueError:
        refused = True
    check("a radius too small for the material is refused", refused)
    return failures


def test_dither():
    """Settings → Raster → Dithering method: every method gives a 1-bit picture with about as much black
    as the grey asks for; Floyd-Steinberg (the default) is exactly K40 Whisperer's (Pillow's)."""
    from PIL import Image
    from kerfly.core import dither
    from kerfly.core.raster import convert_halftoning
    failures = 0

    def check(name, ok, detail=""):
        nonlocal failures
        print("%-5s dither: %s %s" % ("OK" if ok else "FAIL", name, "" if ok else detail))
        failures += not ok
    grey = Image.new("L", (120, 120), 96)               # 62 % black
    for code in dither.CODES:
        out = dither.dither(grey, code)
        black = sum(1 for v in out.convert("L").getdata() if v == 0) / float(120 * 120)
        want = 1.0 if code == "threshold" else 1 - 96 / 255.0
        check("%s: 1-bit, %.0f %% black" % (code, black * 100), out.mode == "1" and abs(black - want) < 0.06,
              "(mode %s, %.3f, want %.3f)" % (out.mode, black, want))
    picture = Image.linear_gradient("L").resize((90, 70))
    settings = JobSettings(bezier_weight=0)              # no levels curve: the dots alone are compared
    same = convert_halftoning(picture, settings).tobytes() == picture.convert("1").tobytes()
    other = convert_halftoning(picture, JobSettings(bezier_weight=0, dither="atkinson")).tobytes() \
        != picture.convert("1").tobytes()
    from kerfly.core import config as _config
    from_values = _config.job_settings_from_values(dict(_config.DEFAULT_VALUES, dither="stucki")).dither == "stucki"
    check("default Floyd-Steinberg is K40 Whisperer's; Atkinson differs; read from the settings",
          same and other and settings.dither == "floyd" and from_values, "(%s)" % [same, other, from_values])
    return failures


def test_updates():
    """New version check: versions compared as numbers, drafts and pre-releases
    left out, a skipped version not shown again (no network: the answer is given)."""
    from kerfly.core import updates
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s updates: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    check("1.3.10 is newer than 1.3.9, v1.4 than 1.3.3, 1.3.3 not than 1.3.3",
          updates.is_newer("1.3.10", "1.3.9") and updates.is_newer("v1.4", "1.3.3")
          and not updates.is_newer("1.3.3", "1.3.3") and not updates.is_newer("1.3.0", "1.3"))
    answer = {"tag_name": "v1.4.0", "html_url": "https://github.com/cyryllo/Kerfly/releases/tag/v1.4.0",
              "name": "Kerfly 1.4.0", "draft": False, "prerelease": False}
    r = updates.parse_latest(answer)
    check("GitHub's answer read: version, release page", r.version == "1.4.0" and r.url.endswith("/v1.4.0"))
    check("drafts and pre-releases are not offered",
          updates.parse_latest(dict(answer, draft=True)) is None
          and updates.parse_latest(dict(answer, prerelease=True)) is None)
    fetch = lambda current, timeout=6.0: updates.parse_latest(answer)
    check("a newer release is offered", updates.newer_release("1.3.3", fetch=fetch).version == "1.4.0")
    check("not when this one is as new", updates.newer_release("1.4.0", fetch=fetch) is None)
    check("not when the user skipped it", updates.newer_release("1.3.3", skipped="1.4.0", fetch=fetch) is None)
    check("a release newer than the skipped one is offered again",
          updates.newer_release("1.3.3", skipped="1.3.9", fetch=fetch) is not None)
    return errors


def test_simulate():
    """Job simulation: layer order, travel moves, durations from the layer speeds."""
    from kerfly.core.layers import default_layers, CUT
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design
    from kerfly.core.simulate import timeline, total_seconds
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s simulate: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    spec = ShapeSpec(kind="rectangle", width=40, height=30, operation="cut")
    e = Element(build_design(spec), x=1.0, y=-1.0, shape=spec)
    layers = default_layers()
    cut = [l for l in layers if l.kind == CUT][0]
    cut.speed, cut.passes = 10.0, 2
    steps = timeline([e], layers, JobSettings(), "mm")
    burn = sum(s.seconds for s in steps if s.burn)
    first = steps[0]
    check("rectangle 140 mm at 10 mm/s, 2 passes = 28 s of cutting", abs(burn - 28.0) < 1e-6, "(%.3f s)" % burn)
    check("starts with a travel move from home to the shape", not first.burn and (first.x0, first.y0) == (0.0, 0.0)
          and abs(first.x1 - 25.4) < 1e-6 or abs(first.y1 - 25.4) < 1e-6)
    check("total includes travel", total_seconds(steps) > burn)
    # a raster row with a gap: one row step, the laser on over the two dark parts only
    from PIL import Image
    from kerfly.core.layers import RASTER
    tmp = tempfile.mkdtemp()
    png = os.path.join(tmp, "gap.png")
    img = Image.new("L", (1000, 200), 255)
    img.paste(0, (0, 0, 300, 200))
    img.paste(0, (600, 0, 1000, 200))
    img.save(png, dpi=(1000, 1000))
    d = Design()
    loaders.load_image(png, d, 1000)
    shutil.rmtree(tmp, ignore_errors=True)
    re_ = Element(d, x=1.0, y=-1.0)
    rows = [st for st in timeline([re_], default_layers(), JobSettings(), "mm") if st.burn and st.kind == RASTER]
    # left to right: dark 0-30 % and 60-100 %; right to left: 0-40 % and 70-100 % of the way
    want = lambda st: (0.3, 0.6) if st.x1 > st.x0 else (0.4, 0.7)
    runs_ok = bool(rows) and len({st.x1 > st.x0 for st in rows}) == 2 and all(
        len(st.runs) == 2 and abs(st.runs[0][1] - want(st)[0]) < 0.01 and abs(st.runs[1][0] - want(st)[1]) < 0.01
        for st in rows)
    check("raster rows: the laser is on over the dark parts only (shown red there)", runs_ok,
          "(%d rows, %s)" % (len(rows), rows[0].runs if rows else None))
    return errors


def test_snap():
    """Object snapping targets and preferences."""
    from kerfly.core.snap import CENTRE, CORNER, EDGE, MIDDLE, SnapShape, find_snap, snap_offset
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s snap: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1

    square = SnapShape([[(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]])
    line = SnapShape([[(20, 0), (40, 20)]])
    shapes = [square, line]
    check("corner", find_snap(10.4, -0.3, shapes, 1.0) == (10, 0, CORNER))
    check("centre of the box", find_snap(5.2, 4.9, shapes, 1.0) == (5.0, 5.0, CENTRE))
    check("middle of a side", find_snap(10.3, 5.2, shapes, 1.0) == (10.0, 5.0, MIDDLE))
    hit = find_snap(25.6, 4.4, shapes, 1.0)
    check("point on a line", hit is not None and hit[2] == EDGE and abs(hit[0] - hit[1] - 20) < 1e-9, str(hit))
    check("corner wins over the edge next to it", find_snap(0.5, 3.0, shapes, 3.5)[2] == CORNER)
    check("nothing near", find_snap(15, 15, shapes, 1.0) is None)
    off = snap_offset([(9.2, 10.6), (50, 50)], shapes, 1.5)
    check("moving shape: offset to the nearest target", off is not None
          and abs(off[0] - 0.8) < 1e-9 and abs(off[1] + 0.6) < 1e-9, str(off))
    from kerfly.core.snap import find_axis_snap
    al = find_axis_snap(30.4, 12.0, [(30.0, 0.0), (0.0, 12.3)], 0.5)
    check("in line with other corners: x and y", al is not None and al[0] == 30.0 and al[1] == 12.3
          and len(al[2]) == 2)
    check("in line: nothing near", find_axis_snap(15, 15, [(0, 0)], 0.5) is None)
    many = SnapShape([[(i * 0.01, 0.0) for i in range(20000)]])
    check("detailed shapes are thinned out", len(many.points) < 7000 and find_snap(199.99, 0, [many], 0.5))
    return errors


def test_nest_outlines():
    """Nesting by the real outlines (sparrow): parts inside the bed area, no two closer than the gap (their real
    outlines), a part in the hole cut in another, nothing turned when turning is off, what does not fit on more
    sheets, a part larger than the bed alone."""
    from kerfly.core import nesting
    from kerfly.core.layout import Element
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s nest by outlines: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1
    if not nesting.outlines_available():
        print("SKIP  nest by outlines: spyrrow or pyclipper not installed")
        return 0
    import pyclipper

    def shape(kind, w, h, x, y, group=""):
        spec = ShapeSpec(kind=kind, width=w, height=h, operation="cut")
        e = Element(build_design(spec), shape=spec, group=group)
        e.x, e.y = x / 25.4, -y / 25.4
        return e

    def make():
        els = [shape("rectangle", 100, 100, 10, 10, "frame"), shape("rectangle", 70, 70, 25, 25, "frame")]
        els += [shape("ellipse", 30, 30, 150, 10 + 3 * i) for i in range(4)]
        els += [shape("rectangle", 25, 18, 200, 10 + 3 * i) for i in range(4)]
        els += [shape("rectangle", 15, 15, 250, 10, "pair"), shape("ellipse", 15, 15, 280, 10, "pair")]   # apart
        return els

    def material(part, grow_mm):
        areas, lines = nesting._part_paths(part)
        pco = pyclipper.PyclipperOffset()
        pco.AddPaths(areas, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
        for line in lines:
            pco.AddPath(line, pyclipper.JT_ROUND, pyclipper.ET_OPENROUND)
        return pco.Execute(grow_mm * nesting.CLIP)

    def clashes(placed, gap):
        """Pairs on one sheet closer than the gap (less 0.05 mm): their outlines grown by half of it overlap."""
        grown = [(sheet, material(part, gap / 2.0 - 0.05)) for part, sheet in placed]
        bad = 0
        for i in range(len(grown)):
            for j in range(i + 1, len(grown)):
                if grown[i][0] != grown[j][0]:
                    continue
                pc = pyclipper.Pyclipper()
                pc.AddPaths(grown[i][1], pyclipper.PT_SUBJECT, True)
                pc.AddPaths(grown[j][1], pyclipper.PT_CLIP, True)
                if sum(abs(pyclipper.Area(q)) for q in pc.Execute(pyclipper.CT_INTERSECTION)) > 1.0:
                    bad += 1
        return bad

    def inside(els, bw, bh):
        return all(e.bounds[0] >= -1e-6 and e.bounds[1] <= bw + 1e-6 and e.bounds[2] >= -bh - 1e-6
                   and e.bounds[3] <= 1e-6 for e in els)

    bw, bh = 200 / 25.4, 140 / 25.4
    els = make()
    placed, sheets = nesting.nest_outlines(els, bw, bh, 2.0, True, seconds=3)
    frame = placed[0][0]
    fx0, fx1, fy0, fy1 = frame[0].bounds
    hx0, hx1, hy0, hy1 = frame[1].bounds                       # the hole (the inner cut)
    in_hole = [part for part, _s in placed[1:] if all(hx0 <= e.bounds[0] and e.bounds[1] <= hx1 and
                                                      hy0 <= e.bounds[2] and e.bounds[3] <= hy1 for e in part)]
    check("on one sheet, inside the bed, no two parts closer than the gap of 2 mm",
          sheets == 1 and inside(els, bw, bh) and clashes(placed, 2.0) == 0, "(%d sheets, %d clashes)"
          % (sheets, clashes(placed, 2.0)))
    check("parts in the hole cut in the frame", len(in_hole) >= 2, "(%d)" % len(in_hole))
    pair = placed[-1][0]
    check("a group of separate pieces moves as one (their distance kept)", len(pair) == 2 and abs(
        math.dist(pair[0].centre, pair[1].centre) * 25.4 - 30.0) < 0.01)
    els = make()
    turns = [e.rotation for e in els]
    placed, sheets = nesting.nest_outlines(els, bw, bh, 3.0, False, seconds=2)
    check("turning off: nothing turned; gap 3 mm kept", [e.rotation for e in els] == turns
          and clashes(placed, 3.0) == 0 and inside(els, bw, bh))
    many = [shape("ellipse", 45, 45, 10 * i, 10) for i in range(14)]
    placed, sheets = nesting.nest_outlines(many, 120 / 25.4, 100 / 25.4, 2.0, True, seconds=2)
    check("what does not fit goes on more sheets, each inside the bed, none crowded",
          sheets >= 2 and inside(many, 120 / 25.4, 100 / 25.4) and clashes(placed, 2.0) == 0,
          "(%d sheets)" % sheets)
    big = [shape("rectangle", 300, 50, 0, 0), shape("rectangle", 20, 20, 10, 80)]
    placed, sheets = nesting.nest_outlines(big, bw, bh, 2.0, True, seconds=2)
    check("a part larger than the bed on a sheet of its own", sheets == 2 and placed[0][1] != placed[1][1])
    # a few parts on a big bed: together in the upper left corner, not spread down the bed's left edge
    few = [shape("rectangle", 70, 80, 100, 50), shape("polygon", 50, 60, 200, 30), shape("ellipse", 70, 80, 150, 150)]
    nesting.nest_outlines(few, 500 / 25.4, 400 / 25.4, 2.0, True, seconds=2)
    x0, x1, y0, y1 = (min(e.bounds[0] for e in few), max(e.bounds[1] for e in few),
                      min(e.bounds[2] for e in few), max(e.bounds[3] for e in few))
    used = (x1 - x0) * (y1 - y0) * 25.4 ** 2
    own = sum((e.bounds[1] - e.bounds[0]) * (e.bounds[3] - e.bounds[2]) for e in few) * 25.4 ** 2
    check("a few parts packed together in the upper left corner", used < 1.5 * own and abs(x0) * 25.4 < 3
          and abs(y1) * 25.4 < 3, "(%.0f mm² for %.0f mm² of parts)" % (used, own))
    stopped = nesting.nest_outlines(make(), bw, bh, 2.0, True, seconds=2, stop=lambda: True)
    check("stopped: nothing planned", stopped is None)
    return errors


def test_turned_on_bed():
    """An element turned by an odd angle is on the bed when its lines are (its turned design rectangle may
    stick out: the user's test 2026-11-20), and the job starts at its lines' corner."""
    from kerfly.core.layers import layout_frame
    from kerfly.core.layout import Element, geometry_bounds, on_bed
    from kerfly.core.shapes import ShapeSpec, build_design
    errors = 0
    spec = ShapeSpec(kind="ellipse", width=80, height=30, operation="cut")
    e = Element(build_design(spec), shape=spec)
    e.rotation = 10.0
    w, h = e.size
    gx0, gx1, gy0, gy1 = geometry_bounds(e)
    e.x += 0.2 / 25.4 - gx0                               # the lines 0.2 mm from the left edge
    e.y += -0.2 / 25.4 - gy1                              # and from the top
    gx0, gx1, gy0, gy1 = geometry_bounds(e)
    box_out = e.bounds[0] < 0 or e.bounds[3] > 0
    ok = box_out and on_bed(e, 300 / 25.4, 200 / 25.4) and abs(gx0 - 0.2 / 25.4) < 1e-6
    frame, origin = layout_frame([e, Element(build_design(spec), x=1.0, y=-3.0, shape=spec)])
    ok = ok and abs(origin[0] - gx0) < 1e-9 and abs(origin[1] - gy1) < 1e-9
    e.rotation = 90.0
    ok = ok and geometry_bounds(e) == e.bounds              # a quarter turn: the bounds as they were
    print("%-5s turned element: on the bed by its lines (its turned rectangle sticks out), the job's corner at "
          "its lines" % ("OK" if ok else "FAIL"))
    errors += 0 if ok else 1
    return errors


def test_short_moves():
    """K40: moves between cuts up to short_moves (mm) are made in the cutting mode with the laser off, without
    the board's stop and fast move (a living hinge's bridges: the head "went off" at each one, the user's test
    2026-11-21); 0 (the default) gives the same data as before."""
    from kerfly.core.shapes import ShapeSpec, build_design
    spec = ShapeSpec(kind="rectangle", width=60, height=30, operation="cut")
    spec.hinge_pattern = "straight"

    def egv(mm):
        s = config.job_settings_from_values(dict(config.DEFAULT_VALUES, short_moves=str(mm)))
        data = job.build_job(build_design(spec), s, "Vector_Cut")[0].data
        return job.egv_file_bytes(data), s
    old = {k: v for k, v in config.DEFAULT_VALUES.items() if k != "short_moves"}     # settings from before it
    plain = job.egv_file_bytes(job.build_job(build_design(spec), config.job_settings_from_values(old),
                                             "Vector_Cut")[0].data)
    off, s0 = egv(0)
    on, s5 = egv(5)
    fast_off, fast_on = off.count(b"N"), on.count(b"N")
    ok = s0.short_moves_mm == 0.0 and s5.short_moves_mm == 5.0 and fast_on < fast_off / 5 and on != off
    same = plain == off
    print("%-5s short moves (K40): a hinge's bridges crossed without fast moves at 5 mm (%d -> %d), 0 = as "
          "before" % ("OK" if ok and same else "FAIL", fast_off, fast_on))
    return 0 if ok and same else 1


def test_release_notes():
    """tools/release_notes.py: links to a version's files point at its real tag (v1.8.0; a development version
    without "v" and without the last ".0": 2.0b2)."""
    import importlib.util
    import re as _re
    errors = 0

    def check(name, ok, detail=""):
        nonlocal errors
        print("%-5s release notes: %s %s" % ("OK" if ok else "FAIL", name, detail))
        errors += 0 if ok else 1
    spec = importlib.util.spec_from_file_location("release_notes",
                                                  os.path.join(ROOT_DIR, "tools", "release_notes.py"))
    rn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rn)
    tags = {v: rn.tag_of(v) for v in ("1.8.0", "2.0.0", "2.0.0a1", "2.0.0b2", "2.1.0b1", "2.0.1b1")}
    check("tags of stable and development versions", tags == {"1.8.0": "v1.8.0", "2.0.0": "v2.0.0",
                                                              "2.0.0a1": "2.0a1", "2.0.0b2": "2.0b2",
                                                              "2.1.0b1": "2.1b1", "2.0.1b1": "2.0.1b1"}, str(tags))
    links = set(_re.findall(r"/blob/([^/]+)/", rn.downloads_preview_pl("2.0.0b2") + rn.downloads_preview_en(
        "2.0.0b2") + rn.downloads_pl("1.8.0") + rn.downloads_en("1.8.0")))
    check("download links point at the tags", links == {"2.0b2", "v1.8.0"}, str(links))
    # a beta's text is its own (what changed since the previous beta), Polish first, with the warning and the
    # AppImage; a stable version's comes from the changelogs
    beta = rn.notes("2.0.0b3")
    pl_at, en_at = beta.find("Zmiany od Beta 2"), beta.find("Changes since Beta 2")
    check("a beta's own notes, Polish then English, the warning, the AppImage, links to its tag",
          beta.startswith("> [!WARNING]") and 0 < pl_at < en_at and "Kerfly-2.0.0b3-x86_64.AppImage" in beta
          and "### Dodane\n\n- **Połącz w polilinię**" not in beta and "/blob/2.0b3/" in beta
          and "/blob/v2.0" not in beta)
    check("titles: Kerfly 2.0.0 Beta 3, Kerfly 1.8.0", rn.title("2.0.0b3") == "Kerfly 2.0.0 Beta 3"
          and rn.title("2.0.0a1") == "Kerfly 2.0.0 Alpha 1" and rn.title("1.8.0") == "Kerfly 1.8.0")
    stable = rn.notes("1.8.0")
    check("a stable version's notes from the changelogs", "[!WARNING]" not in stable and "## Po polsku" in stable
          and "windows-setup.exe" in stable)
    return errors


def main():
    with open(MANIFEST) as f:
        baseline = json.load(f)["cases"]
    failures = 0
    for name, (source, operation, overrides) in CASES.items():
        if source == "svg" and not INKSCAPE:
            print("SKIP  %-26s (Inkscape not installed)" % name)
            continue
        failures += run_case(name, source, operation, JobSettings(**overrides), baseline)

    for name, (source, operation, lines) in SETTINGS_FILE_CASES.items():
        if source == "svg" and not INKSCAPE:
            print("SKIP  %-26s (Inkscape not installed)" % name)
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("\n".join(lines) + "\n")
        try:
            settings = config.job_settings_from_values(config.read_settings_file(f.name))
        finally:
            os.remove(f.name)
        failures += run_case(name, source, operation, settings, baseline)

    failures += test_settings_file()
    failures += test_images(baseline)
    failures += test_layout(baseline)
    failures += test_shapes()
    failures += test_layers(baseline)
    failures += test_job_position()
    failures += test_materials()
    failures += test_arrange()
    failures += test_snap()
    failures += test_curves()
    failures += test_simulate()
    failures += test_usblib()
    failures += test_udev()
    failures += test_generators()
    failures += test_cut_order()
    failures += test_pattern_fill()
    failures += test_dither()
    failures += test_box_dividers()
    failures += test_hinge_box()
    failures += test_sliding_lid()
    failures += test_box_sheets()
    failures += test_box_assembly()
    failures += test_offset()
    failures += test_file_encodings()
    failures += test_job_cache()
    failures += test_home_upper_right_layout()
    failures += test_updates()
    failures += test_nest_outlines()
    failures += test_release_notes()
    failures += test_turned_on_bed()
    failures += test_short_moves()

    gui_modules = sorted(m for m in sys.modules if m.split(".")[0] in ("tkinter", "_tkinter", "PySide6", "PyQt6"))
    if gui_modules:
        failures += 1
        print("ERROR core imported GUI modules: %s" % ", ".join(gui_modules))
    else:
        print("OK    core runs without any GUI toolkit loaded")

    print("\n%d case(s) failed." % failures if failures else "\nAll cases passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Sculpts the clay artwork for ../index.html and writes it into the page.

Every model below is our own, built from simple shapes and rendered with Blender's Python module.
The pictures are saved as small WebP files inside index.html, so a phone only ever shows flat images.

  pip install bpy pillow              (needs Python 3.13)
  python tools/make_clay.py           sculpt everything, then write it into the page
  python tools/make_clay.py frog pod  only pictures whose name starts with these words
  python tools/make_clay.py --pack    only write the pictures already rendered into the page

Rendered pictures wait in $CLAY_OUT (default /tmp/pip-clay).
"""
import base64, json, math, os, pathlib, random, re, sys

OUT = pathlib.Path(os.environ.get("CLAY_OUT", "/tmp/pip-clay")); OUT.mkdir(parents=True, exist_ok=True)
PAGE = pathlib.Path(__file__).resolve().parent.parent / "index.html"
INK, MILK, CORAL, SUN, LEAF, SEA, BERRY = "#2a2340", "#fffaf0", "#ff6f4e", "#ffc23c", "#57b257", "#2ba6b0", "#c2387a"
PIP = {"c0": ("#ff9a35", "#ffd08a", "#ee7a1c"), "c1": ("#4fbfc6", "#b3ecea", "#2e989f"), "c2": ("#f27ba8", "#ffcfe0", "#d9548a"),
       "c3": ("#9a7be0", "#d6c8fa", "#7a59c8"), "c4": ("#86c94a", "#d3f0a8", "#62a62c"), "c5": ("#ffd02e", "#fff3b0", "#e8ab12")}
PAINT = {"red": "#e8362f", "blue": "#2474e0", "green": "#36a83a", "yellow": "#ffd21f", "orange": "#ff8412", "purple": "#8a45d6"}


def pack():
    data = {p.stem: base64.b64encode(p.read_bytes()).decode() for p in sorted(OUT.glob("*.webp"))}
    spots = {p.stem[6:]: json.loads(p.read_text()) for p in sorted(OUT.glob("spots-*.json"))}
    html = PAGE.read_text()
    for name, value in (("clay-data", data), ("spot-data", spots)):
        body = json.dumps(value, separators=(",", ":")).replace('","', '",\n"')
        html, n = re.subn(rf'(<script id="{name}" type="application/json">)(.*?)(</script>)', lambda m: m[1] + body + m[3], html, flags=re.S)
        if n != 1: sys.exit(f"{name} block not found in {PAGE}")
    PAGE.write_text(html); print(f"{len(data)} pictures, {sum(map(len, data.values())) // 1024} KB in the page")


if "--pack" in sys.argv: pack(); sys.exit()

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
from PIL import Image

mats, group, hold = {}, None, False


def reset():
    global group, hold
    bpy.ops.wm.read_factory_settings(use_empty=True); mats.clear(); group = None; hold = False; random.seed(4)
    s = bpy.context.scene; s.render.engine = "CYCLES"; s.cycles.samples = 40; s.cycles.use_denoising = True; s.cycles.max_bounces = 5
    s.view_settings.view_transform = "Standard"; s.render.film_transparent = True
    w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = rgb("#e4f0f2"); bg.inputs[1].default_value = .62


def rgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c] + [1]


def clay(h, rough, bump):
    """Matte clay with faint thumb marks."""
    k = (h, rough, bump)
    if k not in mats:
        m = mats[k] = bpy.data.materials.new(h); m.use_nodes = True; n = m.node_tree
        b = next(x for x in n.nodes if x.type == "BSDF_PRINCIPLED"); b.inputs["Base Color"].default_value = rgb(h); b.inputs["Roughness"].default_value = rough
        b.inputs["Subsurface Weight"].default_value = .12; b.inputs["Subsurface Radius"].default_value = (.2, .1, .06)
        if bump:
            t, a, u = (n.nodes.new("ShaderNode" + x) for x in ("TexCoord", "TexNoise", "Bump"))
            a.inputs["Scale"].default_value = 5; a.inputs["Detail"].default_value = 3; u.inputs["Strength"].default_value = bump; u.inputs["Distance"].default_value = .12
            n.links.new(t.outputs["Object"], a.inputs["Vector"]); n.links.new(a.outputs["Fac"], u.inputs["Height"]); n.links.new(u.outputs["Normal"], b.inputs["Normal"])
    return mats[k]


def finish(o, h, rough=.62, bump=.25):
    o.data.materials.append(clay(h, rough, bump)); o.is_holdout = hold
    if group: o.parent = group
    return o


class Group:
    """Everything modelled inside is moved, turned and scaled together."""
    def __init__(self, at=(0, 0, 0), size=1, turn=(0, 0, 0)): self.at, self.size, self.turn = at, size, turn
    def __enter__(self):
        global group
        self.old = group; self.e = e = bpy.data.objects.new("g", None); bpy.context.collection.objects.link(e); e.parent = group; group = e
    def __exit__(self, *_):
        global group
        group = self.old; self.e.location = self.at; self.e.scale = (self.size,) * 3; self.e.rotation_euler = self.turn


def ball(p, s, h, turn=(0, 0, 0), f=None, rough=.62, bump=.25):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=28, location=p, rotation=turn); o = bpy.context.object
    if f:
        for v in o.data.vertices: v.co = f(v.co)
    o.scale = (s, s, s) if isinstance(s, (int, float)) else s; bpy.ops.object.shade_smooth(); return finish(o, h, rough, bump)


def tube(pts, w, h, taper=None, bump=.25):
    c = bpy.data.curves.new("t", "CURVE"); c.dimensions = "3D"; c.bevel_depth = w; c.bevel_resolution = 8; c.use_fill_caps = True
    s = c.splines.new("NURBS"); s.points.add(len(pts) - 1); s.order_u = min(4, len(pts)); s.use_endpoint_u = True
    for i, p in enumerate(pts): s.points[i].co = (*p, 1); s.points[i].radius = taper[i] if taper else 1
    o = bpy.data.objects.new("t", c); bpy.context.collection.objects.link(o); finish(o, h, bump=bump)
    for k in (0, -1): ball(pts[k], w * (taper[k] if taper else 1), h, bump=bump)


def ring(p, r, w, h, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=w, major_segments=64, minor_segments=20, location=p, rotation=turn)
    bpy.ops.object.shade_smooth(); return finish(bpy.context.object, h)


def soften(o, w):
    m = o.modifiers.new("b", "BEVEL"); m.width = w; m.segments = 6; m.limit_method = "ANGLE"; bpy.context.view_layer.objects.active = o
    for f in o.data.polygons: f.use_smooth = True


def box(p, s, h, turn=(0, 0, 0), bev=.12):
    bpy.ops.mesh.primitive_cube_add(size=1, location=p, rotation=turn); o = bpy.context.object; o.scale = s
    bpy.ops.object.transform_apply(location=False, rotation=False); soften(o, bev); return finish(o, h)


def cone(p, r1, r2, d, h, turn=(0, 0, 0), bev=.08):
    bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=r1, radius2=r2, depth=d, location=p, rotation=turn); o = bpy.context.object; soften(o, bev); return finish(o, h)


def slab(points, p, s, h, thick=.34, turn=(math.pi / 2, 0, 0), bev=.13):
    """A flat outline cut from a slab of clay, with soft edges."""
    n = len(points); me = bpy.data.meshes.new("s")
    me.from_pydata([(x, y, z) for z in (-thick / 2, thick / 2) for x, y in points], [], [list(range(n))[::-1], list(range(n, 2 * n))] + [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)])
    o = bpy.data.objects.new("s", me); bpy.context.collection.objects.link(o); o.location = p; o.scale = (s,) * 3; o.rotation_euler = turn
    m = o.modifiers.new("b", "BEVEL"); m.width = bev; m.segments = 6; m.limit_method = "ANGLE"; m.angle_limit = .6
    for f in me.polygons: f.use_smooth = True
    return finish(o, h, .5, .12)


def text(t, p, size, h, turn=(math.pi / 2, 0, 0)):
    c = bpy.data.curves.new("x", "FONT"); c.body = t; c.size = size; c.extrude = .03; c.bevel_depth = .03; c.align_x = "CENTER"; c.align_y = "CENTER"
    o = bpy.data.objects.new("x", c); bpy.context.collection.objects.link(o); o.location = p; o.rotation_euler = turn; return finish(o, h)


def leaf(p, s, h, turn): return ball(p, s, h, turn, lambda v: Vector((v.x + 1, v.y * (1 - .55 * max(v.x, 0) ** 2), v.z * .22 + .1 * v.x ** 2)))
def dot_eye(p, r): ball(p, r, INK, rough=.2, bump=0)


def eye(p, r, turn=0, look=0):
    x, y, z = p; ball(p, (r, r * .55, r * 1.12), MILK, (0, 0, turn), rough=.35, bump=.05)
    ball((x + look * r + math.sin(turn) * r * .4, y - r * .42, z - r * .05), (r * .56, r * .3, r * .64), INK, (0, 0, turn), rough=.2, bump=0)
    ball((x + look * r + math.sin(turn) * r * .4 + r * .2, y - r * .7, z + r * .2), r * .17, "#ffffff", rough=.3, bump=0)


# ---------- Pip, in layers so the page can move the arms, mouth, eyes and sprout ----------
def rad(z): return .92 * math.sqrt(max(0, 1 - z * z)) * (1 - .27 * z)
def on(a, z, push=0): r = rad(z) + push; return (math.sin(a) * r, -math.cos(a) * r, z * 1.2 + 1.42)


def pip_body(c="c0", all_of_it=False):
    a, b, d = PIP[c]
    ball((0, 0, 1.42), 1, a, f=lambda v: Vector((v.x * .92 * (1 - .27 * v.z), v.y * .92 * (1 - .27 * v.z), v.z * 1.2)))
    if hold: return
    ball((0, -.42, .92), (.6, .56, .56), b)
    for s in (-1, 1):
        ball((s * .42, -.12, .16), (.34, .42, .18), d); x, y, z = on(s * .72, .05, -.045); ball((x, y, z), (.13, .07, .1), "#ff6f55", (0, 0, s * .72))


def pip_arm(c="c0", side=1, up=False):
    s = side; tube([(s * .72, 0, 1.45), (s * 1.0, -.08, 1.55 if up else 1.28), (s * 1.24, -.12, 2.0 if up else .92)], .15, PIP[c][2])


def pip_eyes():
    for s in (-1, 1):
        x, y, z = on(s * .40, .3, -.06); ball((x, y, z), (.235, .13, .28), MILK, (0, 0, s * .4), rough=.35, bump=.05)
        x, y, z = on(s * .36, .285, .045); ball((x, y, z), (.13, .07, .155), INK, (0, 0, s * .36), rough=.2, bump=0)
        x, y, z = on(s * .36 + .05, .335, .105); ball((x, y, z), .042, "#ffffff", rough=.3, bump=0)


def pip_smile(): tube([on(-.24, 0), on(-.14, -.12, .015), on(.14, -.12, .015), on(.24, 0)], .036, INK, bump=0)
def pip_mouth(): x, y, z = on(0, -.1, -.03); ball((x, y, z), (.19, .07, .19), "#7a1f3d", rough=.4, bump=0); ball((x, y - .035, z - .09), (.12, .06, .08), "#ff8f8f", rough=.4, bump=0)
def pip_sprout(): tube([(0, 0, 2.5), (-.03, 0, 2.8), (.03, 0, 3.0)], .06, "#2f8f5b"); leaf((.02, 0, 2.95), (.33, .23, .3), "#8fd45a", (0, -.4, 0)); leaf((.02, 0, 2.92), (.3, .21, .3), "#63b548", (0, -.35, math.pi))


def bloom(p=(0, -.1, 3.05), s=1):
    x, y, z = p
    for i in range(6): a = i * math.tau / 6; ball((x + math.cos(a) * .2 * s, y, z + math.sin(a) * .2 * s), (.15 * s, .07 * s, .15 * s), "#ff8fb8")
    ball((x, y - .05 * s, z), (.13 * s, .09 * s, .13 * s), SUN)


def whole_pip(): pip_body(); pip_arm(side=-1); pip_arm(side=1, up=True); pip_eyes(); pip_smile(); pip_sprout()


HEAD = 2.18   # where a hat sits
def h1(): ball((0, 0, HEAD), (1.12, 1.0, .1), "#f4c04a"); ball((0, 0, HEAD + .1), (.6, .6, .55), "#ffd873", f=lambda v: Vector((v.x, v.y, max(v.z, -.1)))); ring((0, 0, HEAD + .14), .58, .075, BERRY)
def h2():
    cone((0, 0, HEAD + .12), .62, .7, .3, SUN)
    for i in range(7): a = i * math.tau / 7 - math.pi / 2; cone((math.cos(a) * .58, math.sin(a) * .58, HEAD + .42), .2, .02, .42, SUN); ball((math.cos(a) * .58, math.sin(a) * .58, HEAD + .66), .08, [BERRY, SEA][i % 2])
def h3():
    ball((0, 0, HEAD), (1.0, .95, .1), "#4b3fa0"); cone((0, 0, HEAD + .55), .62, .03, 1.15, "#5a4cba")
    slab(STAR, (0, -.5, HEAD + .42), .2, SUN); ring((0, 0, HEAD + .1), .59, .07, SUN)
def h4(): ball((0, 0, HEAD), (.68, .7, .52), SEA); ball((0, -.72, HEAD + .04), (.5, .46, .07), CORAL, (.12, 0, 0)); ball((0, 0, HEAD + .52), .09, CORAL)
def h5():
    tube([(-.83, 0, 1.75), (-.8, 0, 2.5), (0, 0, 2.95), (.8, 0, 2.5), (.83, 0, 1.75)], .07, INK)
    for s in (-1, 1): ball((s * .84, -.06, 1.72), (.17, .3, .3), CORAL)
def h6():
    for s in (-1, 1): ball((s * .36, -.5, HEAD + .28), (.36, .16, .25), BERRY, (0, s * .25, 0), lambda v: Vector((v.x, v.y, v.z * (.55 + .45 * abs(v.x)))))
    ball((0, -.56, HEAD + .28), .13, "#8f2358")
def f1():
    for s in (-1, 1): x, y, z = on(s * .4, .3, .1); ring((x, y, z), .29, .045, INK, (math.pi / 2, 0, s * .3))
    x, y, z = on(0, .32, .1); tube([(-.1, y, z), (.1, y, z)], .045, INK)
def f2():
    for s in (-1, 1): x, y, z = on(s * .4, .3, .12); slab(STAR, (x, y, z), .36, CORAL, turn=(math.pi / 2, 0, s * .3)); slab(STAR, (x, y - .06, z), .22, INK, turn=(math.pi / 2, 0, s * .3))
def f3():
    r = rad(-.27) + .02; ring((0, 0, 1.42 - .27 * 1.2), r, .13, BERRY); ball((.42, -r + .02, .9), (.15, .1, .32), "#a02a62", (0, -.25, 0))
def f4():
    y = -rad(-.38) - .05
    for s in (-1, 1): ball((s * .24, y, .97), (.24, .12, .18), SEA, (0, s * .2, 0), lambda v: Vector((v.x, v.y, v.z * (.5 + .5 * abs(v.x)))))
    ball((0, y - .06, .97), .09, "#17727a")


# ---------- the twelve friends ----------
FRIENDS = [("#ff7f66", "#d9533a", "round", 2, "ears", "spots"), ("#59b8e6", "#2c86b8", "tall", 1, "horn", "stripes"), ("#7ed9b5", "#3da582", "cloud", 2, "leaf", ""), ("#f58ab5", "#cc5587", "pear", 2, "bow", "spots"),
           ("#d8a66a", "#a87639", "potato", 2, "tuft", ""), ("#a88be8", "#7556c4", "square", 3, "feelers", "stripes"), ("#e6e8ff", "#aab0dd", "ghost", 2, "", ""), ("#ffd24a", "#d99c12", "spiky", 2, "feelers", ""),
           ("#e0506e", "#a62a49", "round", 2, "feelers", "spots"), ("#8f7ff0", "#5f4fc7", "flower", 2, "", ""), ("#ff9f45", "#cf6f17", "square", 2, "horns", "stripes"), ("#69c25a", "#3b8c30", "tall", 2, "spikes", "")]


def friend(i):
    a, d, shape, eyes, top, belly = FRIENDS[i]; w, h, front, mid = {"tall": (.62, 1.0, .6, 1.12), "pear": (.86, .95, .8, 1.05), "ghost": (.8, .98, .75, 1.08)}.get(shape, (.88, .86, .86, 1.0))
    if shape in ("round", "spiky", "flower"): ball((0, 0, 1), (.88, .8, .86), a)
    if shape == "tall": ball((0, 0, 1.12), (.62, .6, 1.0), a, f=lambda v: Vector((v.x, v.y, math.copysign(abs(v.z) ** .8, v.z))))
    if shape == "pear": ball((0, 0, 1.05), (.86, .8, .95), a, f=lambda v: Vector((v.x * (1 - .3 * v.z), v.y * (1 - .3 * v.z), v.z)))
    if shape == "potato": ball((0, 0, 1), (.9, .8, .86), a, f=lambda v: Vector((v.x * (1 + .12 * v.z) + .1 * v.z * v.z, v.y, v.z + .1 * v.x)))
    if shape == "square": box((0, 0, 1), (1.6, 1.4, 1.5), a, bev=.42); front = .74
    if shape == "cloud":
        for x, y, z, r in ((0, 0, .95, .75), (-.62, .05, .75, .45), (.64, .05, .78, .47), (-.4, .05, 1.35, .42), (.38, .05, 1.42, .45)): ball((x, y, z), r, a)
        front = .74
    if shape == "ghost":
        ball((0, 0, 1.08), (.8, .75, .98), a, f=lambda v: Vector((v.x, v.y, v.z)) if v.z > 0 else Vector((v.x / max(.35, math.sqrt(max(0, 1 - v.z ** 2))) * (1 if v.z > -.95 else .3), v.y / max(.35, math.sqrt(max(0, 1 - v.z ** 2))) * (1 if v.z > -.95 else .3), v.z * .85 + .06 * math.sin(6 * math.atan2(v.y, v.x)) * -v.z)))
    if shape == "spiky":
        for k in range(16): t = k * math.tau / 16; cone((math.cos(t) * .92, .1, 1 + math.sin(t) * .9), .2, .03, .42, d, (0, math.pi / 2 - t, 0), .03)
    if shape == "flower":
        for k in range(9): t = k * math.tau / 9; ball((math.cos(t) * .85, .15, 1.02 + math.sin(t) * .82), (.34, .2, .34), d)
    if shape != "ghost":
        for s in (-1, 1): ball((s * .36, -.16, .13), (.28, .36, .15), d)
    top_z = mid + h
    if top == "ears" or top == "horns":
        for s in (-1, 1): cone((s * .5, 0, top_z - .02), .24, .04, .55, d if top == "ears" else MILK, (0, s * .3, 0), .04)
    if top == "horn": cone((0, -.05, top_z + .12), .2, .03, .6, SUN, bev=.03)
    if top == "leaf": tube([(0, 0, top_z - .3), (0, 0, top_z + .1)], .05, "#2f8f5b"); leaf((0, 0, top_z + .08), (.28, .2, .3), "#6dbe4b", (0, -.4, 0))
    if top == "bow":
        for s in (-1, 1): ball((s * .26, -.3, top_z - .02), (.27, .12, .2), SEA, f=lambda v: Vector((v.x, v.y, v.z * (.5 + .5 * abs(v.x)))))
        ball((0, -.36, top_z - .02), .1, "#17727a")
    if top == "tuft":
        for s in (-1, 0, 1): tube([(s * .08, 0, top_z - .1), (s * .2, 0, top_z + .15), (s * .4, 0, top_z + .28)], .06, d)
    if top == "feelers":
        for s in (-1, 1): tube([(s * .3, 0, top_z - .15), (s * .4, 0, top_z + .2), (s * .58, 0, top_z + .38)], .05, d); ball((s * .58, 0, top_z + .4), .12, d)
    if top == "spikes":
        for k in (-1, 0, 1): cone((k * .3, 0, top_z + .05 - .1 * abs(k)), .17, .02, .45, d, (0, k * .3, 0), .03)
    z = mid + .2; y = -front * .93
    for x, dz, r in {1: [(0, .1, .3)], 2: [(-.29, 0, .21), (.29, 0, .21)], 3: [(-.42, 0, .17), (0, .18, .19), (.42, 0, .17)]}[eyes]: eye((x, y if shape == "square" else y + abs(x) * .35, z + dz), r, 0 if shape == "square" else x * .7)
    tube([(-.16, y - .02, z - .34), (-.07, y - .05, z - .43), (.07, y - .05, z - .43), (.16, y - .02, z - .34)], .035, INK, bump=0)
    skin = lambda x, q: (x, -.71 if shape == "square" else -front * math.sqrt(max(.02, 1 - ((q - mid) / h) ** 2 - (x / w) ** 2)), q)
    if belly == "spots":
        for x, q in ((-.4, .52), (0, .42), (.4, .54)): ball(skin(x, q), (.12, .08, .12), d)
    if belly == "stripes":
        for q in (.62, .42): tube([skin(x, q - .06 + abs(x) * .2) for x in (-.34, -.17, 0, .17, .34)], .05, d)


# ---------- things ----------
STAR = [(math.cos(math.pi / 2 + i * math.pi / 5) * r, math.sin(math.pi / 2 + i * math.pi / 5) * r) for i in range(10) for r in [1 if i % 2 == 0 else .56]]
def ngon(n, r=1, t=90, ry=None): return [(math.cos(math.radians(t + i * 360 / n)) * r, math.sin(math.radians(t + i * 360 / n)) * (ry or r)) for i in range(n)]
HEART = [(16 * math.sin(t) ** 3 / 17, (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2) / 16) for t in [-i * math.tau / 56 for i in range(56)]]
SHAPES = {"circle": ngon(64, .92), "square": [(.84, .84), (-.84, .84), (-.84, -.84), (.84, -.84)], "triangle": [(0, .92), (-1, -.8), (1, -.8)], "star": STAR, "heart": HEART,
          "rectangle": [(1.08, .6), (-1.08, .6), (-1.08, -.6), (1.08, -.6)], "oval": ngon(64, 1.08, ry=.68), "diamond": [(0, 1.08), (-.72, 0), (0, -1.08), (.72, 0)], "pentagon": ngon(5), "hexagon": ngon(6, 1, 0)}


def star(h=SUN): slab(STAR, (0, 0, 0), 1, h)


def fruit(p=(0, 0, 0), s=1, h="#f0453a", stalk=True):
    x, y, z = p; ball(p, s, h, f=lambda v: Vector((v.x, v.y, v.z * .92 - .16 * math.exp(-9 * (v.x ** 2 + v.y ** 2)) * (1 if v.z > 0 else -.6))), rough=.42, bump=.12)
    if stalk: tube([(x, y, z + s * .7), (x + s * .08, y, z + s * 1.2)], s * .08, "#7a4a28"); leaf((x + s * .06, y, z + s), (s * .3, s * .22, s * .3), "#63b548", (0, -.5, 0))


def strawberry():
    f = lambda v: Vector((v.x * (1 + .32 * v.z), v.y * (1 + .32 * v.z), v.z * 1.12)); ball((0, 0, 0), .9, "#f03a48", f=f, rough=.42, bump=.1)
    for r, z in enumerate((-.6, -.25, .1, .45)):
        for k in range(12): a = k * math.tau / 12 + r * .26; q = math.sqrt(1 - z * z); v = f(Vector((math.cos(a) * q, math.sin(a) * q, z))) * .9; ball(v, (.05, .05, .075), "#ffd873", bump=0)
    for k in range(7): leaf((0, 0, .95), (.36, .2, .3), "#57b257", (0, .15, k * math.tau / 7))
    tube([(0, 0, .95), (.08, 0, 1.3)], .07, "#3f9a4a")


def banana():
    tube([(-1.0, 0, .75), (-.85, 0, -.1), (-.2, 0, -.62), (.6, 0, -.5), (1.1, 0, .1)], .34, "#ffd034", [.42, .95, 1.1, 1, .4]); ball((-1.0, 0, .84), (.12, .12, .2), "#8a5a2a"); ball((1.14, 0, .17), .12, "#8a5a2a")


def round_tree(p, s=1, fruits=True, h="#57b257"):
    with Group(p, s):
        tube([(0, 0, 0), (0, 0, .7), (.05, 0, 1.4)], .2, "#a86c3c", [1.4, 1, 1])
        for x, y, z, r in ((0, 0, 2.1, .95), (-.65, 0, 1.75, .62), (.68, .05, 1.8, .65), (.15, .1, 2.75, .6)): ball((x, y, z), r, h)
        if fruits:
            for q in ((-.3, -.92, 2.2), (.4, -.86, 1.95), (-.8, -.58, 1.8), (.85, -.6, 1.95), (.15, -.52, 2.9)): fruit(q, .17)


def pine(p, s=1, h="#3f9e58"):
    with Group(p, s):
        tube([(0, 0, 0), (0, 0, .6)], .18, "#8a5a33")
        for z, r in ((.85, .85), (1.4, .68), (1.9, .48)): cone((0, 0, z), r, .08, .85, h, bev=.12)


def palm(p, h=2.4, lean=.5):
    x, y, z = p; top = (x + lean, y, z + h); tube([p, (x + lean * .1, y, z + h * .4), (x + lean * .5, y, z + h * .8), top], .15, "#b57a45", [1.3, 1, .85, .7])
    for i in range(7):
        a = i * math.tau / 7 + .3; tube([(top[0] + math.cos(a) * d, top[1] + math.sin(a) * d, top[2] + q) for d, q in ((0, 0), (.5, .32), (1, .12), (1.3, -.42))], .15, ["#4fae5a", "#6cc35c"][i % 2], [.7, 1.25, .9, .25])
    for a in (3.9, 4.9, 5.7): ball((top[0] + math.cos(a) * .2, top[1] + math.sin(a) * .2, top[2] - .14), .15, "#8a5530")


def mushroom(p, s, h):
    with Group(p, s):
        tube([(0, 0, 0), (0, 0, .7)], .26, "#fff0d8", [1.2, .9]); ball((0, 0, .72), (.8, .8, .66), h, f=lambda v: Vector((v.x, v.y, max(v.z, -.12))))
        for a, e, r in ((-1.9, .5, .14), (-1.1, .75, .12), (-1.45, 1.15, .13), (-.4, .5, .12), (-2.7, .6, .11)): ball((math.cos(a) * math.cos(e) * .8, math.sin(a) * math.cos(e) * .8, .72 + math.sin(e) * .66), (r, r, r * .6), MILK)


def flower(p, s, h):
    with Group(p, s):
        tube([(0, 0, 0), (0, 0, .7)], .06, "#2f8f5b"); leaf((0, 0, .15), (.2, .12, .2), "#63b548", (0, -.5, .2))
        for i in range(6): a = i * math.tau / 6; ball((math.cos(a) * .24, math.sin(a) * .16 - .05, .85 + math.sin(a) * .18), (.17, .14, .13), h)
        ball((0, -.14, .9), .15, SUN if h != SUN else CORAL)


def mountain(p, s, h):
    with Group(p, s): cone((0, 0, 1.2), 1.7, .2, 2.4, h, bev=.4); cone((0, 0, 2.05), .72, .17, .82, "#fff6e6", bev=.2)


def fish(p, h, d, turn=0):
    with Group(p, 1, (-.5, -.35, turn)): ball((0, 0, 0), (.34, .2, .22), h); [leaf((-.26, 0, 0), (.13, .12, .4), d, (0, t, math.pi)) for t in (-.5, .5)]; dot_eye((.2, -.15, .07), .05)


def frog(p=(0, 0, 0), s=1):
    with Group(p, s):
        g, d = "#72cf4a", "#4aa336"
        for k in (-1, 1): ball((k * .72, .05, .36), (.36, .5, .36), d); ball((k * .5, -.55, .09), (.26, .3, .09), d); ball((k * .38, -.16, 1.12), .27, g); eye((k * .38, -.36, 1.17), .19)
        ball((0, 0, .58), (.78, .66, .58), g); ball((0, -.3, .36), (.5, .42, .34), "#d4f3a8")
        tube([(-.34, -.6, .72), (-.14, -.7, .6), (.14, -.7, .6), (.34, -.6, .72)], .035, INK, bump=0)


def lily(h="#4fa53a"):
    def f(v):
        a = math.atan2(v.y, v.x); notch = max(0, 1 - abs(a + 1.0) / .32); return Vector((v.x * (1 - .6 * notch), v.y * (1 - .6 * notch), v.z))
    ball((0, 0, 0), (1, 1, .14), h, f=f); ball((0, 0, .06), (.78, .78, .12), "#6cc04e" if h != "#8a9b5a" else "#a9b870", f=f)


def wheel(x, z, r, y=-.5): ball((x, y, z), (r, .12, r), INK); ball((x, y - .1, z), (r * .42, .08, r * .42), SUN)
def loco():
    box((-.8, 0, 1.15), (1.15, 1.0, 1.3), "#d9472c"); box((-.8, 0, 1.9), (1.4, 1.2, .2), INK, bev=.08); box((-.8, -.5, 1.35), (.7, .1, .55), "#c4ece6", bev=.05)
    tube([(0, 0, .95), (1.05, 0, .95)], .5, CORAL); ball((1.5, 0, .95), (.13, .3, .3), SUN); cone((.85, 0, 1.6), .16, .26, .5, INK); box((.1, 0, .42), (2.9, .9, .16), INK, bev=.06)
    wheel(-.95, .4, .4); wheel(.2, .3, .3); wheel(1.0, .3, .3)
def wagon(h): box((0, 0, .92), (1.62, 1.0, 1.3), h, bev=.2); box((0, 0, .32), (1.7, .8, .14), INK, bev=.05); wheel(-.45, .26, .27); wheel(.45, .26, .27)


def balloon(h, p=(0, 0, 0), s=1, string=True):
    with Group(p, s):
        ball((0, 0, 0), 1, h, f=lambda v: Vector((v.x * (1 + .1 * v.z), v.y * (1 + .1 * v.z), v.z * 1.15)), rough=.32, bump=.08); cone((0, 0, -1.22), .2, .05, .2, h, bev=.04)
        if string: tube([(0, 0, -1.3), (.1, 0, -1.6), (-.08, 0, -1.9), (.03, 0, -2.2)], .03, MILK, bump=0)


def cater_head(p=(0, 0, 0), s=1):
    with Group(p, s):
        ball((0, 0, 0), .95, "#6dbe4b")
        for k in (-1, 1): tube([(k * .3, 0, .8), (k * .4, 0, 1.15), (k * .52, 0, 1.35)], .06, "#2f8f5b"); ball((k * .52, 0, 1.38), .14, CORAL); eye((k * .36, -.8, .16), .25); ball((k * .66, -.68, -.18), (.14, .08, .1), "#ff8f7a")
        tube([(-.3, -.88, -.2), (-.12, -.92, -.36), (.12, -.92, -.36), (.3, -.88, -.2)], .05, INK, bump=0)


def rocket(p=(0, 0, 0), s=1, porthole=True):
    with Group(p, s):
        body = lambda v: Vector((v.x * (.62 + .1 * math.cos(v.z * 2)), v.y * .5, v.z)); r = lambda z: math.sqrt(max(0, 1 - max(0, z) ** 2.6)) * (1 if z > -.7 else 1 - (-.7 - z) * .5)
        ball((0, 0, 1.75), (1.15, 1.0, 1.75), "#fff4e2", f=lambda v: Vector((math.copysign(1, v.x) * abs(v.x) / max(.05, math.sqrt(max(0, 1 - v.z ** 2))) * r(v.z) * .8 if abs(v.z) < .995 else 0, v.y / max(.05, math.sqrt(max(0, 1 - v.z ** 2))) * r(v.z) * .8 if abs(v.z) < .995 else 0, v.z)))
        ball((0, 0, 3.02), (.63, .57, .62), CORAL, f=lambda v: Vector((v.x, v.y, v.z)) if v.z > 0 else Vector((v.x * 1.0, v.y, v.z * .1)))
        for k in (-1, 1): ball((k * 1.05, .1, .55), (.36, .16, .75), "#d9472c", (0, k * .35, 0))
        cone((0, 0, -.02), .5, .66, .22, INK)
        if porthole: ring((0, -.86, 2.0), .3, .08, SUN, (math.pi / 2, 0, 0)); ball((0, -.8, 2.0), (.3, .1, .3), SEA, rough=.25)
def flame(): ball((0, 0, 0), (.6, .4, 1), SUN, f=lambda v: Vector((v.x * (1 + .5 * v.z), v.y * (1 + .5 * v.z), v.z))); ball((0, -.25, .2), (.34, .25, .65), CORAL, f=lambda v: Vector((v.x * (1 + .5 * v.z), v.y * (1 + .5 * v.z), v.z)))


def pod():
    ball((0, 0, 0), 1, "#6dbe4b", f=lambda v: Vector((v.x * .82 * (1 - .25 * v.z), v.y * .82 * (1 - .25 * v.z), v.z * 1.15 + .14 * max(0, v.z) ** 6)))
    for a in (-1.0, 0, 1.0): tube([(math.sin(a) * .84 * math.sqrt(1 - z * z) * (1 - .25 * z), -math.cos(a) * .84 * math.sqrt(1 - z * z) * (1 - .25 * z), z * 1.15) for z in (-.9, -.6, -.2, .2, .6, .92)], .04, "#4a9c34")
    tube([(0, 0, 1.2), (.03, 0, 1.45), (.2, 0, 1.6)], .07, "#2f8f5b")


def plant(n):
    cone((0, 0, .45), .5, .68, .8, "#d9713c"); cone((0, 0, .88), .78, .8, .26, "#ff8f55"); top = [1.45, 1.8, 2.0][n]; tube([(0, 0, .9), (0, 0, top)], .07, "#2f8f5b")
    leaf((0, 0, 1.3), (.36, .24, .3), "#63b548", (0, -.55, math.pi)); leaf((0, 0, 1.3 if n else 1.4), (.36, .24, .3), "#8fd45a", (0, -.55, 0))
    if n: leaf((0, 0, 1.7), (.3, .2, .3), "#8fd45a", (0, -.6, 0)); leaf((0, 0, 1.65), (.3, .2, .3), "#63b548", (0, -.6, math.pi))
    if n > 1: bloom((0, -.05, 2.25), 1.5)


def block(p, h, t, turn=0, s=1):
    with Group(p, s, (0, 0, turn)): box((0, 0, .46), (.92, .92, .92), h, bev=.14); text(t, (0, -.47, .46), .8, MILK)


def cloud():
    for x, z, r in ((-.95, 0, .5), (-.35, .28, .68), (.4, .2, .62), (1.0, -.02, .48), (0, -.1, .6)): ball((x, 0, z), (r, r * .8, r), "#fffdf8", f=lambda v: Vector((v.x, v.y, max(v.z, -.75))))
def sun():
    ball((0, 0, 0), .8, SUN)
    for i in range(12): a = i * math.tau / 12; ball((math.cos(a) * 1.02, 0, math.sin(a) * 1.02), (.2, .16, .13), "#ffa62e", (0, -a, 0))
def crate(): 
    for z in (.2, .55, .9): box((0, -.5, z), (2.6, .14, .3), "#d99a56", bev=.05)


# ---------- the four islands on the map ----------
GROUND = {"beach": ("#f6d08c", "#8ccf62", "#c98a55"), "forest": ("#e9cf8e", "#58ab4c", "#a8733f"), "hills": ("#f3c79a", "#dd8f72", "#a85a5f"), "meadow": ("#f0dc9a", "#a3d95f", "#c98a55")}
SLOT = [(-1.8, -1.45), (1.85, -.1), (-1.6, 2.1)]             # where the three games stand
STAND = [(.35, -3.2), (.1, -1.7), (.1, .35)]            # where Pip stops beside each
TOP = .33
ABOVE = {"beach": 2.9, "forest": 3.0, "hills": 2.1, "meadow": 2.35}   # the name of the third game floats this high, clear of the first


def island(k):
    sand, grass, cliff = GROUND[k]
    ball((0, .3, -1.25), (3.7, 4.2, 1.0), cliff); ball((0, .2, -.62), (4.0, 4.6, .75), sand); ball((.1, .7, -.42), (3.35, 3.7, .75), grass); ball((0, .2, -.72), (4.4, 5.0, .42), "#e9fbf6", bump=.4)
    for x, y in ((.1, -3.0), (-.1, -2.5), (.35, -1.75), (.6, -.95), (.55, -.1), (.3, .75), (-.2, 1.5)): ball((x, y, TOP if y > -1.9 else .14 if y > -2.8 else .07), (.22, .17, .09), "#fff0cf")
    (ax, ay), (bx, by), (cx, cy) = SLOT; z = TOP - .06
    if k == "beach":
        ball((ax, ay, .13), (1.35, 1.0, .12), "#f6d08c"); ball((ax, ay, .18), (1.15, .82, .12), "#35b0bb", rough=.25, bump=.5)
        fish((ax - .4, ay - .15, .4), CORAL, "#e0533a", .3); fish((ax + .4, ay - .3, .4), SUN, "#e79a1a", -.2); fish((ax + .1, ay + .38, .4), BERRY, "#8f2458", .1)
        round_tree((bx, by, z), .95); fruit((bx - .75, by - .9, .42), .18); fruit((bx + .4, by - 1.1, .4), .18)
        for x, h, t, a in ((-.5, CORAL, "1", .12), (.5, SEA, "2", -.1)): block((cx + x, cy, z), h, t, a)
        frog((cx, cy, z + .9), .72); palm((2.3, 2.6, .1), 2.4, -.4); palm((-3.0, .75, 0), 1.7, -.3)
    if k == "forest":
        with Group((ax, ay, z)):
            ball((0, 0, .5), (.72, .7, .55), BERRY); ring((0, 0, .95), .48, .12, "#8f2358"); ball((0, 0, .93), (.46, .46, .06), "#f7a3c6")
            for x, y, q, r, t in ((-.48, 0, 1.5, .38, "s"), (.25, .1, 1.75, .45, "a"), (.72, -.1, 1.15, .3, "t")): ball((x, y, q), r, "#a9e3ea", rough=.25, bump=.05); text(t, (x, y - r * .92, q + r * .5), r * 1.5, INK, (math.pi / 2 - .5, 0, 0))
        with Group((bx, by - .15, z), .62): box((0, .1, .04), (4.0, 1.0, .1), "#8a5a33"); 
        with Group((bx + .62, by - .15, z + .05), .62): loco()
        with Group((bx - .92, by - .15, z + .05), .62): wagon(SEA); text("?", (0, -.52, .95), 1.0, MILK)
        for x, h, t, a in ((-.5, CORAL, "c", .12), (.5, SEA, "t", -.1)): block((cx + x, cy, z), h, t, a)
        block((cx, cy, z + .92), "#5fae3e", "a", .05)
        for x, y, s in ((1.0, 2.6, 1.05), (1.9, 2.2, .9), (2.6, 1.3, .8), (.2, 3.4, 1.0), (-2.9, .75, .7), (-2.7, 2.6, .8)): (pine if x > 1.5 or x < -2.8 else lambda p, s: round_tree(p, s * .8, False, "#4a9f4e"))((x, y, z - .05), s)
    if k == "hills":
        for x, y, h in ((-.75, 0, CORAL), (.02, -.25, CORAL), (.78, .05, "#2f7fe0")): mushroom((ax + x, ay + y, z - .05), .72, h)
        for x, a, h in ((-.42, .16, BERRY), (.48, -.14, MILK)): box((bx + x, by, z + .72), (.95, .14, 1.4), h, (-.12, a, 0), .1)
        slab(STAR, (bx + .48, by - .18, z + .75), .32, SUN, turn=(math.pi / 2 - .12, 0, 0)); ring((bx - .42, by - .14, z + .74), .24, .06, "#f7a3c6", (math.pi / 2 - .12, 0, 0))
        for i, h in enumerate(("#ff8412", "#8a45d6", "#ff8412", "#8a45d6")): ball((cx - .95 + i * .42, cy, z + .35 + (i % 2) * .1), .33, h)
        cater_head((cx + .85, cy - .1, z + .55), .52); mountain((1.7, 3.0, z - .3), 1.05, "#c9796c"); mountain((.3, 3.7, z - .5), .85, "#d98d78"); flower((-2.9, .4, .1), .7, SUN); flower((2.9, 1.2, .1), .7, MILK)
    if k == "meadow":
        for x, q, h in ((-.6, 1.3, PAINT["blue"]), (.3, 1.35, SUN), (-.15, 1.75, PAINT["red"])): balloon(h, (ax + x, ay, z + q), .36, False); tube([(ax + x, ay, z + q - .45), (ax - .15, ay - .02, z + .4)], .022, MILK, bump=0)
        box((ax - .15, ay, z + .25), (.6, .5, .45), "#d99a56"); rocket((bx, by, z + .12), .72)
        ball((cx, cy, z + .2), (.4, .35, .4), "#a86c3c"); box((cx, cy, z + .6), (2.4, .5, .16), BERRY, (0, .16, 0), .06)
        for x, q in ((-.95, .95), (-.55, .9), (-.75, 1.25), (.95, .7)): ball((cx + x, cy, z + q), .2, SUN)
        for i, h in enumerate((CORAL, SUN, "#5fb85f", "#6aa8ea")): ring((1.5, 3.4, z - .2), 1.75 - i * .24, .13, h, (math.pi / 2, 0, 0))
        for x, y, h in ((-2.9, .35, "#f58ab5"), (2.9, 1.3, CORAL), (2.4, -1.7, MILK), (-.6, .6, "#a88be8"), (1.5, 1.6, MILK), (2.1, 1.9, "#f58ab5"), (-3.0, 1.5, SUN)): flower((x, y, z - .15), .62, h)


# ---------- the scenery behind the games ----------
def scenery(k, tall):
    sand, grass, cliff = GROUND[k]; e = 2.3 if tall else 6.2
    if k == "beach":
        box((0, 9, -.9), (60, 14, 1), "#35b0bb", bev=.05); ball((0, -1, -5.6), (22, 9, 6.4), "#f6d08c"); ball((0, 3.6, -1.6), (22, 5, 1.3), "#f4faf0"); palm((e + .3, 1.6, .6), 3.6, -.7); palm((-e - .2, .9, .6), 2.9, .6)
        for x, y in ((-e * .7, -2.6), (e * .75, -2.9)): slab(STAR, (x, y, .74), .3, CORAL, turn=(.2, 0, .4))
    if k == "forest":
        ball((0, 6, -6), (24, 7, 7.6), "#8fd07c"); ball((0, -1, -5.6), (22, 9, 6.4), grass)
        for i in range(11): (pine if i % 3 else lambda p, s: round_tree(p, s, False))(((i - 5) * (.95 if tall else 1.7), 4.4 + (i % 2) * 1.2, .7), 1.0 + (i % 3) * .16)
        round_tree((e + .5, .8, .5), 1.35, False); round_tree((-e - .4, .5, .5), 1.2, False); mushroom((e * .75, -2.3, .7), .6, CORAL); mushroom((-e * .8, -2.6, .7), .5, SUN)
    if k == "hills":
        for x, y, s, h in ((-1.6 if tall else -5, 9, 1.9, "#e0a08a"), (1.6 if tall else 4.4, 9, 2.2, "#d98d78"), (0, 11, 1.8, "#e8b09a")): mountain((x, y, 0), s, h)
        ball((0, 6, -6), (24, 7, 7.2), "#d98d78"); ball((0, -1, -5.6), (22, 9, 6.4), "#c9796c"); mushroom((e, -.4, .7), 1.0, CORAL); mushroom((-e, -.8, .7), .85, "#2f7fe0"); flower((-e * .72, -2.2, .7), .8, SUN); flower((e * .7, -2.4, .7), .7, MILK)
    if k == "meadow":
        for i, h in enumerate((CORAL, SUN, "#5fb85f", "#6aa8ea")): ring((0, 9, .6), (3.4 if tall else 6.4) - i * .42, .23, h, (math.pi / 2, 0, 0))
        ball((0, 6, -6), (24, 7, 7.3), "#b5e07a"); ball((0, -1, -5.6), (22, 9, 6.4), "#8fcf55")
        for i in range(13): x = (i - 6) * e / 5.4; flower((x, [-2.6, -.4, 1.4][i % 3] if abs(x) > e * .5 else 2.0, .74), .8 + (i % 2) * .2, [CORAL, "#f58ab5", MILK, "#a88be8", SUN][i % 5])


def room():
    box((0, 2, 2), (14, .3, 9), "#8fd3d1", bev=.02); box((0, 0, -.2), (14, 5, .4), "#dba26b", bev=.02); box((0, 1.8, .2), (14, .14, .4), "#fff4e2", bev=.05); ball((0, -.5, .02), (2.6, 1.5, .08), BERRY); ball((0, -.5, .06), (1.95, 1.1, .08), "#f58ab5")
    with Group((-2.0, 1.75, 3.0)): ball((0, 0, 0), (1.0, .1, 1.0), "#c4ece6"); ring((0, -.05, 0), 1.0, .13, MILK, (math.pi / 2, 0, 0)); box((0, -.08, 0), (.1, .1, 2.0), MILK, bev=.03); box((0, -.08, 0), (2.0, .1, .1), MILK, bev=.03)
    box((2.0, 1.72, 3.1), (1.7, .12, 1.3), MILK); slab(STAR, (2.0, 1.6, 3.1), .42, SUN); 
    with Group((2.5, .6, 0), .75): plant(2)


# ---------- photographs ----------
def lamp(loc, energy, size, col, look):
    l = bpy.data.lights.new("l", "AREA"); l.energy = energy; l.size = size; l.color = col; o = bpy.data.objects.new("l", l); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def camera(loc, look, w, h, lens=None, ortho=None):
    c = bpy.data.cameras.new("c"); o = bpy.data.objects.new("c", c); bpy.context.collection.objects.link(o); s = bpy.context.scene; s.camera = o; o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); s.render.resolution_x, s.render.resolution_y = w, h; c.sensor_fit = "VERTICAL"
    if ortho: c.type = "ORTHO"; c.ortho_scale = ortho
    else: c.lens = lens
    bpy.context.view_layer.update(); return o


def shoot(name, quality=86):
    s = bpy.context.scene; png = OUT / f"{name}.png"; s.render.filepath = str(png); bpy.ops.render.render(write_still=True)
    Image.open(png).save(OUT / f"{name}.webp", quality=quality, method=6); png.unlink()


def corners():
    d = bpy.context.evaluated_depsgraph_get()
    for o in bpy.context.scene.objects:
        if o.type in ("MESH", "CURVE", "FONT"):
            e = o.evaluated_get(d); m = e.to_mesh(); yield from (o.matrix_world @ v.co for v in m.vertices); e.to_mesh_clear()


def still(name, build, w, h, tilt=.17):
    """One object, framed to fill its picture."""
    reset(); build(); bpy.context.view_layer.update(); way = Vector((0, -math.cos(tilt), math.sin(tilt))); up = Vector((0, math.sin(tilt), math.cos(tilt)))
    pts = list(corners()); xs = [p.x for p in pts]; ys = [p @ up for p in pts]; mid = Vector((((min(xs) + max(xs)) / 2), 0, 0)) + up * ((min(ys) + max(ys)) / 2)
    tall = max(max(ys) - min(ys), (max(xs) - min(xs)) * h / w) * 1.05; camera(mid + way * 14, mid, w, h, ortho=tall); k = tall / 3
    lamp(mid + Vector((-4, -6, 6)) * k, 520 * k * k, 3 * k, (1, .93, .82), mid); lamp(mid + Vector((5, -4, 1.5)) * k, 130 * k * k, 5 * k, (.8, .9, 1), mid); shoot(name)


def pip_layer(name, build, mask=True):
    global hold
    reset(); hold = mask
    if mask: pip_body()
    hold = False; build(); camera((0, -11, 2.6), (0, 0, 1.72), 320, 400, ortho=3.62); lamp((-4, -6, 7), 620, 3, (1, .93, .82), (0, 0, 1)); lamp((5, -4, 3), 150, 5, (.8, .9, 1), (0, 0, 1)); shoot(name)


def shoot_island(k):
    reset(); island(k); cam = camera((0, -18, 12), (0, .25, .55), 960, 960, lens=55); lamp((-6, -7, 11), 1150, 4, (1, .93, .82), (0, 0, 1)); lamp((8, -5, 6), 350, 7, (.8, .9, 1), (0, 0, 1)); shoot("isle_" + k, 82)
    at = lambda p: [round(v, 1) for v in (lambda q: (q.x * 100, (1 - q.y) * 100))(world_to_camera_view(bpy.context.scene, cam, Vector(p)))]
    (OUT / f"spots-{k}.json").write_text(json.dumps([{"at": at((x, y, .9)), "label": at((x, y, ABOVE[k]) if i == 2 else (x + .15 * i, y - .95, .2)), "pip": at((*STAND[i], .1))} for i, (x, y) in enumerate(SLOT)]))


def shoot_scene(k, tall):
    reset(); bpy.context.scene.cycles.samples = 28; scenery(k, tall); w, h = (640, 1200) if tall else (1440, 900)
    camera((0, -13, 4.6), (0, 2, 3.7 if tall else 2.7), w, h, lens=26 if tall else 32); lamp((-7, -9, 13), 2300, 6, (1, .93, .82), (0, 0, 0)); lamp((9, -6, 7), 600, 9, (.8, .9, 1), (0, 0, 1)); shoot(f"bg_{k}_{'tall' if tall else 'wide'}", 76)


def shoot_room(): reset(); room(); camera((0, -11, 3.4), (0, 0, 2.1), 900, 760, lens=48); lamp((-4, -6, 7), 900, 4, (1, .93, .82), (0, 0, 1)); lamp((5, -4, 4), 250, 6, (.8, .9, 1), (0, 0, 1)); shoot("room", 78)


JOBS = {}
for c in PIP: JOBS["pip_body_" + c] = lambda c=c: pip_layer("pip_body_" + c, lambda: pip_body(c), False); JOBS["pip_arm_" + c] = lambda c=c: pip_layer("pip_arm_" + c, lambda: pip_arm(c), False)
for n, f in {"eyes": pip_eyes, "smile": pip_smile, "mouth": pip_mouth, "h1": h1, "h2": h2, "h3": h3, "h4": h4, "h5": h5, "h6": h6, "f1": f1, "f2": f2, "f3": f3, "f4": f4}.items(): JOBS["pip_" + n] = lambda n=n, f=f: pip_layer("pip_" + n, f)
JOBS["pip_sprout"] = lambda: pip_layer("pip_sprout", pip_sprout, False); JOBS["pip_bloom"] = lambda: pip_layer("pip_bloom", bloom, False)
for i in range(12): JOBS[f"friend_{i}"] = lambda i=i: still(f"friend_{i}", lambda: friend(i), 260, 286)
for n, (f, w, h) in {"star": (star, 160, 160), "staroff": (lambda: star("#e6d8b8"), 120, 120), "apple": (fruit, 224, 224), "strawberry": (strawberry, 224, 224), "banana": (banana, 224, 224), "orange_ball": (lambda: fruit(h="#ff8a1f"), 120, 120), "lemon_ball": (lambda: fruit(h="#ffd02e"), 120, 120),
                     "frog": (frog, 240, 200), "loco": (loco, 340, 260), "caterpillar": (cater_head, 240, 280), "rocket": (lambda: rocket(porthole=False), 400, 620), "flame": (flame, 160, 260), "pod": (pod, 260, 330), "tree": (lambda: round_tree((0, 0, 0), 1, False), 440, 520), "cloud": (cloud, 300, 150),
                     "sun": (sun, 220, 220), "house_hat": (h1, 160, 110)}.items(): JOBS[n] = lambda n=n, f=f, w=w, h=h: still(n, f, w, h)
JOBS["lily"] = lambda: still("lily", lily, 220, 110, .5); JOBS["lily_start"] = lambda: still("lily_start", lambda: lily("#8a9b5a"), 220, 110, .5)
for i in range(3): JOBS[f"plant_{i}"] = lambda i=i: still(f"plant_{i}", lambda: plant(i), 200, 220)
for i, h in enumerate((SEA, BERRY, "#e8871e", "#7352c0", "#3f8a27")): JOBS[f"wagon_{i}"] = lambda i=i, h=h: still(f"wagon_{i}", lambda: wagon(h), 200, 190)
for c, h in PAINT.items():
    JOBS["balloon_" + c] = lambda c=c, h=h: still("balloon_" + c, lambda: balloon(h), 180, 300); JOBS["seg_" + c] = lambda c=c, h=h: still("seg_" + c, lambda: ball((0, 0, 0), 1, h), 170, 170)
    if c != "yellow":
        for s, pts in SHAPES.items(): JOBS[f"shape_{s}_{c}"] = lambda s=s, c=c, h=h, pts=pts: still(f"shape_{s}_{c}", lambda: (slab(pts, (0, 0, 0), 1, h), slab(ngon(4, .001), (0, 0, 1.12), 1, h, .001), slab(ngon(4, .001), (0, 0, -1.12), 1, h, .001)), 150, 150, 0)
for k in GROUND: JOBS["isle_" + k] = lambda k=k: shoot_island(k); JOBS[f"bg_{k}_wide"] = lambda k=k: shoot_scene(k, False); JOBS[f"bg_{k}_tall"] = lambda k=k: shoot_scene(k, True)
JOBS["room"] = shoot_room

if __name__ == "__main__":
    want = sys.argv[1:]
    for n, job in JOBS.items():
        if not want or any(n.startswith(w) for w in want): job(); print("made", n, flush=True)
    if not want: pack()

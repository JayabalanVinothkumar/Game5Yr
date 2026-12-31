#!/usr/bin/env python3
"""Models the 3D artwork for ../index.html and writes it into the page.

Pip, the outfits, the friends and the coloured game pieces are our own models, rendered with Blender's Python module
with real light, fur, fruit skin, metal and rubber. Everything ends up as small WebP pictures inside index.html,
so a phone only ever shows flat images.

  pip install bpy pillow              (needs Python 3.13)
  python tools/make_art.py            render every model, then write it into the page
  python tools/make_art.py pip_ star  only pictures whose name starts with these words
  python tools/make_art.py --pack     only write the pictures already made into the page

Pictures wait in $ART_OUT (default /tmp/pip-art); --pack puts everything found there into the page.
Light and surfaces come from Poly Haven (CC0) and are downloaded once to $ART_LIB. The scenery, the photo-like word
pictures and a few props are made by tools/make_photos.py.
"""
import base64, json, math, os, pathlib, random, re, sys, urllib.request

OUT = pathlib.Path(os.environ.get("ART_OUT", "/tmp/pip-art")); OUT.mkdir(parents=True, exist_ok=True)
LIB = pathlib.Path(os.environ.get("ART_LIB", "/tmp/pip-lib")); LIB.mkdir(parents=True, exist_ok=True)
PAGE = pathlib.Path(__file__).resolve().parent.parent / "index.html"
INK, MILK, CORAL, SUN, LEAF, SEA, BERRY = "#2a2340", "#fffaf0", "#ff6f4e", "#ffc23c", "#57b257", "#2ba6b0", "#c2387a"
PIP = {"c0": ("#ff8a0a", "#ffd08a", "#f26a08"), "c1": ("#4fbfc6", "#b3ecea", "#2e989f"), "c2": ("#f27ba8", "#ffcfe0", "#d9548a"),
       "c3": ("#9a7be0", "#d6c8fa", "#7a59c8"), "c4": ("#86c94a", "#d3f0a8", "#62a62c"), "c5": ("#ffd02e", "#fff3b0", "#e8ab12")}
PAINT = {"red": "#e8362f", "blue": "#2474e0", "green": "#36a83a", "yellow": "#ffd21f", "orange": "#ff8412", "purple": "#8a45d6"}


def pack():
    data = {p.stem: base64.b64encode(p.read_bytes()).decode() for p in sorted(OUT.glob("*.webp"))}
    words = {n[2:]: v for n, v in data.items() if n.startswith("w_")}; art = {n: v for n, v in data.items() if not n.startswith("w_")}
    html = PAGE.read_text()
    for name, value in (("pic-data", words), ("art-data", art), ("spot-data", json.loads((OUT / "spots.json").read_text()))):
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


def fetch(name, part, res="1k"):
    """A free (CC0) light or surface from Poly Haven."""
    to = LIB / f"{name}_{part}.{'hdr' if part == 'hdri' else 'jpg'}"
    if not to.exists():
        ask = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "asset-fetch/1.0"}), timeout=120).read()
        f = json.loads(ask("https://api.polyhaven.com/files/" + name)); to.write_bytes(ask((f["hdri"][res]["hdr"] if part == "hdri" else f[part][res]["jpg"])["url"]))
    return bpy.data.images.load(str(to), check_existing=True)


def reset():
    global group, hold
    bpy.ops.wm.read_factory_settings(use_empty=True); mats.clear(); group = None; hold = False; random.seed(4)
    s = bpy.context.scene; s.render.engine = "CYCLES"; s.cycles.samples = 72; s.cycles.use_denoising = True; s.cycles.max_bounces = 8
    s.view_settings.view_transform = "Khronos PBR Neutral"; s.render.film_transparent = True
    w = bpy.data.worlds.new("w"); s.world = w; w.use_nodes = True; n = w.node_tree
    bg = next(x for x in n.nodes if x.type == "BACKGROUND"); e = n.nodes.new("ShaderNodeTexEnvironment"); e.image = fetch("studio_small_08", "hdri"); n.links.new(e.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = .9


def rgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c] + [1]


# What a surface is made of. Models name one with made_of("fur"); anything else is smooth toy plastic.
KIND = "plastic"
class made_of:
    def __init__(self, kind): self.kind = kind
    def __enter__(self):
        global KIND
        self.old, KIND = KIND, self.kind
    def __exit__(self, *_):
        global KIND
        KIND = self.old


def material(h):
    k = (h, KIND)
    if k in mats: return mats[k]
    m = mats[k] = bpy.data.materials.new(f"{KIND} {h}"); m.use_nodes = True; n = m.node_tree; link = n.links.new
    b = next(x for x in n.nodes if x.type == "BSDF_PRINCIPLED"); put = lambda **kw: [b.inputs[a.replace("_", " ")].__setattr__("default_value", v) for a, v in kw.items()]
    new = lambda kind, **kw: (lambda x: ([x.inputs[a].__setattr__("default_value", v) for a, v in kw.items()], x)[1])(n.nodes.new("ShaderNode" + kind))
    here = new("TexCoord").outputs["Object"]; put(Base_Color=rgb(h), Roughness=.3)
    def bump(height, strength, distance=.02): u = new("Bump", Strength=strength, Distance=distance); link(height, u.inputs["Height"]); link(u.outputs[0], b.inputs["Normal"])
    def mottled(dark, scale=2.2, lo=.35, hi=.68):
        a = new("TexNoise", Scale=scale, Detail=8); r = new("ValToRGB"); link(here, a.inputs["Vector"]); link(a.outputs[0], r.inputs[0]); c = r.color_ramp.elements
        c[0].position, c[1].position = lo, hi; c[1].color = rgb(h); c[0].color = [x * dark for x in rgb(h)[:3]] + [1]; link(r.outputs[0], b.inputs["Base Color"])
    if KIND == "plastic": put(Roughness=.22, Coat_Weight=.5, Coat_Roughness=.08); a = new("TexNoise", Scale=9); link(here, a.inputs["Vector"]); bump(a.outputs[0], .04)
    if KIND == "skin":   # orange peel
        mottled(.8); put(Roughness=.4, Subsurface_Weight=.3, Subsurface_Radius=(.3, .12, .04), Coat_Weight=.18, Coat_Roughness=.25); v = new("TexVoronoi", Scale=58); v.feature = "SMOOTH_F1"; link(here, v.inputs["Vector"]); bump(v.outputs[0], .35)
    if KIND == "leaf": mottled(.5, 5); put(Roughness=.35, Subsurface_Weight=.25, Subsurface_Radius=(.05, .15, .03), Coat_Weight=.25); w = new("TexWave", Scale=3.2, Distortion=1.5); w.bands_direction = "DIAGONAL"; link(here, w.inputs["Vector"]); bump(w.outputs[1], .22)
    if KIND == "metal": put(Metallic=1, Roughness=.34); a = new("TexNoise", Scale=30); link(here, a.inputs["Vector"]); bump(a.outputs[0], .05)
    if KIND == "enamel": put(Metallic=.25, Roughness=.28, Coat_Weight=1, Coat_Roughness=.04); a = new("TexNoise", Scale=60); link(here, a.inputs["Vector"]); bump(a.outputs[0], .03)
    if KIND == "rubber": put(Roughness=.12, Subsurface_Weight=.5, Subsurface_Radius=(.5, .4, .4), Coat_Weight=1, Coat_Roughness=.03, Transmission_Weight=.12)
    if KIND == "wet": put(Roughness=.05, Coat_Weight=1, Coat_Roughness=.01)
    if KIND == "gum": mottled(.8, 3); put(Roughness=.3, Subsurface_Weight=.4, Coat_Weight=.4)
    if KIND in ("cloth", "straw", "velvet", "knit"):
        put(Roughness=.9, Sheen_Weight=.7 if KIND != "straw" else 0, Sheen_Roughness=.4); mottled(.7 if KIND == "straw" else .82, 6)
        a, c = (new("TexWave", Scale={"cloth": 22, "straw": 9, "velvet": 40, "knit": 7}[KIND], Distortion={"straw": 1.0, "knit": 2.2}.get(KIND, .4)) for _ in "ab"); a.bands_direction = "Z"; c.bands_direction = "DIAGONAL"; x = new("Math"); x.operation = "MAXIMUM"
        for q, i in ((a, 0), (c, 1)): link(here, q.inputs["Vector"]); link(q.outputs[1], x.inputs[i])
        bump(x.outputs[0], {"cloth": .25, "straw": .8, "velvet": .12, "knit": .9}[KIND], .03)
    if KIND == "eye":   # clear front over a brown iris, as in a real eye. The model is a unit ball looking towards -y
        s = new("SeparateXYZ"); f = new("Math"); f.operation = "MULTIPLY"; f.inputs[1].default_value = -1; r = new("ValToRGB"); link(here, s.inputs[0]); link(s.outputs[1], f.inputs[0]); link(f.outputs[0], r.inputs[0]); e = r.color_ramp.elements
        e[0].position, e[0].color = .70, rgb("#f6f1ea"); e[1].position, e[1].color = .725, rgb("#1d1208")
        for q, c in ((.76, h), (.86, "#d9964a"), (.895, "#3a1c08"), (.905, "#050404")): e.new(q).color = rgb(c)
        link(r.outputs[0], b.inputs["Base Color"]); put(Roughness=.06, Coat_Weight=1, Coat_Roughness=.01)
    return m


def add_fur(o, h, length=.12, count=2200):
    o.modifiers.new("fur", "PARTICLE_SYSTEM"); p = o.particle_systems[-1].settings; p.type = "HAIR"; p.count = count; p.hair_length = length; p.child_type = "INTERPOLATED"; p.child_percent = 1; p.rendered_child_count = 22
    p.roughness_1 = .03; p.roughness_endpoint = .05; p.root_radius = .5; p.tip_radius = .05; p.radius_scale = .012; p.clump_factor = .35
    m = bpy.data.materials.new("hair"); m.use_nodes = True; n = m.node_tree; n.nodes.clear(); q = n.nodes.new("ShaderNodeBsdfHairPrincipled"); out = n.nodes.new("ShaderNodeOutputMaterial"); n.links.new(q.outputs[0], out.inputs[0])
    q.parametrization = "COLOR"; q.inputs["Color"].default_value = rgb(h); q.inputs["Roughness"].default_value = .35; q.inputs["Random Roughness"].default_value = .3; o.data.materials.append(m); p.material = len(o.data.materials)


def finish(o, h, *_a, **_k):
    o.data.materials.append(material(h)); o.is_holdout = hold
    if group: o.parent = group
    if KIND == "fur" and not hold and o.type == "MESH": add_fur(o, h, *FUR)
    return o


FUR = (.12, 2200)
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
    o.scale = (s, s, s) if isinstance(s, (int, float)) else s; bpy.ops.object.shade_smooth(); return finish(o, h)


def tube(pts, w, h, taper=None, bump=.25):
    c = bpy.data.curves.new("t", "CURVE"); c.dimensions = "3D"; c.bevel_depth = w; c.bevel_resolution = 8; c.use_fill_caps = True
    s = c.splines.new("NURBS"); s.points.add(len(pts) - 1); s.order_u = min(4, len(pts)); s.use_endpoint_u = True
    for i, p in enumerate(pts): s.points[i].co = (*p, 1); s.points[i].radius = taper[i] if taper else 1
    o = bpy.data.objects.new("t", c); bpy.context.collection.objects.link(o); finish(o, h)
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
    return finish(o, h)


def puffy(points, h):
    """A flat outline blown up into a smooth cushion, thickest in its middle."""
    import numpy as np
    o = slab(points, (0, 0, 0), 1, h, .5, bev=.02); m = o.modifiers.new("r", "REMESH"); m.mode = "VOXEL"; m.voxel_size = .022; m.use_smooth_shade = True
    bpy.context.view_layer.update(); me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data = me
    v = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", v); v = v.reshape(-1, 3); a = np.array(points, float); b = np.roll(a, -1, 0); d = np.full(len(v), 9.)
    for p, q in zip(a, b): e = q - p; k = np.clip(((v[:, :2] - p) @ e) / (e @ e), 0, 1); d = np.minimum(d, np.hypot(*(v[:, :2] - p - k[:, None] * e).T))
    v[:, 2] *= .3 + .9 * np.sqrt(1 - (1 - np.clip(d / .5, 0, 1)) ** 2); me.vertices.foreach_set("co", v.ravel()); me.update()
    s = o.modifiers.new("s", "SMOOTH"); s.iterations = 8
    return o


def text(t, p, size, h, turn=(math.pi / 2, 0, 0)):
    c = bpy.data.curves.new("x", "FONT"); c.body = t; c.size = size; c.extrude = .03; c.bevel_depth = .03; c.align_x = "CENTER"; c.align_y = "CENTER"
    o = bpy.data.objects.new("x", c); bpy.context.collection.objects.link(o); o.location = p; o.rotation_euler = turn; return finish(o, h)


def leaf(p, s, h, turn): return ball(p, s, h, turn, lambda v: Vector((v.x + 1, v.y * (1 - .55 * max(v.x, 0) ** 2), v.z * .22 + .1 * v.x ** 2)))
def dot_eye(p, r):
    with made_of("wet"): ball(p, r, "#0c0a0a")


def eye(p, r, turn=0, iris="#6e3c12"):
    with made_of("eye"), Group(p, r, (0, 0, turn)): ball((0, 0, 0), 1, iris)


def grin(pts, w=.03):
    with made_of("wet"): tube(pts, w, "#2a0d0c", [.5, 1.1, 1.1, .5] if len(pts) == 4 else None)


# ---------- Pip, in layers so the page can move the arms, mouth, eyes and sprout ----------
def rad(z): return .92 * math.sqrt(max(0, 1 - z * z)) * (1 - .27 * z)
def on(a, z, push=0): r = rad(z) + push; return (math.sin(a) * r, -math.cos(a) * r, z * 1.2 + 1.42)


def pip_body(c="c0"):
    a, b, d = PIP[c]
    with made_of("skin"):
        ball((0, 0, 1.42), 1, a, f=lambda v: Vector((v.x * .92 * (1 - .27 * v.z), v.y * .92 * (1 - .27 * v.z), v.z * 1.2)))
        if hold: return
        for s in (-1, 1): ball((s * .42, -.12, .16), (.34, .42, .18), d)


def pip_arm(c="c0"):
    with made_of("skin"): tube([(.72, 0, 1.45), (1.0, -.08, 1.28), (1.24, -.12, .92)], .15, PIP[c][2], [1.1, .95, 1.05]); [ball((1.24 + x, -.16, .84 + z), .075, PIP[c][2]) for x, z in ((-.09, -.02), (.01, -.07), (.1, -.03))]


def pip_eyes():
    for s in (-1, 1): x, y, z = on(s * .40, .3, -.13); eye((x, y, z), .27, s * .1)


def pip_smile(): grin([on(-.27, .01), on(-.15, -.13, .0), on(.15, -.13, .0), on(.27, .01)])
def pip_mouth():
    x, y, z = on(0, -.1, -.06)
    with made_of("wet"): ball((x, y, z), (.2, .1, .2), "#4a1016"); ball((x, y - .05, z - .09), (.13, .07, .08), "#d9606a")
def pip_sprout():
    with made_of("leaf"): tube([(0, 0, 2.5), (-.03, 0, 2.8), (.03, 0, 3.0)], .05, "#5d8f34"); leaf((.02, 0, 2.95), (.33, .23, .3), "#6fb52e", (0, -.4, 0)); leaf((.02, 0, 2.92), (.3, .21, .3), "#4f9a28", (0, -.35, math.pi))


def bloom(p=(0, -.1, 3.05), s=1):
    x, y, z = p
    with made_of("gum"):
        for i in range(9): a = i * math.tau / 9; ball((x + math.cos(a) * .22 * s, y + (i % 2) * .02, z + math.sin(a) * .22 * s), (.17 * s, .03 * s, .08 * s), "#ff86b6", (0, -a, 0))
        for i in range(26): q = .1 * math.sqrt(i / 26) * s; a = i * 2.4; ball((x + math.cos(a) * q, y - .05 * s, z + math.sin(a) * q), .024 * s, "#f5b31a")


HEAD = 2.18   # where a hat sits
def h1():
    with made_of("straw"): ball((0, 0, HEAD), (1.12, 1.0, .07), "#e8c274"); ball((0, 0, HEAD + .1), (.6, .6, .55), "#edca80", f=lambda v: Vector((v.x, v.y, max(v.z, -.1))))
    with made_of("cloth"): ring((0, 0, HEAD + .12), .585, .07, BERRY)
def h2():
    with made_of("metal"):
        cone((0, 0, HEAD + .12), .62, .7, .3, "#ffc34d", bev=.05); ring((0, 0, HEAD), .63, .05, "#ffc34d"); ring((0, 0, HEAD + .26), .7, .04, "#ffc34d")
        for i in range(7): a = i * math.tau / 7 - math.pi / 2; cone((math.cos(a) * .62, math.sin(a) * .62, HEAD + .42), .2, .02, .42, "#ffc34d", bev=.02)
    with made_of("wet"):
        for i in range(7): a = i * math.tau / 7 - math.pi / 2; ball((math.cos(a) * .62, math.sin(a) * .62, HEAD + .66), .07, ["#c01848", "#1470b8"][i % 2]); b = a + math.pi / 7; ball((math.cos(b) * .68, math.sin(b) * .68, HEAD + .13), (.08, .08, .08), ["#18a05a", "#c01848"][i % 2])
def h3():
    with made_of("velvet"): ball((0, 0, HEAD), (1.0, .95, .08), "#3d2f9a"); cone((0, 0, HEAD + .55), .62, .03, 1.15, "#4636ad")
    with made_of("metal"): slab(STAR, (0, -.5, HEAD + .42), .2, "#ffc34d", turn=(math.pi / 2 - .4, 0, 0)); ring((0, 0, HEAD + .1), .59, .05, "#ffc34d")
def h4():
    with made_of("cloth"): ball((0, 0, HEAD), (.68, .7, .52), "#1b8fa0", f=lambda v: Vector((v.x, v.y, max(v.z, -.1)))); ball((0, -.72, HEAD + .02), (.5, .46, .05), "#e8452a", (.12, 0, 0)); ball((0, 0, HEAD + .52), .07, "#e8452a")
def h5():
    with made_of("metal"): tube([(-.83, 0, 1.75), (-.8, 0, 2.5), (0, 0, 2.95), (.8, 0, 2.5), (.83, 0, 1.75)], .05, "#9aa3ad")
    with made_of("plastic"): tube([(-.45, 0, 2.62), (0, 0, 2.82), (.45, 0, 2.62)], .1, "#20222a"); [ball((s * .86, -.04, 1.72), (.12, .28, .28), "#e8452a") for s in (-1, 1)]
    with made_of("velvet"): [ball((s * .78, -.08, 1.72), (.12, .26, .26), "#20222a") for s in (-1, 1)]
def bow(p, s, h, dark):
    x, y, z = p
    with made_of("rubber"):
        for k in (-1, 1): ball((x + k * .3 * s, y, z), (.3 * s, .13 * s, .24 * s), h, (0, k * .15, 0), lambda v, k=k: Vector((v.x, v.y * (.6 + .4 * abs(v.x)), v.z * (.35 + .65 * min(1, max(0, .5 + .5 * v.x * k)) ** .7))))
        ball((x, y - .06 * s, z), (.09 * s, .1 * s, .12 * s), dark)
def h6(): bow((0, -.52, HEAD + .3), 1.15, "#c21f62", "#96154a")
def f1():
    with made_of("metal"):
        for s in (-1, 1): x, y, z = on(s * .4, .3, .16); ring((x, y, z), .3, .032, "#c98a3a", (math.pi / 2, 0, s * .2))
        x, y, z = on(0, .32, .2); tube([(-.08, y, z), (0, y - .02, z + .04), (.08, y, z)], .03, "#c98a3a")
def f2():
    for s in (-1, 1):
        x, y, z = on(s * .4, .3, .18)
        with made_of("plastic"): slab(STAR, (x, y, z), .4, "#e8362a", thick=.2, turn=(math.pi / 2, 0, s * .2))
        with made_of("wet"): slab(STAR, (x, y - .05, z), .27, "#120f16", thick=.2, turn=(math.pi / 2, 0, s * .2))
def f3():
    r = rad(-.27) + .02
    with made_of("knit"): ring((0, 0, 1.42 - .27 * 1.2), r, .13, "#b8255c"); box((.42, -r - .02, .82), (.26, .12, .5), "#b8255c", (0, -.2, 0), .05)
def f4(): bow((0, -rad(-.38) - .06, .95), .85, "#157f8c", "#0d5a64")


# ---------- things ----------
STAR = [(math.cos(math.pi / 2 + i * math.pi / 5) * r, math.sin(math.pi / 2 + i * math.pi / 5) * r) for i in range(10) for r in [1 if i % 2 == 0 else .56]]
def ngon(n, r=1, t=90, ry=None): return [(math.cos(math.radians(t + i * 360 / n)) * r, math.sin(math.radians(t + i * 360 / n)) * (ry or r)) for i in range(n)]
HEART = [(16 * math.sin(t) ** 3 / 17, (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t) + 2) / 16) for t in [-i * math.tau / 56 for i in range(56)]]
SHAPES = {"circle": ngon(64, .92), "square": [(.84, .84), (-.84, .84), (-.84, -.84), (.84, -.84)], "triangle": [(0, .92), (-1, -.8), (1, -.8)], "star": STAR, "heart": HEART,
          "rectangle": [(1.08, .6), (-1.08, .6), (-1.08, -.6), (1.08, -.6)], "oval": ngon(64, 1.08, ry=.68), "diamond": [(0, 1.08), (-.72, 0), (0, -1.08), (.72, 0)], "pentagon": ngon(5), "hexagon": ngon(6, 1, 0)}


def star(h="#ffc02e"):
    with made_of("metal"): slab(STAR, (0, 0, 0), 1, h, thick=.4, bev=.17)


def wheel(x, z, r, y=-.5):
    with made_of("metal"): ball((x, y, z), (r, .1, r), "#2b2b30"); ring((x, y - .05, z), r * .92, r * .12, "#8c8f96", (math.pi / 2, 0, 0)); ball((x, y - .1, z), (r * .3, .06, r * .3), "#e0a63c")
def wagon(h):
    with made_of("enamel"): box((0, 0, .92), (1.62, 1.0, 1.3), h, bev=.1)
    with made_of("metal"):
        box((0, 0, .32), (1.7, .8, .14), "#2b2b30", bev=.04)
        box((0, 0, 1.6), (1.74, 1.1, .1), "#5a4630", bev=.04)
        for z in (.34, 1.46): box((0, -.5, z), (1.6, .05, .07), "#e0a63c", bev=.02)
        for x in (-.72, .72): [ball((x, -.51, z), .035, "#e0a63c") for z in (.5, .75, 1.0, 1.25)]
    wheel(-.45, .26, .27); wheel(.45, .26, .27)


def balloon(h):
    with made_of("rubber"): ball((0, 0, 0), 1, h, f=lambda v: Vector((v.x * (1 + .1 * v.z), v.y * (1 + .1 * v.z), v.z * 1.15))); cone((0, 0, -1.22), .2, .05, .2, h, bev=.04)
    with made_of("cloth"): tube([(0, 0, -1.3), (.1, 0, -1.6), (-.08, 0, -1.9), (.03, 0, -2.2)], .02, MILK)


def fuzzy(h):
    with made_of("fur"): ball((0, 0, 0), 1, h)


def block(h):
    """The face of a painted wooden toy block: the page puts letters and numbers on it."""
    with made_of("enamel"): box((0, 0, 0), (2, .8, 2), h, bev=.3)
def shape(points, h):
    with made_of("enamel"): puffy(points, h)
    with made_of("plastic"): [slab(ngon(4, .001), (0, 0, z), 1, h, .001) for z in (-1.12, 1.12)]


# ---------- photographs ----------
def lamp(loc, energy, size, col, look):
    l = bpy.data.lights.new("l", "AREA"); l.energy = energy; l.size = size; l.color = col; o = bpy.data.objects.new("l", l); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); return o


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
    f = lamp(mid + Vector((0, -9, .6)) * k, 260 * k * k, 6 * k, (1, 1, 1), mid); f.visible_glossy = name.startswith("star")   # soft fill, no milky reflection
    lamp(mid + Vector((-4, -6, 6)) * k, 360 * k * k, 3 * k, (1, .93, .82), mid); lamp(mid + Vector((4, 4, 5)) * k, 420 * k * k, 2 * k, (1, .95, .9), mid); shoot(name)


def pip_layer(name, build, mask=True):
    global hold
    reset(); hold = mask
    if mask: pip_body()
    hold = False; build(); camera((0, -11, 2.6), (0, 0, 1.72), 320, 400, ortho=3.62); lamp((-4, -5, 6), 430, 2, (1, .92, .8), (0, 0, 1)); lamp((4, 4, 5), 600, 2, (1, .95, .9), (0, 0, 1)); shoot(name)


JOBS = {}
for c in PIP: JOBS["pip_body_" + c] = lambda c=c: pip_layer("pip_body_" + c, lambda: pip_body(c), False); JOBS["pip_arm_" + c] = lambda c=c: pip_layer("pip_arm_" + c, lambda: pip_arm(c), False)
for n, f in {"eyes": pip_eyes, "smile": pip_smile, "mouth": pip_mouth, "h1": h1, "h2": h2, "h3": h3, "h4": h4, "h5": h5, "h6": h6, "f1": f1, "f2": f2, "f3": f3, "f4": f4}.items(): JOBS["pip_" + n] = lambda n=n, f=f: pip_layer("pip_" + n, f)
JOBS["pip_sprout"] = lambda: pip_layer("pip_sprout", pip_sprout, False); JOBS["pip_bloom"] = lambda: pip_layer("pip_bloom", bloom, False)
JOBS["star"] = lambda: still("star", star, 200, 200); JOBS["staroff"] = lambda: still("staroff", lambda: star("#a39b8e"), 120, 120); JOBS["house_hat"] = lambda: still("house_hat", h1, 200, 130)
for i, h in enumerate(("#128a9a", "#b01e60", "#e07a10", "#5f3fb8", "#2f8a22")): JOBS[f"wagon_{i}"] = lambda i=i, h=h: still(f"wagon_{i}", lambda: wagon(h), 240, 228)
for n, h in {"red": "#d83a22", "teal": "#0f8290", "pink": "#b31f62", "violet": "#5f3fb8", "green": "#2c9a2e", "cream": "#f7ecd4"}.items(): JOBS["tile_" + n] = lambda n=n, h=h: still("tile_" + n, lambda: block(h), 200, 200, 0)
for c, h in PAINT.items():
    JOBS["balloon_" + c] = lambda c=c, h=h: still("balloon_" + c, lambda: balloon(h), 180, 300); JOBS["seg_" + c] = lambda c=c, h=h: still("seg_" + c, lambda: fuzzy(h), 190, 190)
    if c != "yellow":
        for s, pts in SHAPES.items(): JOBS[f"shape_{s}_{c}"] = lambda s=s, c=c, h=h, pts=pts: still(f"shape_{s}_{c}", lambda: shape(pts, h), 150, 150, 0)

if __name__ == "__main__":
    want = sys.argv[1:]
    for n, job in JOBS.items():
        if not want or any(n.startswith(w) for w in want): job(); print("made", n, flush=True)
    if not want: pack()

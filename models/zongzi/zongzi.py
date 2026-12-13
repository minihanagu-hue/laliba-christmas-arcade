"""Low-poly leaf-wrapped rice bundle (12 x 4 x 2 cm), two leaf variants,
textured with procedurally painted leaf images (embedded in the GLB).

Usage: python zongzi.py OUTDIR
Run with the `bpy` module (pip install bpy).
"""
import bpy, bmesh, math, random, sys, os
import numpy as np
from mathutils import Vector

OUT = os.path.abspath(sys.argv[1])
TEX = os.path.join(OUT, "textures")
os.makedirs(TEX, exist_ok=True)

L, W, H = 0.12, 0.04, 0.02          # metres
TEX_U, TEX_V = 0.12, 0.06           # world size covered by one leaf texture tile

PALETTES = {
    # sRGB: dark, light, vein, highlight
    "green": dict(leaf=((0.07, 0.09, 0.045), (0.24, 0.27, 0.13), (0.30, 0.31, 0.16), (0.42, 0.42, 0.24)),
                  tie=((0.36, 0.17, 0.07), (0.66, 0.38, 0.18), (0.30, 0.14, 0.06), (0.78, 0.52, 0.30)),
                  rough=0.38, contrast=1.0),
    "tan":   dict(leaf=((0.66, 0.40, 0.19), (0.86, 0.60, 0.34), (0.62, 0.36, 0.16), (0.95, 0.76, 0.52)),
                  tie=((0.40, 0.21, 0.09), (0.66, 0.42, 0.22), (0.33, 0.17, 0.07), (0.80, 0.58, 0.36)),
                  rough=0.55, contrast=0.6),
}


# ---------------------------------------------------------------- textures
def noise1d(rng, n, cells):
    g = rng.random(cells + 1)
    return np.interp(np.linspace(0, cells, n), np.arange(cells + 1), g)


def noise2d(rng, w, h, cw, ch):
    g = rng.random((ch + 1, cw + 1))
    xs = np.linspace(0, cw, w)
    rows = np.array([np.interp(xs, np.arange(cw + 1), r) for r in g])
    ys = np.linspace(0, ch, h)
    return np.array([np.interp(ys, np.arange(ch + 1), rows[:, i]) for i in range(w)]).T


def leaf_pixels(seed, pal, w, h, vein_period, contrast=1.0):
    """Fibres run along U (image x). Returns (h, w, 3) sRGB floats."""
    rng = np.random.default_rng(seed)
    dark, light, vein, hi = (np.array(c) for c in pal)
    v = np.arange(h)[:, None].astype(float)
    u = np.arange(w)[None, :].astype(float)
    warp = (noise2d(rng, w, h, 6, 3) - 0.5) * 10        # fibres wander a little
    vv = v + warp
    # fine fibres (several octaves along v only)
    fib = np.zeros((h, w))
    for cells, amp in ((h // 2, 0.5), (h // 6, 0.3), (h // 20, 0.2)):
        line = noise1d(rng, h * 4, cells)
        idx = np.clip(vv * 4, 0, h * 4 - 1).astype(int)
        fib += line[idx] * amp
    # long streaks broken along u
    streak = noise2d(rng, w, h, 4, h // 8)
    # blotches (age / moisture)
    blot = noise2d(rng, w, h, 5, 3)
    t = np.clip(0.5 + contrast * (0.55 * fib - 0.35 + 0.35 * (streak - 0.5) + 0.4 * (blot - 0.5)), 0, 1)
    col = dark + (light - dark) * t[..., None]
    # parallel veins
    ph = np.mod(vv, vein_period) / vein_period
    vmask = np.exp(-((ph - 0.5) ** 2) / 0.0012)
    vs_ = 0.6 * contrast
    col = col * (1 - vs_ * vmask[..., None]) + vein * vs_ * vmask[..., None]
    # glossy highlight streaks
    hmask = np.clip((streak - 0.72) * 4, 0, 1) * (fib > 0.55)
    col = col * (1 - 0.5 * hmask[..., None]) + hi * 0.5 * hmask[..., None]
    # tiny speckle
    col *= (0.94 + 0.12 * rng.random((h, w)))[..., None]
    return np.clip(col, 0, 1)


def rice_pixels(seed, w, h):
    rng = np.random.default_rng(seed)
    base = np.array((0.10, 0.08, 0.06))
    grain = np.zeros((h, w))
    for _ in range(260):   # little elongated grains
        cx, cy = rng.random() * w, rng.random() * h
        a = rng.random() * math.pi
        yy, xx = np.mgrid[0:h, 0:w]
        dx, dy = xx - cx, yy - cy
        r = ((dx * math.cos(a) + dy * math.sin(a)) / 7) ** 2 + ((-dx * math.sin(a) + dy * math.cos(a)) / 3) ** 2
        grain = np.maximum(grain, np.exp(-r * 2) * rng.uniform(0.5, 1))
    col = base * (0.6 + 1.2 * grain[..., None])
    return np.clip(col, 0, 1)


def save_image(name, px, quality=88):
    h, w, _ = px.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.concatenate([px[::-1], np.ones((h, w, 1))], axis=2)   # Blender rows go bottom-up
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    path = os.path.join(TEX, name + ".jpg")
    img.filepath_raw = path
    img.file_format = "JPEG"
    bpy.context.scene.render.image_settings.quality = quality
    try:
        img.save(filepath=path, quality=quality)
    except TypeError:
        img.save()
    img.filepath = path
    return img


def textured_mat(name, img, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    return m


# ---------------------------------------------------------------- geometry helpers
def prof_point(theta, w, h, n=3.2, off=0.0):
    """Rounded-rectangle (superellipse) cross-section in YZ, bottom at z=0."""
    c, s = math.cos(theta), math.sin(theta)
    y = (w / 2) * math.copysign(abs(c) ** (2 / n), c)
    nb = n if s >= 0 else n * 1.6                       # flatter underside
    z = (h / 2) * math.copysign(abs(s) ** (2 / nb), s) + h / 2
    if off:
        ny, nz = y / (w / 2) ** 2, (z - h / 2) / (h / 2) ** 2
        k = math.hypot(ny, nz) or 1
        y, z = y + ny / k * off, z + nz / k * off
    return y, z


def mesh_obj(bm, name, mats, smooth):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = smooth if not isinstance(smooth, dict) else smooth.get(p.index, True)
    return ob


def box_uv(bm, uv, ox=0.0, oy=0.0):
    """Project by dominant normal; X always maps to U so fibres run lengthwise."""
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            p = lp.vert.co
            if abs(n.x) > max(abs(n.y), abs(n.z)):
                a, b = p.y, p.z
            elif abs(n.z) >= abs(n.y):
                a, b = p.x, p.y
            else:
                a, b = p.x, p.z
            lp[uv].uv = (a / TEX_U + ox, b / TEX_V + oy)


# ---------------------------------------------------------------- parts
NPROF = 26


def body(rng, mats):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    nseg = 8
    thetas = [2 * math.pi * j / NPROF - math.pi / 2 for j in range(NPROF)]
    base = [prof_point(t, W, H) for t in thetas]
    per = [0.0]
    for j in range(NPROF):
        a, b = base[j], base[(j + 1) % NPROF]
        per.append(per[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    rings = []
    for i in range(nseg + 1):
        t = i / nseg
        x = -L / 2 + t * L
        e = (abs(t - 0.5) * 2) ** 5
        sy, sz = 1 - 0.14 * e, 1 - 0.22 * e            # ends pinch where the leaf folds
        ring = []
        for (y, z) in base:
            j = 0.00025
            zz = (z - H / 2) * sz + H / 2
            ring.append(bm.verts.new((x + rng.uniform(-j, j) * (0 < i < nseg),
                                      y * sy + rng.uniform(-j, j),
                                      max(zz + (rng.uniform(-j, j) if z > 1e-4 else 0), 0))))
        rings.append(ring)
    for i in range(nseg):
        for j in range(NPROF):
            k = j + 1
            f = bm.faces.new((rings[i][j], rings[i][k % NPROF], rings[i + 1][k % NPROF], rings[i + 1][j]))
            us = (i / nseg * L / TEX_U, (i + 1) / nseg * L / TEX_U)
            vs = (per[j] / TEX_V, per[k] / TEX_V)
            for lp, (a, b) in zip(f.loops, ((us[0], vs[0]), (us[0], vs[1]), (us[1], vs[1]), (us[1], vs[0]))):
                lp[uv].uv = (a, b)
    caps = []
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        c = bm.verts.new(sum((v.co for v in ring), Vector()) / NPROF)
        for j in range(NPROF):
            vs = (ring[j], ring[(j + 1) % NPROF], c)
            f = bm.faces.new(vs if flip else vs[::-1])
            caps.append(f)
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.y / TEX_U + 0.3, lp.vert.co.z / TEX_V)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.index_update()
    flat = {f.index: False for f in caps}
    return mesh_obj(bm, "Body", mats, flat)


def leaf_flap(rng, th0, th1, x0, x1, mats, name):
    """Extra leaf layer lying on the body (its edge is what you see)."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    nseg, nth = 6, 7
    rows = []
    for i in range(nseg + 1):
        x = x0 + (x1 - x0) * i / nseg
        rows.append([bm.verts.new((x, *prof_point(th0 + (th1 - th0) * k / nth, W, H, off=0.0007 + 0.0002 * rng.random())))
                     for k in range(nth + 1)])
    for i in range(nseg):
        for k in range(nth):
            bm.faces.new((rows[i][k], rows[i][k + 1], rows[i + 1][k + 1], rows[i + 1][k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0005)
    box_uv(bm, uv, rng.random(), rng.random())
    return mesh_obj(bm, name, mats, True)


def end_folds(rng, mats):
    objs = []
    for sx in (-1, 1):
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new()
        x = sx * (L / 2 + 0.0004)
        tri = [bm.verts.new((x, -W * 0.40, 0.0025)), bm.verts.new((x, W * 0.40, 0.0025)),
               bm.verts.new((x + sx * 0.0015, 0.0, H * 0.62))]
        bm.faces.new(tri if sx > 0 else tri[::-1])
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0006)
        box_uv(bm, uv, rng.random(), rng.random())
        objs.append(mesh_obj(bm, f"EndFold{sx}", mats, False))
    return objs


def rice_gap(mats):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    x = L / 2 + 0.0004
    pts = [(-0.010, H * 0.70), (0.011, H * 0.70), (0.010, H * 0.84), (-0.009, H * 0.84)]
    f = bm.faces.new([bm.verts.new((x, y, z)) for y, z in pts])
    for lp in f.loops:
        lp[uv].uv = (lp.vert.co.y / 0.03, lp.vert.co.z / 0.03)
    return mesh_obj(bm, "RiceGap", mats, False)


def twisted_ribbon(pts, phis, width, thick, mats, name, closed, vo=0.0, taper=False):
    """Ribbon along a 3D polyline whose width direction spins around the path
    (phi radians at each point). Starts lying flat with width along X; edge-on
    parts are lifted outward so the twist sits on top of the leaf, not inside."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    n = len(pts)
    P = [Vector(p) for p in pts]
    dist = [0.0]
    for i in range(1, n):
        dist.append(dist[-1] + (P[i] - P[i - 1]).length)
    rows = []
    X = Vector((1, 0, 0))
    for i in range(n):
        if closed:
            a, b = P[(i - 1) % n], P[(i + 1) % n]
        else:
            a, b = P[max(i - 1, 0)], P[min(i + 1, n - 1)]
        T = (b - a).normalized()
        sx = (X - T * X.dot(T)).normalized()
        out = Vector((0, P[i].y, P[i].z - H / 2))          # away from the body axis
        nr = (out - T * out.dot(T) - sx * out.dot(sx))
        nr = nr.normalized() if nr.length > 1e-9 else T.cross(sx)
        hw = width / 2 * ((1 - 0.55 * (i / (n - 1)) ** 2) if taper else 1)
        ph = phis[i]
        sd = sx * math.cos(ph) + nr * math.sin(ph)
        td = -sx * math.sin(ph) + nr * math.cos(ph)
        c = P[i] + nr * (abs(math.sin(ph)) * hw + (thick if math.cos(ph) < 0 else 0))
        rows.append([bm.verts.new(c - sd * hw), bm.verts.new(c + sd * hw),
                     bm.verts.new(c + sd * hw + td * thick), bm.verts.new(c - sd * hw + td * thick)])
    vs = (0, .3, .3, 0)
    total = dist[-1] + (P[0] - P[-1]).length
    for i in range(n if closed else n - 1):
        k2 = (i + 1) % n
        r0, r1 = rows[i], rows[k2]
        u0 = dist[i] / 0.06
        u1 = (dist[k2] if k2 else total) / 0.06
        for j in range(4):
            k = (j + 1) % 4
            f = bm.faces.new((r0[j], r0[k], r1[k], r1[j]))
            for lp, (a, b) in zip(f.loops, ((u0, vs[j]), (u0, vs[k]), (u1, vs[k]), (u1, vs[j]))):
                lp[uv].uv = (a, b + vo)
    if not closed:
        for r, rev in ((rows[0], True), (rows[-1], False)):
            f = bm.faces.new(r[::-1] if rev else r)
            for lp in f.loops:
                lp[uv].uv = (dist[-1] / 0.06, vo)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return mesh_obj(bm, name, mats, True)


def tie_band(rng, cx, ang, mats, name, width=0.0040, thick=0.0006, twists=2):
    n = 56
    thetas = [2 * math.pi * j / n - math.pi / 2 for j in range(n)]
    pts = [(cx, *prof_point(t, W, H, off=0.0007 + rng.uniform(0, 0.0002))) for t in thetas]
    ph0 = rng.uniform(0, math.pi)
    # integer number of full turns so the loop closes; uneven pacing looks hand-tied
    phis = [ph0 + 2 * math.pi * twists * j / n + 0.5 * math.sin(2 * math.pi * j / n * 3 + ph0)
            for j in range(n)]
    ob = twisted_ribbon(pts, phis, width, thick, mats, name, closed=True, vo=rng.random())
    ob.rotation_euler.z = math.radians(ang)
    return ob


def resample(pts, sub):
    out = []
    for i in range(len(pts) - 1):
        a, b = Vector(pts[i]), Vector(pts[i + 1])
        for k in range(sub):
            out.append(tuple(a.lerp(b, k / sub)))
    out.append(tuple(pts[-1]))
    return out


def hanging_end(rng, x0, xdrift, side, length):
    """Starts at the knot on top, runs over the shoulder and hangs down a side."""
    pts = []
    th_top = math.pi / 2
    th_end = (0.0 if side > 0 else math.pi) - side * 0.35   # a little past the widest point
    n = 7
    for i in range(n):
        t = i / (n - 1)
        th = th_top + (th_end - th_top) * min(t / length, 1.0)
        y, z = prof_point(th, W, H, off=0.0018 + 0.0012 * t)
        if t > length:  # past the surface curve: hang straight, peel off slightly
            extra = (t - length) / (1 - length)
            y += side * 0.002 * extra
            z -= 0.008 * extra
        pts.append((x0 + xdrift * t + rng.uniform(-3e-4, 3e-4), y, max(z, 0.0015)))
    return pts


def knot(rng, mats):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0034)
    bmesh.ops.scale(bm, vec=(1.5, 1.1, 0.55), verts=bm.verts)
    for v in bm.verts:
        v.co += Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) * 0.0003
    bmesh.ops.translate(bm, vec=(0.0015, 0.001, H + 0.0016), verts=bm.verts)
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x / 0.03, lp.vert.co.y / 0.03)
    return mesh_obj(bm, "Knot", mats, True)


# ---------------------------------------------------------------- assembly
def build(variant, seed):
    rng = random.Random(seed)
    pal = PALETTES[variant]
    leaf_img = save_image(f"{variant}_leaf", leaf_pixels(seed, pal["leaf"], 1024, 512, 38, pal["contrast"]))
    tie_img = save_image(f"{variant}_tie", leaf_pixels(seed + 100, pal["tie"], 512, 128, 22))
    rice_img = bpy.data.images.get("rice") or save_image("rice", rice_pixels(1, 256, 256))
    leaf = [textured_mat(f"{variant}_leaf", leaf_img, pal["rough"])]
    tie = [textured_mat(f"{variant}_tie", tie_img, 0.5)]
    rice = [textured_mat("rice", rice_img, 0.8)]

    parts = [body(rng, leaf)]
    parts.append(leaf_flap(rng, math.radians(-30), math.radians(100), -L / 2 + 0.004, L / 2 - 0.003, leaf, "Flap1"))
    parts.append(leaf_flap(rng, math.radians(205), math.radians(135), -L / 2 + 0.008, L / 2 - 0.010, leaf, "Flap2"))
    parts += end_folds(rng, leaf)
    parts.append(rice_gap(rice))
    for k, (cx, ang) in enumerate(((-0.0065, 5), (0.0035, -8), (0.0105, 3))):
        parts.append(tie_band(rng, cx, ang, tie, f"Tie{k}"))
    parts.append(knot(rng, tie))
    ends = [(-0.001, -0.016, +1, 0.55), (0.004, 0.014, +1, 0.70),
            (0.000, -0.012, -1, 0.60), (0.005, 0.020, -1, 0.75)]
    for i, (x0, dx, side, ln) in enumerate(ends):
        pts = resample(hanging_end(rng, x0, dx, side, ln), 4)
        turns = rng.uniform(1.0, 1.6) * (1 if i % 2 else -1)
        phis = [2 * math.pi * turns * (j / (len(pts) - 1)) ** 1.3 for j in range(len(pts))]
        parts.append(twisted_ribbon(pts, phis, 0.0040, 0.0005, tie, f"TieEnd{i}",
                                    closed=False, vo=rng.random(), taper=True))

    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = f"Zongzi_{variant}"
    return ob


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB",
                              export_apply=True, export_image_format="AUTO")


def render_views(prefix):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 900, 600
    sc.view_settings.view_transform = "Standard"
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.75, 0.75, 0.73, 1)
    bg.inputs[1].default_value = 0.7
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.11, depth=0.004, location=(0.005, 0, -0.002))
    plate = bpy.context.active_object
    pm = bpy.data.materials.new("plate")
    pm.use_nodes = True
    pm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.78, 0.72, 0.62, 1)
    plate.data.materials.append(pm)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.2
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(38), math.radians(12), math.radians(35))
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 60
    cam.data.clip_start = 0.002
    sc.collection.objects.link(cam)
    sc.camera = cam
    target = Vector((0.005, 0, 0.012))
    views = {"persp": (0.17, -0.20, 0.16), "top": (0.005, -0.001, 0.30),
             "side": (0.005, -0.27, 0.035), "end": (0.26, -0.07, 0.07), "close": (0.09, -0.13, 0.09)}
    for k, pos in views.items():
        cam.location = Vector(pos)
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, f"{prefix}_{k}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    for variant, seed in (("green", 3), ("tan", 7)):
        reset()
        ob = build(variant, seed)
        export([ob], os.path.join(OUT, f"zongzi_{variant}.glb"))
        print(variant, "tris:", sum(len(p.vertices) - 2 for p in ob.data.polygons))
    reset()
    g = build("green", 3)
    g.location = (0, 0.024, 0)
    g.rotation_euler.z = math.radians(-4)
    t = build("tan", 7)
    t.location = (0.01, -0.024, 0)
    t.rotation_euler.z = math.radians(3)
    export([g, t], os.path.join(OUT, "zongzi_pair.glb"))
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "zongzi.blend"))
    render_views("preview")

"""Low-poly leaf-wrapped rice bundle (12 x 4 x 2 cm), two leaf variants.
Usage: python zongzi.py OUTDIR
"""
import bpy, bmesh, math, random, sys, os
from mathutils import Vector, Matrix

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)

L, W, H = 0.12, 0.04, 0.02  # metres

VARIANTS = {
    "green": dict(leaf=[(0.20, 0.22, 0.13), (0.26, 0.27, 0.15), (0.16, 0.18, 0.10)],
                  tie=[(0.55, 0.30, 0.15), (0.45, 0.22, 0.11)], rough=0.4),
    "tan":   dict(leaf=[(0.72, 0.42, 0.20), (0.80, 0.50, 0.26), (0.64, 0.36, 0.17)],
                  tie=[(0.58, 0.36, 0.20), (0.50, 0.30, 0.16)], rough=0.55),
}
RICE = (0.05, 0.045, 0.04)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def mat(name, col, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*[c ** 2.2 for c in col], 1)
    b.inputs["Roughness"].default_value = rough
    return m


def obj_from_bm(bm, name, mats, shade_flat=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = not shade_flat
    return ob


def section(w, h, c, ridges=4):
    """Chamfered rectangle in YZ (z from 0..h), counter-clockwise, with extra
    points on top/bottom so the leaf can get longitudinal ridges."""
    pts = []
    hw = w / 2
    # bottom left -> right
    pts += [(-hw + c, 0), (hw - c, 0)]
    pts += [(hw, c), (hw, h - c)]
    for i in range(ridges + 1):
        y = (hw - c) - i * (w - 2 * c) / ridges
        pts.append((y, h))
    pts += [(-hw, h - c), (-hw, c)]
    return pts


def body(rng, mats):
    bm = bmesh.new()
    nseg = 7
    prof = section(W, H, 0.0045, ridges=5)
    rings = []
    for i in range(nseg + 1):
        t = i / nseg
        x = -L / 2 + t * L
        # ends pinch a little (folded leaf)
        endf = 1 - 0.10 * (abs(t - 0.5) * 2) ** 6
        ring = []
        for j, (y, z) in enumerate(prof):
            jy = rng.uniform(-1, 1) * 0.0006
            jz = rng.uniform(-1, 1) * 0.0005 if z > 0 else 0
            # ridges along leaf veins on top
            if abs(z - H) < 1e-6 and 0 < i < nseg:
                jz += 0.0004 * ((j % 2) * 2 - 1)
            zz = (z - H / 2) * endf + H / 2 + jz
            ring.append(bm.verts.new((x, y * endf + jy, max(zz, 0))))
        rings.append(ring)
    n = len(prof)
    for i in range(nseg):
        for j in range(n):
            f = bm.faces.new((rings[i][j], rings[i][(j + 1) % n],
                              rings[i + 1][(j + 1) % n], rings[i + 1][j]))
            f.material_index = rng.randrange(len(mats) - 1)
    # end caps
    for ring, rev in ((rings[0], True), (rings[-1], False)):
        c = bm.verts.new(sum((v.co for v in ring), Vector()) / n)
        for j in range(n):
            vs = (ring[j], ring[(j + 1) % n], c)
            f = bm.faces.new(vs[::-1] if not rev else vs)
            f.material_index = rng.randrange(len(mats) - 1)
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, "Body", mats)


def ribbon_loop(prof, x0, x1, thick, mats, mat_index, name, rng, jitter=0.0):
    """Closed band following an YZ profile, spanning x0..x1, with thickness."""
    bm = bmesh.new()
    n = len(prof)
    cy = sum(p[0] for p in prof) / n
    cz = sum(p[1] for p in prof) / n
    layers = []
    for x in (x0, x1):
        for off in (0, thick):
            row = []
            for (y, z) in prof:
                d = Vector((0, y - cy, z - cz))
                d.normalize()
                j = rng.uniform(-1, 1) * jitter
                row.append(bm.verts.new((x, y + d.y * (off + j), z + d.z * (off + j))))
            layers.append(row)
    a0, a1, b0, b1 = layers  # x0 inner/outer, x1 inner/outer
    for j in range(n):
        k = (j + 1) % n
        for quad in ((a1[j], a1[k], b1[k], b1[j]),      # outer
                     (b0[j], b0[k], a0[k], a0[j]),      # inner
                     (a0[j], a0[k], a1[k], a1[j]),      # side x0
                     (b1[j], b1[k], b0[k], b0[j])):     # side x1
            f = bm.faces.new(quad)
            f.material_index = mat_index
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, name, mats)


def strip_path(points, width, thick, mats, mat_index, name, side=Vector((1, 0, 0))):
    """Flat ribbon along a 3D polyline (loose tie ends / leaf flaps)."""
    bm = bmesh.new()
    rows = []
    for i, p in enumerate(points):
        p = Vector(p)
        a = Vector(points[max(i - 1, 0)])
        b = Vector(points[min(i + 1, len(points) - 1)])
        tan = (b - a).normalized()
        s = side - tan * side.dot(tan)
        s.normalize()
        nrm = tan.cross(s).normalized()
        taper = 1 - 0.5 * (i / (len(points) - 1)) ** 2
        hw = width / 2 * taper
        rows.append([bm.verts.new(p - s * hw), bm.verts.new(p + s * hw),
                     bm.verts.new(p + s * hw + nrm * thick), bm.verts.new(p - s * hw + nrm * thick)])
    for i in range(len(rows) - 1):
        r0, r1 = rows[i], rows[i + 1]
        for j in range(4):
            k = (j + 1) % 4
            f = bm.faces.new((r0[j], r0[k], r1[k], r1[j]))
            f.material_index = mat_index
    for r, rev in ((rows[0], True), (rows[-1], False)):
        f = bm.faces.new(r[::-1] if rev else r)
        f.material_index = mat_index
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, name, mats)


def build(variant, seed):
    rng = random.Random(seed)
    v = VARIANTS[variant]
    leaf_mats = [mat(f"{variant}_leaf_{i}", c, v["rough"]) for i, c in enumerate(v["leaf"])]
    tie_mats = [mat(f"{variant}_tie_{i}", c, 0.55) for i, c in enumerate(v["tie"])]
    rice = mat("rice", RICE, 0.8)
    mats = leaf_mats + [rice] + tie_mats   # indices: 0-2 leaf, 3 rice, 4-5 tie
    parts = []

    # body: only leaf materials (randomly 0..2) -> pass list where last is skipped
    parts.append(body(rng, leaf_mats + [rice]))

    # overlapping outer leaf layer: top flap with a visible edge, wrapping one side
    hw = W / 2
    flap = [(hw + 0.0006, 0.004), (hw + 0.0006, H - 0.004), (hw - 0.004, H + 0.0006),
            (-0.002, H + 0.0006)]
    parts.append(strip_flap(flap, -L / 2 + 0.003, L / 2 - 0.002, mats, rng, "LeafFlap"))
    flap2 = [(-hw - 0.0006, 0.006), (-hw - 0.0006, H - 0.004), (-hw + 0.004, H + 0.0007),
             (-hw + 0.012, H + 0.0007)]
    parts.append(strip_flap(flap2, -L / 2 + 0.006, L / 2 - 0.008, mats, rng, "LeafFlap2"))

    # rice visible through the gap at one end (dark slit)
    bm = bmesh.new()
    x = L / 2 + 0.0002
    q = [bm.verts.new((x, y, z)) for (y, z) in
         ((-0.012, H - 0.006), (0.013, H - 0.006), (0.012, H - 0.0035), (-0.011, H - 0.0035))]
    f = bm.faces.new(q)
    f.material_index = 3
    parts.append(obj_from_bm(bm, "RiceGap", mats))

    # end folds: triangular folded leaf on each end
    for sx in (-1, 1):
        bm = bmesh.new()
        x = sx * (L / 2 + 0.0005)
        tri = [bm.verts.new((x, -hw * 0.85, 0.002)), bm.verts.new((x, hw * 0.85, 0.002)),
               bm.verts.new((x + sx * 0.002, 0.0, H * 0.65))]
        f = bm.faces.new(tri if sx > 0 else tri[::-1])
        f.material_index = rng.randrange(3)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0006)
        parts.append(obj_from_bm(bm, f"EndFold{sx}", mats))

    # tie bands: two loops around the middle, slightly crossed
    tie_prof = section(W + 0.0012, H + 0.0012, 0.004, ridges=2)
    tie_prof = [(y, z - 0.0006) for (y, z) in tie_prof]
    for k, (cx, ang) in enumerate(((-0.006, 6), (0.004, -9), (0.011, 3))):
        band = ribbon_loop(tie_prof, cx - 0.0022, cx + 0.0022, 0.0006, mats, 4 + k % 2,
                           f"Tie{k}", rng, jitter=0.0003)
        band.rotation_euler = (0, 0, math.radians(ang))
        band.location.x = cx * 0.0  # loop built at cx already
        parts.append(band)

    # knot + loose ends rising from the top
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.0035)
    bmesh.ops.scale(bm, vec=(1.4, 1.0, 0.6), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.002, 0.003, H + 0.0015), verts=bm.verts)
    for f in bm.faces:
        f.material_index = 5
    parts.append(obj_from_bm(bm, "Knot", mats))

    ends = [
        [(0.002, 0.003, H + 0.002), (-0.004, 0.000, H + 0.010), (-0.010, -0.006, H + 0.016),
         (-0.014, -0.012, H + 0.018)],
        [(0.003, 0.004, H + 0.002), (0.008, 0.008, H + 0.012), (0.012, 0.014, H + 0.020),
         (0.014, 0.020, H + 0.022)],
        [(0.001, 0.002, H + 0.002), (0.010, -0.002, H + 0.006), (0.020, -0.004, H + 0.006),
         (0.028, -0.006, H + 0.002)],
        [(0.002, 0.004, H + 0.002), (-0.006, 0.010, H + 0.006), (-0.014, 0.014, H + 0.004),
         (-0.020, 0.016, H + 0.000)],
    ]
    for i, pts in enumerate(ends):
        parts.append(strip_path(pts, 0.0042, 0.0005, mats, 4 + i % 2, f"TieEnd{i}",
                                side=Vector((0.3, 1, 0)) if i % 2 else Vector((1, 0.2, 0))))

    # join into one object, origin at bottom centre
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    ob = bpy.context.active_object
    ob.name = f"Zongzi_{variant}"
    return ob


def strip_flap(prof, x0, x1, mats, rng, name):
    """Open leaf layer lying on the body: an open YZ polyline extruded along X."""
    bm = bmesh.new()
    nseg = 5
    rows = []
    for i in range(nseg + 1):
        x = x0 + (x1 - x0) * i / nseg
        rows.append([bm.verts.new((x, y + rng.uniform(-3e-4, 3e-4), z)) for (y, z) in prof])
    for i in range(nseg):
        for j in range(len(prof) - 1):
            f = bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
            f.material_index = rng.randrange(3)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.0006)
    return obj_from_bm(bm, name, mats)


def render_views(objs, prefix):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 900, 600
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.85, 0.85, 0.83, 1)
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    # plate-ish ground
    bpy.ops.mesh.primitive_plane_add(size=1)
    g = bpy.context.active_object
    g.data.materials.append(mat("ground", (0.85, 0.82, 0.76), 0.8))
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.5
    sun.rotation_euler = (math.radians(40), math.radians(15), math.radians(30))
    sc.collection.objects.link(sun)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens = 60
    sc.collection.objects.link(cam)
    sc.camera = cam
    target = Vector((0, 0, 0.012))
    views = {"persp": (0.17, -0.20, 0.16), "top": (0.0, -0.02, 0.28),
             "side": (0.0, -0.26, 0.03), "end": (0.26, -0.06, 0.06)}
    for k, pos in views.items():
        cam.location = Vector(pos) + Vector((0, 0, 0))
        d = target - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, f"{prefix}_{k}.png")
        bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(g)


def export(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLB",
                              export_apply=True)


if __name__ == "__main__":
    for variant, seed in (("green", 3), ("tan", 7)):
        reset()
        ob = build(variant, seed)
        export([ob], os.path.join(OUT, f"zongzi_{variant}.glb"))
        print(variant, "tris:", sum(len(p.vertices) - 2 for p in ob.data.polygons))
    # combined scene like the photo
    reset()
    g = build("green", 3)
    g.location = (0, 0.024, 0)
    g.rotation_euler.z = math.radians(-4)
    t = build("tan", 7)
    t.location = (0.01, -0.024, 0)
    t.rotation_euler.z = math.radians(3)
    export([g, t], os.path.join(OUT, "zongzi_pair.glb"))
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "zongzi.blend"))
    render_views([g, t], "preview")

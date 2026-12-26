"""Builds the Oxygen Farm in Blender: the block, the kelp inside it with its animation, the textures and the icon.

blender --background --factory-startup --python-exit-code 1 --python build_farm.py -- <work folder> <content folder>

Everything is made standing on the ground round the z axis (0 to 7.5 m high) and moved onto the block's cells at the
end. Two things come out:
  OxygenFarm750   the block: metal, glass and water. Built, damaged and coloured by the game like any other block.
  OxygenFarmLife  the sand, kelp, bubbles and lamps. Has bones; the plugin plays its animation inside the tube.
"""
import math, os, random, sys
import bmesh, bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import game_files as gf

WORK, CONTENT = sys.argv[sys.argv.index("--") + 1:][:2]
NAME, LIFE = "OxygenFarm750", "OxygenFarmLife"
PLACE = Vector((0.125, -0.125, -1.125))  # where the middle of the block's underside is, in Blender's axes
F = np.float32

# name: (preview colour, metallic, roughness, emission strength, texture repeats per metre as on stock blocks)
MATERIALS = {
    "PaintedMetalColorable": ((0.42, 0.43, 0.45), 0.35, 0.45, 0, 0.4),
    "PaintedMetalDarker": ((0.03, 0.032, 0.036), 0.4, 0.5, 0, 0.4),
    "BrushedMetal": ((0.55, 0.56, 0.58), 1.0, 0.32, 0, 0.8),
    "ClearGlass": ((0.8, 0.92, 0.97), 0.0, 0.03, 0, 0.4),
    "FarmWater": ((0.03, 0.30, 0.30), 0.0, 0.05, 0, 0.4),
}
PAINT, DARK, METAL, GLASS, WATER = MATERIALS
X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
HALF, BASE, TOP = 1.25, 2.5, 7.5
TUBE, WATER_R, WATER_LOW, WATER_TOP = 1.0, 0.955, 2.62, 6.70


def principled(m):
    m.use_nodes = True
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    colour, metallic, rough, glow, _ = MATERIALS[name]
    m = bpy.data.materials.new(name)
    b = principled(m)
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    if name in (GLASS, WATER):
        b.inputs["Alpha"].default_value = 0.10 if name == GLASS else 0.30
        m.surface_render_method = "BLENDED"
        m.use_backface_culling = True
    return m


# ---------------------------------------------------------------- the block
class Part:
    """A mesh being put together. Every face remembers its material by name."""

    def __init__(self):
        self.bm, self.slots = bmesh.new(), []

    def slot(self, name):
        if name not in self.slots:
            self.slots.append(name)
        return self.slots.index(name)

    def loop(self, points):
        return [self.bm.verts.new(p) for p in points]

    def skin(self, a, b, mat, outward):
        """Quads between two closed loops. outward(point) says which way the skin should face there."""
        i, n = self.slot(mat), len(a)
        for k in range(n):
            q = [a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]]
            try:
                f = self.bm.faces.new(q)
            except ValueError:
                continue
            f.normal_update()
            if f.normal.dot(outward(f.calc_center_median())) < 0:
                f.normal_flip()
            f.material_index = i

    def cap(self, a, mat, facing):
        f = self.bm.faces.new(a)
        f.normal_update()
        if f.normal.dot(facing) < 0:
            f.normal_flip()
        f.material_index = self.slot(mat)

    def box(self, lo, hi, mat, bevel=0.0, turn=None):
        before = set(self.bm.faces)
        verts = bmesh.ops.create_cube(self.bm, size=1)["verts"]
        lo, hi = Vector(lo), Vector(hi)
        for v in verts:
            v.co = Vector([lo[k] + (v.co[k] + 0.5) * (hi[k] - lo[k]) for k in range(3)])
        if bevel:
            bmesh.ops.bevel(self.bm, geom=list({e for v in verts for e in v.link_edges}), offset=bevel, segments=1, profile=0.5, affect="EDGES")
        faces = [f for f in self.bm.faces if f not in before]
        i = self.slot(mat)
        for f in faces:
            f.material_index = i
        if turn:
            for v in {v for f in faces for v in f.verts}:
                v.co = turn @ v.co

    def lathe(self, profile, segments):
        """Spin (radius, height, material of the band up to the next point) round the z axis. Written from the outside
        bottom up and over the top, so that the skin faces out."""
        rings = []
        for r, z, *_ in profile:
            if r < 1e-6:
                rings.append([self.bm.verts.new((0, 0, z))])
            else:
                rings.append(self.loop([(r * math.cos(2 * math.pi * k / segments), r * math.sin(2 * math.pi * k / segments), z) for k in range(segments)]))
        for (a, b), (_, _, mat) in zip(zip(rings, rings[1:]), profile):
            i = self.slot(mat)
            for k in range(segments):
                n = (k + 1) % segments
                q = [a[k % len(a)], a[n % len(a)], b[n % len(b)], b[k % len(b)]]
                q = [v for j, v in enumerate(q) if v not in q[:j]]
                if len(q) > 2:
                    self.bm.faces.new(q).material_index = i

    def rod(self, path, radius, mat, segments, caps=True):
        path = [Vector(p) for p in path]
        n, loops, last = len(path), [], None
        for i, p in enumerate(path):
            t = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
            u = t.cross(X)
            u = (u if u.length > 0.3 else t.cross(Y)).normalized()
            if last:
                u = (last - t * last.dot(t)).normalized()
            last, v = u, t.cross(u)
            loops.append(self.loop([p + (u * math.cos(2 * math.pi * k / segments) + v * math.sin(2 * math.pi * k / segments)) * radius for k in range(segments)]))
        for i in range(n - 1):
            mid, axis = (path[i] + path[i + 1]) / 2, (path[i + 1] - path[i]).normalized()
            self.skin(loops[i], loops[i + 1], mat, lambda c, mid=mid, axis=axis: (c - mid) - axis * (c - mid).dot(axis))
        if caps:
            self.cap(loops[0], mat, path[0] - path[1])
            self.cap(loops[-1], mat, path[-1] - path[-2])

    def collar(self, at, d, detail):
        """The square frame round a conveyor port with its round opening: the size of a large conveyor's end."""
        half, inner, depth, u, v, chamfer = 0.75, 0.635, 0.30, X, Y, 0.16
        a1, steps, angles = math.atan(1 - chamfer), {2: 6, 1: 3, 0: 1}[detail], []
        for q in range(4):
            base = q * math.pi / 2
            angles += [base + a1 * k / steps for k in range(steps)]
            angles += [base + a1 + (math.pi / 2 - 2 * a1) * k / 2 for k in range(2)]
            angles += [base + math.pi / 2 - a1 + a1 * k / steps for k in range(steps)]

        def square(s, down):
            pts = []
            for a in angles:
                c, n = abs(math.cos(a)), abs(math.sin(a))
                pts.append(at - d * down + (u * math.cos(a) + v * math.sin(a)) * min(s / max(c, n), s * (2 - chamfer) / (c + n)))
            return self.loop(pts)

        def circle(r, down):
            return self.loop([at - d * down + (u * math.cos(a) + v * math.sin(a)) * r for a in angles])
        out = lambda c: (c - at) - d * (c - at).dot(d)
        rings = [circle(inner, 0), square(half - 0.012, 0), square(half, 0.012), square(half, depth)]
        self.skin(rings[0], rings[1], PAINT, lambda c: d)
        self.skin(rings[1], rings[2], PAINT, lambda c: out(c) + d)
        self.skin(rings[2], rings[3], PAINT, out)
        groove = [circle(inner, 0.06), circle(inner - 0.03, 0.08), circle(inner - 0.03, 0.12), circle(inner, 0.14), circle(inner, depth)]
        for a, b, mat in zip([rings[0]] + groove, groove, (METAL, METAL, METAL, METAL, DARK)):
            self.skin(a, b, mat, lambda c: -out(c))
        self.cap(circle(inner, depth), DARK, d)
        if detail == 2:
            for k in range(8):   # flaps of the closed port, and bolts
                t = math.pi * k / 4
                way = X * math.cos(t) + Y * math.sin(t)
                self.rod([at - d * (depth - 0.004) + way * 0.1, at - d * (depth - 0.004) + way * 0.60], 0.012, METAL, 6)
            for su in (-1, 1):
                for sv in (-1, 1):
                    p = at + (u * su + v * sv) * half * 0.80
                    self.rod([p - d * 0.01, p + d * 0.0], 0.022, METAL, 6)

    def mesh(self, name):
        me = bpy.data.meshes.new(name)
        self.bm.to_mesh(me)
        self.bm.free()
        for s in self.slots:
            me.materials.append(material(s))
        return me


def turned(k):
    return Matrix.Rotation(math.pi / 2 * k, 4, "Z")


def base(p, detail):
    """The bottom cube: a heavy frame with a machine in it."""
    h, w, bevel = HALF, 0.20, 0.03 if detail else 0
    p.box((-1.15, -1.15, 0.36), (1.15, 1.15, BASE - 0.05), DARK)
    for s in (-1, 1):   # the underside, round the port
        p.box((min(s * 0.75, s * 1.15), -1.15, 0.05), (max(s * 0.75, s * 1.15), 1.15, 0.36), DARK)
        p.box((-0.75, min(s * 0.75, s * 1.15), 0.05), (0.75, max(s * 0.75, s * 1.15), 0.36), DARK)
    p.collar(Vector((0, 0, 0)), -Z, detail)
    for k in range(4):
        t = turned(k)
        p.box((-h, -h, 0), (-h + w, -h + w, BASE), PAINT, bevel, t)           # posts
        p.box((-h + w, -h, 0), (h - w, -h + w * 0.8, w), PAINT, bevel, t)     # lower and upper rails
        p.box((-h + w, -h, BASE - w), (h - w, -h + w * 0.8, BASE), PAINT, bevel, t)
        if not detail:
            p.box((-0.9, -h + 0.06, 0.32), (0.9, -h + 0.12, BASE - 0.32), PAINT if k % 2 == 0 else METAL, 0, t)
            continue
        if k == 0:        # front: the terminal (its own object, see terminal()) above two short doors
            p.box((-0.98, -h + 0.055, 0.27), (0.98, -h + 0.11, 0.84), PAINT, 0.02, t)
            p.box((-0.98, -h + 0.075, 0.88), (0.98, -h + 0.12, BASE - 0.27), DARK, 0, t)
            for s in (-1, 1):
                p.box((min(s * 0.80, s * 0.98), -h + 0.055, 0.88), (max(s * 0.80, s * 0.98), -h + 0.11, BASE - 0.27), PAINT, 0.02, t)
                p.box((s * 0.14 - 0.035, -h + 0.02, 0.40), (s * 0.14 + 0.035, -h + 0.06, 0.70), METAL, 0.012, t)
                if detail == 2:
                    for z in (0.36, 0.75, 1.0, 2.1):
                        p.rod([t @ Vector((s * 0.89, -h + 0.057, z)), t @ Vector((s * 0.89, -h + 0.040, z))], 0.024, METAL, 6)
            if detail == 2:
                p.box((-0.008, -h + 0.050, 0.29), (0.008, -h + 0.057, 0.82), DARK, 0, t)
        elif k == 2:      # back: a service door with a long recess for the light bar
            p.box((-0.98, -h + 0.055, 0.27), (0.98, -h + 0.11, 1.60), PAINT, 0.02, t)
            p.box((-0.98, -h + 0.055, 1.92), (0.98, -h + 0.11, BASE - 0.27), PAINT, 0.02, t)
            p.box((-0.98, -h + 0.055, 1.64), (-0.66, -h + 0.11, 1.88), METAL, 0.012, t)
            p.box((0.66, -h + 0.055, 1.64), (0.98, -h + 0.11, 1.88), METAL, 0.012, t)
            for s in (-1, 1):
                p.box((s * 0.42 - 0.035, -h + 0.02, 0.72), (s * 0.42 + 0.035, -h + 0.06, 1.18), METAL, 0.012, t)   # handles
                if detail == 2:
                    for z in (0.36, 1.50, 2.02, 2.14):
                        p.rod([t @ Vector((s * 0.88, -h + 0.057, z)), t @ Vector((s * 0.88, -h + 0.040, z))], 0.024, METAL, 6)
            if detail == 2:
                p.box((-0.008, -h + 0.050, 0.29), (0.008, -h + 0.057, 1.58), DARK, 0, t)    # the gap between the doors
        else:             # sides: cooling fins between two water pipes
            n = 11 if detail == 2 else 6
            for i in range(n):
                z = 0.42 + 1.66 * i / (n - 1)
                p.box((-0.62, -h + 0.05, z - 0.035), (0.62, -h + 0.13, z + 0.035), METAL, 0.01 if detail == 2 else 0, t)
            for s in (-1, 1):
                p.rod([t @ Vector((s * 0.84, -h + 0.13, z)) for z in (0.16, BASE - 0.16)], 0.075, PAINT, 14 if detail == 2 else 8, caps=False)
                if detail == 2:
                    for z in (0.42, 1.25, 2.08):
                        p.rod([t @ Vector((s * 0.84, -h + 0.13, z - 0.03)), t @ Vector((s * 0.84, -h + 0.13, z + 0.03))], 0.098, METAL, 14)
    p.box((-h + w * 0.7, -h + w * 0.7, BASE - 0.10), (h - w * 0.7, h - w * 0.7, BASE - 0.03), DARK)


# The terminal on the front: half its width, its lower and upper edge. The same numbers are in make_definitions.py,
# which makes exactly this the part the player can use.
TERM_W, TERM_LOW, TERM_HIGH = 0.76, 0.94, 2.18
SCREEN = (0.61, 1.45, 2.07)        # half its width, lower and upper edge


def terminal(detail):
    """A housing round a sunk screen with a sloping keyboard below it. Glows on its own when the player looks at it."""
    p, f = Part(), -HALF
    w, (sw, s0, s1), bevel = TERM_W, SCREEN, 0.012 if detail else 0
    p.box((-sw - 0.02, f + 0.045, s0 - 0.02), (sw + 0.02, f + 0.09, s1 + 0.02), DARK)                 # behind the screen
    for s in (-1, 1):
        p.box((min(s * sw, s * w), f + 0.004, TERM_LOW), (max(s * sw, s * w), f + 0.09, TERM_HIGH), PAINT, bevel)
    p.box((-sw, f + 0.004, s1), (sw, f + 0.09, TERM_HIGH), PAINT, bevel)
    p.box((-sw, f + 0.004, s0 - 0.07), (sw, f + 0.09, s0), PAINT, bevel)
    # the keyboard: a plate that leans back, from the front edge at the bottom to the screen's sill
    low, high = TERM_LOW, s0 - 0.07
    tilt = Matrix.Translation((0, f + 0.012, low)) @ Matrix.Rotation(math.radians(-6), 4, "X")
    p.box((-sw, 0, 0), (sw, 0.05, high - low), DARK, 0, tilt)
    if detail:
        cols, rows = (12, 4) if detail == 2 else (6, 2)
        for r in range(rows):
            for c in range(cols):
                x0, dx, z0, dz = -0.52, 0.78 / cols, 0.05, 0.34 / rows
                p.box((x0 + c * dx + 0.006, -0.010, z0 + r * dz + 0.006), (x0 + (c + 1) * dx - 0.006, 0.01, z0 + (r + 1) * dz - 0.006), PAINT, 0.004 if detail == 2 else 0, tilt)
        p.rod([tilt @ Vector((0.42, 0.01, 0.28)), tilt @ Vector((0.42, -0.012, 0.28))], 0.055, METAL, 20 if detail == 2 else 8)
        for x in (0.36, 0.48):
            p.box((x - 0.04, -0.010, 0.07), (x + 0.04, 0.01, 0.15), METAL, 0.004 if detail == 2 else 0, tilt)
    return p.mesh("terminal")


def tower(p, detail):
    """What holds the glass: a socket, four bars, two hoops and a lid."""
    n = {2: 64, 1: 28, 0: 12}[detail]
    p.lathe([(1.17, BASE - 0.06, PAINT), (1.17, BASE + 0.06, DARK), (1.145, BASE + 0.07, DARK), (1.145, BASE + 0.10, PAINT), (1.17, BASE + 0.11, PAINT),
             (1.13, BASE + 0.20, METAL), (1.045, BASE + 0.23, METAL), (TUBE + 0.004, BASE + 0.23, DARK), (TUBE - 0.03, BASE + 0.12, DARK), (0, BASE + 0.12, None)], n)
    p.lathe([(TUBE + 0.004, 6.90, METAL), (1.045, 6.90, METAL), (1.13, 6.94, PAINT), (1.20, 7.00, PAINT), (1.20, 7.09, DARK), (1.17, 7.10, DARK), (1.17, 7.13, PAINT),
             (1.20, 7.14, PAINT), (1.20, 7.22, PAINT), (1.12, 7.33, PAINT), (0.80, 7.42, METAL), (0.74, 7.40, DARK), (0.40, 7.40, METAL), (0.36, 7.47, METAL), (0, 7.48, None)], n)
    p.lathe([(0, 6.98, DARK), (TUBE - 0.02, 6.98, None)], n)     # the lid from below: the lamps hang here
    if detail:
        for z in (3.98, 5.44):
            p.lathe([(TUBE + 0.003, z - 0.055, PAINT), (1.055, z - 0.055, PAINT), (1.075, z - 0.035, PAINT), (1.075, z + 0.035, PAINT), (1.055, z + 0.055, PAINT), (TUBE + 0.003, z + 0.055, None)], n)
    for k in range(4):
        a = math.pi / 4 + math.pi / 2 * k
        way = X * math.cos(a) + Y * math.sin(a)
        p.rod([way * 1.115 + Z * (BASE + 0.05), way * 1.115 + Z * 7.0], 0.042, METAL, {2: 14, 1: 8, 0: 4}[detail], caps=False)
        if detail:
            t = Matrix.Rotation(a, 4, "Z")
            p.box((1.06, -0.09, BASE - 0.04), (1.42, 0.09, BASE + 0.13), PAINT, 0.03, t)
            p.box((1.07, -0.065, BASE + 0.05), (1.175, 0.065, BASE + 0.42), PAINT, 0.02, t)
            p.box((1.07, -0.065, 6.62), (1.175, 0.065, 7.02), PAINT, 0.02, t)
            if detail == 2:
                for z in (3.98, 5.44):
                    p.box((1.04, -0.06, z - 0.085), (1.17, 0.06, z + 0.085), METAL, 0.015, t)
    if detail == 2:      # vents on the lid
        for k in range(12):
            t = Matrix.Rotation(math.pi / 6 * k, 4, "Z")
            p.box((0.45, -0.02, 7.395), (0.70, 0.02, 7.425), METAL, 0.005, t)


def clear(p, detail):
    n = {2: 64, 1: 28, 0: 12}[detail]
    p.lathe([(TUBE, BASE + 0.12, GLASS), (TUBE, 6.99, None)], n)
    p.lathe([(WATER_R, WATER_LOW, WATER), (WATER_R, WATER_TOP, WATER), (0, WATER_TOP, None)], n)


def scaffold():
    """The bare frame shown while the block is being built."""
    p, h, r = Part(), HALF - 0.05, 0.035
    levels = (0.05, BASE - 0.05)
    for k in range(4):
        t = turned(k)
        p.rod([t @ Vector((h, h, 0.02)), t @ Vector((h, h, BASE))], r, METAL, 6)
        for z in levels:
            p.rod([t @ Vector((h, h, z)), t @ Vector((-h, h, z))], r, METAL, 6)
        p.rod([t @ Vector((h, h, levels[0])), t @ Vector((-h, h, levels[1]))], r * 0.7, METAL, 6)
        a = math.pi / 4 + math.pi / 2 * k
        p.rod([(1.115 * math.cos(a), 1.115 * math.sin(a), BASE - 0.05), (1.115 * math.cos(a), 1.115 * math.sin(a), TOP - 0.1)], r, METAL, 6)
    for z in (3.98, 5.44, TOP - 0.1):
        ring = [Vector((1.115 * math.cos(2 * math.pi * k / 24), 1.115 * math.sin(2 * math.pi * k / 24), z)) for k in range(25)]
        p.rod(ring, r, METAL, 6, caps=False)
    return p.mesh("scaffold")


def finish(name, me):
    """Triangles, texture mapping at the stock blocks' scale, and into the block's place."""
    bm = bmesh.new()
    bm.from_mesh(me)
    slots = [m.name for m in me.materials]
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges)
    bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        f.smooth = True
        s = MATERIALS[slots[f.material_index]][4]
        n = [abs(c) for c in f.normal]
        k = n.index(max(n))
        for l in f.loops:
            c = l.vert.co
            l[uv].uv = (0.5 + s * (c.y if k == 0 else c.x), 0.5 + s * (c.y if k == 2 else c.z))
    bmesh.ops.translate(bm, vec=PLACE, verts=bm.verts)
    out = bpy.data.meshes.new(name)
    bm.to_mesh(out)
    bm.free()
    for s in slots:
        out.materials.append(material(s))
    out.set_sharp_from_angle(angle=math.radians(35))
    return out


def deformed(me, name):
    """The damaged look: dented metal that stays inside the block's own box. Glass and water keep their shape."""
    bm = bmesh.new()
    bm.from_mesh(me)
    lo = [min(v.co[k] for v in bm.verts) for k in range(3)]
    hi = [max(v.co[k] for v in bm.verts) for k in range(3)]
    firm = {i for i, m in enumerate(me.materials) if m.name in (GLASS, WATER)}
    for _ in range(2):
        edges = [e for e in bm.edges if e.calc_length() > 0.6 and not any(f.material_index in firm for f in e.link_faces)]
        if not edges:
            break
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1)
        bmesh.ops.triangulate(bm, faces=bm.faces)
    for v in bm.verts:
        if any(f.material_index in firm for f in v.link_faces):
            continue
        push = noise.noise_vector(v.co * 1.9 + Vector((3.1, 7.7, 1.3))) * 0.075
        if v.co.z > PLACE.z + BASE + 0.1:      # never into the tube
            out = Vector((v.co.x - PLACE.x, v.co.y - PLACE.y, 0))
            if out.length > 1e-3:
                push -= out.normalized() * min(0, push.dot(out.normalized()))
        v.co = Vector([max(lo[k], min(hi[k], v.co[k] + push[k])) for k in range(3)])
    out = bpy.data.meshes.new(name)
    bm.to_mesh(out)
    bm.free()
    for m in me.materials:
        out.materials.append(m)
    for p in out.polygons:
        p.use_smooth = True
    out.set_sharp_from_angle(angle=math.radians(30))
    return out


def place(scene, name, me, tags):
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    m = ob.modifiers.new("Flat faces stay flat", "WEIGHTED_NORMAL")
    m.mode, m.keep_sharp, m.weight = "FACE_AREA", True, 100
    for k, v in tags.items():
        ob[k] = v
    return ob


def export(path, objects):
    bpy.context.view_layer.update()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objects)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.fbx(filepath=path, check_existing=False, use_selection=True, object_types={"MESH"}, use_custom_props=True,
                             apply_scale_options="FBX_SCALE_ALL", use_mesh_modifiers=True, mesh_smooth_type="OFF", add_leaf_bones=False, bake_anim=False)


# ---------------------------------------------------------------- textures
# Where everything is on the kelp's texture: (left, bottom, right, top)
LEAF = [(0.0, 0.0, 0.25, 1.0), (0.25, 0.0, 0.5, 1.0)]
STALK, SAND, ROCK = (0.5, 0.0, 0.625, 1.0), (0.625, 0.6875, 1.0, 1.0), (0.625, 0.25, 1.0, 0.5)
DISPLAY = (0.625, 0.5, 1.0, 0.6875)       # what the terminal shows, 384 x 192
LAMP, SIGN, BUBBLE = (0.625, 0.0, 0.75, 0.2), (0.75, 0.0, 0.875, 0.2), (0.875, 0.0, 1.0, 0.2)
SIZE = 1024


def linear(h):
    c = np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], F)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(F)


GLYPHS = {"O": "69996", "X": "99699", "Y": "99622", "G": "78B97", "E": "F8E8F", "N": "9DB99", "F": "F8E88", "A": "69F99", "R": "E9EA9", "M": "9FF99", "L": "8888F", "I": "72227",
          "K": "9ACA9", "P": "E9E88", "W": "999F9", "D": "E999E", "S": "7861E", "T": "F2222", "V": "99966", "2": "E124F", "0": "69996", "4": "99F11", "U": "99996", "H": "99F99", "%": "91249", " ": "00000"}


def picture(state):
    """The terminal's screen, 384 x 192, top row first: (colour as the eye sees it, glow)."""
    h, w, on = 192, 384, state == "on"
    ink = linear({"on": "6dffd8", "night": "ffb52e", "off": "ff3b22"}[state])
    colour = np.empty((h, w, 3), F)
    colour[:] = linear("0c4a48") if on else linear("0a0808")
    glow = np.full((h, w), 0.55 if on else 0.0, F)

    def fill(x0, y0, x1, y1, c=ink, g=1.0):
        colour[y0:y1, x0:x1], glow[y0:y1, x0:x1] = c, g

    def text(s, x, y, k, c=ink):
        for ch in s:
            for r, bits in enumerate(GLYPHS[ch]):
                for b in range(4):
                    if int(bits, 16) >> (3 - b) & 1:
                        fill(x + b * k, y + r * k, x + (b + 1) * k, y + (r + 1) * k, c)
            x += 5 * k
    for x0, y0, x1, y1 in ((14, 12, 370, 15), (14, 177, 370, 180), (14, 12, 17, 180), (367, 12, 370, 180)):
        fill(x0, y0, x1, y1)
    text("OXYGEN FARM", 30, 28, 6)
    fill(30, 66, 354, 68)
    if on:
        text("SUN", 30, 82, 4), text("OK", 110, 82, 4), text("WATER", 30, 114, 4), text("OK", 150, 114, 4)
        text("O2 40%", 30, 146, 4)
        green = linear("8cff5a")
        for i, x in enumerate((262, 288, 314, 338)):         # kelp, drawn as wavy stalks with leaves
            tall = (84, 96, 90, 72)[i]
            for y in range(170 - tall, 170):
                s = x + round(5 * math.sin(y * 0.13 + i * 2))
                fill(s - 1, y, s + 2, y + 1, green)
                if (y + i * 5) % 14 < 3:
                    side = 1 if (y // 14) % 2 else -1
                    fill(min(s, s + side * 10), y, max(s, s + side * 10), y + 1, green)
    elif state == "night":
        text("NO SUNLIGHT", 30, 106, 6)
    else:
        text("OFFLINE", 72, 100, 8)
    return colour, glow


def paint_life():
    """Three sets: 'on' with glowing lamps and kelp that shines a little in their light, 'night' for a farm without sun,
    'off' for one without power."""
    v, u = np.mgrid[0:SIZE, 0:SIZE].astype(F) / SIZE
    v = 1 - v - 1 / SIZE      # row 0 is the top
    col, rough, height = np.zeros((SIZE, SIZE, 3), F), np.full((SIZE, SIZE), 0.7, F), np.zeros((SIZE, SIZE), F)
    glow = np.zeros((SIZE, SIZE), F)
    P = lambda a, b, c=0.0: gf.fbm(np.stack([a, b, np.full_like(a, c)], -1).astype(F), 4)

    def area(r):
        m = (u >= r[0]) & (u < r[2]) & (v >= r[1]) & (v < r[3])
        return m, (u[m] - r[0]) / (r[2] - r[0]), (v[m] - r[1]) / (r[3] - r[1])
    mix = lambda a, b, k: a + (b - a) * k[:, None]
    for i, r in enumerate(LEAF):
        m, a, b = area(r)
        across = np.abs(a - 0.5) * 2
        n, fine = P(a * 5, b * 18, i * 7), P(a * 30, b * 60, i * 5)
        c = mix(linear("3c5a14"), linear("8f9a22"), np.clip(n * 0.9 + 0.35 + 0.35 * b, 0, 1))
        c = mix(c, linear("6a4a12"), np.clip((across - 0.72) * 2.4 + n * 0.5, 0, 0.8))      # browner edges
        rib = np.exp(-(across / 0.10) ** 2)
        c = mix(c, linear("c4ad48"), rib * 0.7)
        veins = np.abs(np.sin((b * 26 + across * 3.0) * math.pi)) ** 6
        col[m] = c * (0.82 + 0.25 * fine[:, None]) * (1 + 0.18 * veins[:, None])
        height[m] = rib * 0.9 + veins * 0.35 * (1 - rib) + n * 0.8
        rough[m], glow[m] = 0.34 + 0.12 * fine, 0.55
    m, a, b = area(STALK)
    n = P(a * 4, b * 40, 3)
    col[m] = mix(linear("4a3d12"), linear("8c7626"), np.clip(n * 0.8 + 0.5, 0, 1))
    height[m], rough[m], glow[m] = n, 0.4, 0.5
    m, a, b = area(SAND)
    n, fine = P(a * 7, b * 7, 1), P(a * 90, b * 90, 2)
    col[m] = mix(linear("8f7c58"), linear("cdbb8e"), np.clip(n * 0.7 + 0.5 + fine * 0.5, 0, 1))
    height[m], rough[m], glow[m] = n * 0.4 + fine * 1.2, 0.9, 0.35
    m, a, b = area(ROCK)
    n, fine = P(a * 9, b * 5, 11), P(a * 50, b * 28, 12)
    c = mix(linear("2c3233"), linear("6b6f68"), np.clip(n * 0.9 + 0.45 + 0.3 * fine, 0, 1))
    col[m] = mix(c, linear("5a6b2a"), np.clip(n * 2 - 0.6, 0, 0.7))        # algae on the stones
    height[m], rough[m], glow[m] = n * 2 + fine, 0.75, 0.3
    m, _, _ = area(LAMP); lamp = m
    col[m], rough[m], glow[m] = linear("fff2dc"), 0.3, 1.0
    m, a, b = area(SIGN); sign = m
    col[m], rough[m], glow[m] = linear("29ff6a"), 0.3, 1.0
    m, _, _ = area(BUBBLE)
    col[m], rough[m], glow[m] = linear("d8fbff"), 0.05, 0.7

    m, _, _ = area(DISPLAY); display = m
    rough[m] = 0.12

    dy, dx = np.gradient(height)
    normal = np.stack([-dx * 9, dy * 9, np.ones_like(height)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    cutoff = 0.5     # leave a margin below for the engine's own cut-off of the glow map
    colour = np.where(col <= 0.0031308, col * 12.92, 1.055 * np.maximum(col, 1e-6) ** (1 / 2.4) - 0.055)
    out = {}
    nr = np.concatenate([normal[..., :1] * 0.498 + 0.498, -normal[..., 1:2] * 0.498 + 0.498, normal[..., 2:] * 0.5 + 0.5, rough[..., None]], -1)
    out["nr"] = nr.astype(F)
    for state in ("on", "night", "off"):
        c, g = colour.copy(), glow.copy()
        if state != "on":
            c[lamp], g[lamp] = (0.45, 0.44, 0.42), 0
            c[sign], g[sign] = (0.95, 0.12, 0.06) if state == "off" else (1.0, 0.62, 0.10), 1.0
            g[~sign] = 0
        else:
            # only the lamps are really bright; the rest reflects them
            g[(g < 1)] *= 0.16
        seen, shine = picture(state)
        seen = np.where(seen <= 0.0031308, seen * 12.92, 1.055 * np.maximum(seen, 1e-6) ** (1 / 2.4) - 0.055)
        c[display], g[display] = seen.reshape(-1, 3), np.where(shine < 1, shine * 0.16, 0.6).reshape(-1)
        out["cm_" + state] = np.concatenate([np.clip(c, 0, 1), np.zeros_like(c[..., :1])], -1).astype(F)
        out["add_" + state] = np.stack([np.ones_like(g), g, np.zeros_like(g), np.ones_like(g)], -1).astype(F)
    return out


def life_material(maps, state):
    m = bpy.data.materials.new("Life " + state)
    b = principled(m)
    nt = m.node_tree

    def image(name, arr, data):
        im = bpy.data.images.new(name, SIZE, SIZE, alpha=False, is_data=data)
        px = np.ones((SIZE, SIZE, 4), F)
        px[..., :3] = arr[..., :3]
        im.pixels.foreach_set(px[::-1].reshape(-1))
        im.pack()
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = im
        return n
    c = image("life colour " + state, maps["cm_" + state], False)
    nt.links.new(c.outputs[0], b.inputs["Base Color"])
    nr = maps["nr"].copy()
    nr[..., 1] = 1 - nr[..., 1]
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(image("life bumps " + state, nr, True).outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.45
    g = image("life glow " + state, maps["add_" + state][..., 1:2].repeat(3, -1), True)
    times = nt.nodes.new("ShaderNodeMath")
    times.operation, times.inputs[1].default_value = "MULTIPLY", 6
    nt.links.new(g.outputs[0], times.inputs[0])
    nt.links.new(c.outputs[0], b.inputs["Emission Color"])
    nt.links.new(times.outputs[0], b.inputs["Emission Strength"])
    m.use_backface_culling = True
    return m


# ---------------------------------------------------------------- kelp, bubbles, lamps
BED = 2.86        # height of the sand
JOINTS = 7
# one plant: (angle, distance from the middle, height, phase)
PLANTS = [(20, 0.41, 3.55, 0.0), (88, 0.30, 3.05, 1.9), (150, 0.42, 3.40, 3.3), (212, 0.36, 3.62, 4.4), (268, 0.42, 2.85, 0.9), (325, 0.33, 3.25, 2.6), (60, 0.06, 3.60, 5.4)]
BUBBLES = 26
FPS, FRAMES, STEP = 30, 480, 2


def plant_line(i, t):
    """The still stalk of plant i at t = 0 (sand) to 1 (tip)."""
    a, r, h, ph = PLANTS[i]
    a = math.radians(a)
    r = r * (1 - 0.35 * t)
    return Vector((r * math.cos(a) + 0.05 * math.sin(ph + t * 4.2) * t, r * math.sin(a) + 0.05 * math.cos(ph * 1.7 + t * 3.6) * t, BED - 0.03 + h * t))


def skeleton():
    bones = [("bed", -1, Vector((0, 0, BED)) + PLACE)]
    for i in range(len(PLANTS)):
        parent = 0
        for j in range(JOINTS):
            head = plant_line(i, j / JOINTS) + PLACE
            bones.append((f"stalk{i}_{j}", parent, head))
            parent = len(bones) - 1
            bones.append((f"leaf{i}_{j}", parent, head))
    for i in range(BUBBLES):
        bones.append((f"bubble{i}", 0, Vector((0, 0, BED)) + PLACE))
    return bones


class Life:
    """Points with a texture position and up to two bones each."""

    def __init__(self):
        self.co, self.faces, self.uv, self.weights = [], [], [], []

    def point(self, p, weights):
        self.co.append(Vector(p))
        self.weights.append(weights)
        return len(self.co) - 1

    def face(self, ids, uvs):
        self.faces.append(ids)
        self.uv.append(uvs)

    def build(self, scene, name, mat):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(c + PLACE) for c in self.co], [], self.faces)
        layer = me.uv_layers.new(name="UV")
        flat = [c for f in self.uv for c in f]
        layer.uv.foreach_set("vector", np.array(flat, F).reshape(-1))
        for p in me.polygons:
            p.use_smooth = True
        me.set_sharp_from_angle(angle=math.radians(50))
        me.materials.append(mat)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        groups = {}
        for i, w in enumerate(self.weights):
            for b, k in w.items():
                if k > 0:
                    if b not in groups:
                        groups[b] = ob.vertex_groups.new(name=b)
                    groups[b].add([i], k, "REPLACE")
        return ob


def at(r, a, b, inset=0.02):
    a, b = inset + (1 - 2 * inset) * a, inset + (1 - 2 * inset) * b
    return (r[0] + (r[2] - r[0]) * a, r[1] + (r[3] - r[1]) * b)


def stalk_weights(i, t):
    j = min(t * JOINTS, JOINTS - 1e-4)
    k, part = int(j), j - int(j)
    if k + 1 < JOINTS and part > 0.5:
        return {f"stalk{i}_{k}": 1 - (part - 0.5), f"stalk{i}_{k + 1}": part - 0.5}
    if k > 0 and part < 0.5:
        return {f"stalk{i}_{k}": 0.5 + part, f"stalk{i}_{k - 1}": 0.5 - part}
    return {f"stalk{i}_{k}": 1.0}


def grow(detail):
    rnd = random.Random(7)
    L = Life()
    sides, rings, every, segs = {2: (7, 24, 1, 5), 1: (5, 14, 1, 3), 0: (3, 7, 3, 2)}[detail]
    for i, (_, _, height, _) in enumerate(PLANTS):
        # the stalk
        loops = []
        for r in range(rings + 1):
            t = r / rings
            c, radius = plant_line(i, t), 0.026 * (1 - 0.72 * t) * (1.4 if detail == 0 else 1)
            loops.append([L.point(c + Vector((math.cos(a), math.sin(a), 0)) * radius, stalk_weights(i, t)) for a in (2 * math.pi * k / sides for k in range(sides))])
        for r in range(rings):
            for k in range(sides):
                n = (k + 1) % sides
                u0, u1, v0, v1 = k / sides, (k + 1) / sides, r / rings, (r + 1) / rings
                L.face([loops[r][k], loops[r][n], loops[r + 1][n], loops[r + 1][k]], [at(STALK, u0, v0), at(STALK, u1, v0), at(STALK, u1, v1), at(STALK, u0, v1)])
        # the leaves, each on a little float, winding round the stalk
        count = int(height * 11)
        for q in range(count):
            t = 0.07 + 0.92 * q / (count - 1)
            turn = q * 2.4 + i
            length, width = rnd.uniform(0.36, 0.56) * (1 - 0.35 * abs(t - 0.45)), rnd.uniform(0.050, 0.078)
            droop, curl, variant = rnd.uniform(0.5, 1.0), rnd.uniform(-0.5, 0.5), rnd.randrange(2)
            if q % every:
                continue
            if detail == 0:
                width *= 1.9
            c, own = plant_line(i, t), stalk_weights(i, t)
            joint = min(int(t * JOINTS), JOINTS - 1)
            out, side = Vector((math.cos(turn), math.sin(turn), 0)), Vector((-math.sin(turn), math.cos(turn), 0))
            # up and out first, then hanging over
            pts, p, angle = [], c + out * 0.02, math.radians(62)
            for s in range(segs + 1):
                f = s / segs
                pts.append((f, p.copy(), angle))
                p = p + (out * math.cos(angle) + Z * math.sin(angle)) * (length / segs)
                angle -= math.radians(118) * droop / segs * (0.5 + f)
            rows = []
            for f, p, angle in pts:
                w = width * (math.sin(math.pi * min(1, f * 0.93 + 0.09)) ** 0.65)
                up = Z * math.cos(angle) - out * math.sin(angle)
                lean = side * math.cos(curl * f * 2) + up * math.sin(curl * f * 2)
                ripple = up * (0.010 * math.sin(f * 17 + q))
                bend = {**{b: k * (1 - 0.9 * f) for b, k in own.items()}}
                bend[f"leaf{i}_{joint}"] = 0.9 * f
                rows.append([[L.point(p + lean * w * e + ripple * e + up * (0.10 * w * (abs(e) - 0.5)) + up * lift, bend) for e in (-1, 0, 1)] for lift in (0.0008, -0.0008)])
            for s in range(segs):
                f0, f1 = s / segs, (s + 1) / segs
                for back in (0, 1):
                    a, b = rows[s][back], rows[s + 1][back]
                    for e in (0, 1):
                        ids = [a[e], a[e + 1], b[e + 1], b[e]]
                        uvs = [at(LEAF[variant], x, y) for x, y in ((e / 2, f0), ((e + 1) / 2, f0), ((e + 1) / 2, f1), (e / 2, f1))]
                        L.face(ids if not back else ids[::-1], uvs if not back else uvs[::-1])
            if detail == 2:
                ball(L, c + out * 0.026 + Z * 0.012, 0.017, 5, 3, own, STALK, 1.5)
    bed = {"bed": 1.0}
    # sand with stones
    n, m = {2: (40, 9), 1: (20, 5), 0: (10, 2)}[detail]
    lift = lambda x, y: BED + 0.055 * noise.noise(Vector((x * 2.3, y * 2.3, 4))) + 0.02 * noise.noise(Vector((x * 9, y * 9, 1)))
    loops = []
    for r in range(1, m + 1):
        rad = 0.945 * r / m
        loops.append([L.point((rad * math.cos(a), rad * math.sin(a), lift(rad * math.cos(a), rad * math.sin(a))), bed) for a in (2 * math.pi * k / n for k in range(n))])
    loops.append([L.point((0.945 * math.cos(a), 0.945 * math.sin(a), 2.62), bed) for a in (2 * math.pi * k / n for k in range(n))])
    middle = L.point((0, 0, lift(0, 0)), bed)
    flat = lambda ids: [at(SAND, 0.5 + L.co[i].x * 0.5, 0.5 + L.co[i].y * 0.5) for i in ids]
    for k in range(n):
        ids = [middle, loops[0][k], loops[0][(k + 1) % n]]
        L.face(ids, flat(ids))
        for a, b in zip(loops, loops[1:]):
            ids = [a[k], b[k], b[(k + 1) % n], a[(k + 1) % n]]
            uvs = flat(ids) if b is not loops[-1] else [at(SAND, k / n, 0.2), at(SAND, k / n, 0.1), at(SAND, (k + 1) / n, 0.1), at(SAND, (k + 1) / n, 0.2)]
            L.face(ids, uvs)
    rnd = random.Random(3)
    for q in range({2: 26, 1: 14, 0: 5}[detail]):
        a, r, s = rnd.uniform(0, 7), rnd.uniform(0.1, 0.80), rnd.uniform(0.05, 0.13)
        x, y = r * math.cos(a), r * math.sin(a)
        ball(L, Vector((x, y, lift(x, y) + s * 0.25)), s, {2: 9, 1: 6, 0: 5}[detail], {2: 6, 1: 4, 0: 3}[detail], bed, ROCK, 0.7, rough=0.35, seed=q)
    # bubbles sit on the sand, tiny; the animation makes them rise and grow
    if detail:
        for i in range(BUBBLES):
            ball(L, Vector((0, 0, BED)), 0.021 + 0.014 * ((i * 37) % 10) / 10, 8 if detail == 2 else 5, 5 if detail == 2 else 3, {f"bubble{i}": 1.0}, BUBBLE, 1)
    # lamps: two rings under the lid, the light bar on the back of the base and the terminal's screen
    n = {2: 64, 1: 28, 0: 12}[detail]
    for r0, r1 in ((0.30, 0.40), (0.68, 0.80)):
        ring(L, r0, r1, 6.98, 0.05, n, bed)
    ring(L, 0.975, 0.990, 2.80, -0.045, n, bed)        # a rim of light round the sand
    sw, s0, s1 = SCREEN
    L.face([L.point((x, -HALF + 0.038, z), bed) for x, z in ((-sw, s0), (sw, s0), (sw, s1), (-sw, s1))], [at(DISPLAY, x, y, 0.004) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))])
    for back in (1,):
        t = turned(2 * back)
        c = [t @ Vector((x * 0.62, -HALF + y, z)) for x, y, z in ((-1, 0.075, 1.66), (1, 0.075, 1.66), (1, 0.075, 1.86), (-1, 0.075, 1.86))]
        d = [t @ Vector((x * 0.64, -HALF + 0.12, z)) for x, z in ((-1, 1.64), (1, 1.64), (1, 1.88), (-1, 1.88))]
        front, rear = [L.point(p, bed) for p in c], [L.point(p, bed) for p in d]
        L.face(front, [at(SIGN, 0.2, 0.2), at(SIGN, 0.8, 0.2), at(SIGN, 0.8, 0.8), at(SIGN, 0.2, 0.8)])
        for k in range(4):
            L.face([rear[k], rear[(k + 1) % 4], front[(k + 1) % 4], front[k]], [at(SIGN, 0.5, 0.5)] * 4)
    return L


def ring(L, r0, r1, z, down, n, weights):
    """A glowing ring of `down` metres deep, hanging from z (or standing on it when negative)."""
    loops = [[L.point((r * math.cos(a), r * math.sin(a), h), weights) for a in (2 * math.pi * k / n for k in range(n))] for r, h in ((r0, z), (r0, z - down), (r1, z - down), (r1, z))]
    for a, b in zip(loops, loops[1:]):
        for k in range(n):
            q = [a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]]
            L.face(q if down > 0 else q[::-1], [at(LAMP, 0.3, 0.3), at(LAMP, 0.7, 0.3), at(LAMP, 0.7, 0.7), at(LAMP, 0.3, 0.7)])


def ball(L, c, r, n, m, weights, where, squash, rough=0.0, seed=0):
    rows = []
    for j in range(m + 1):
        b = math.pi * j / m
        row = []
        for k in range(1 if j in (0, m) else n):
            a = 2 * math.pi * k / n
            d = Vector((math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), -math.cos(b)))
            size = r * (1 + rough * noise.noise(d * 1.7 + Vector((seed * 3.7, 0, 0))))
            row.append(L.point(c + Vector((d.x, d.y, d.z * squash)) * size, weights))
        rows.append(row)
    for j in range(m):
        for k in range(n):
            a, b = rows[j], rows[j + 1]
            corners = [(a, k, k, j), (a, k + 1, k + 1, j), (b, k + 1, k + 1, j + 1), (b, k, k, j + 1)]
            ids, uvs = [], []
            for row, i, x, y in corners:
                v = row[i % len(row)]
                if v not in ids:
                    ids.append(v)
                    uvs.append(at(where, x / n, y / m, 0.06))
            if len(ids) > 2:
                L.face(ids, uvs)


# ---------------------------------------------------------------- animation
def armature(scene, bones):
    arm = bpy.data.objects.new("Kelp bones", bpy.data.armatures.new("Kelp bones"))
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    made = []
    for n, p, h in bones:
        e = arm.data.edit_bones.new(n)
        e.head, e.tail = h, h + Z * 0.3
        if p >= 0:
            e.parent = made[p]
        made.append(e)
    bpy.ops.object.mode_set(mode="POSE")
    for b in arm.pose.bones:
        b.rotation_mode = "XYZ" if not b.name.startswith("bubble") else "QUATERNION"
    return arm


def animate(arm, name, sway, flutter, bubbles):
    """A loop of FRAMES frames. Everything repeats a whole number of times in it, so the end meets the beginning."""
    if not arm.animation_data:
        arm.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    wave = lambda f, times, phase: math.sin(2 * math.pi * times * f / FRAMES + phase)
    for i, (_, _, _, ph) in enumerate(PLANTS):
        for j in range(JOINTS):
            stalk, leaf = arm.pose.bones[f"stalk{i}_{j}"], arm.pose.bones[f"leaf{i}_{j}"]
            lag = -0.75 * j       # the wave runs up the plant
            for f in range(0, FRAMES + 1, 16):
                strength = math.radians(sway) * (0.5 + 0.35 * j)
                turn = -1 if j >= 3 else 1        # an S: what the lower half leans, the upper half takes back
                stalk.rotation_euler = (turn * strength * (wave(f, 2, ph + lag) + 0.4 * wave(f, 3, ph * 2 + lag)), turn * strength * (wave(f, 2, ph * 1.3 + 1.4 + lag) + 0.4 * wave(f, 5, ph + lag)),
                                        strength * 0.8 * wave(f, 1, ph + j))
                stalk.keyframe_insert("rotation_euler", frame=f)
                k = math.radians(flutter)
                leaf.rotation_euler = (k * wave(f, 3, ph + j * 1.9) + 0.4 * k * wave(f, 5, j), k * wave(f, 4, ph * 1.6 + j * 1.3), k * 1.3 * wave(f, 2, ph + j * 0.8))
                leaf.keyframe_insert("rotation_euler", frame=f)
    rnd = random.Random(11)
    for i in range(BUBBLES):
        b = arm.pose.bones[f"bubble{i}"]
        a, r, start, times = rnd.uniform(0, 7), rnd.uniform(0.08, 0.80), rnd.random(), rnd.choice((4, 5, 6))
        spin, wide = rnd.uniform(0, 7), rnd.uniform(0.015, 0.04)
        for f in range(0, FRAMES + 1, STEP) if bubbles else (0, FRAMES):
            t = (start + times * f / FRAMES) % 1
            up = (WATER_TOP - 0.05 - BED) * t
            # nothing to see in the frames before and after it starts again at the bottom, or it would streak down
            one = times * STEP / FRAMES * 1.01
            size = max(0, min(1, (t - one) * 14, (1 - one - t) * 60)) * (0.6 + 0.4 * t) if bubbles else 0
            b.location = Vector((r * math.cos(a) + wide * math.sin(spin + t * 23), up, -(r * math.sin(a) + wide * math.cos(spin + t * 19))))
            b.scale = [max(size, 0.001)] * 3
            b.keyframe_insert("location", frame=f)
            b.keyframe_insert("scale", frame=f)
    return act


def studio(scene, middle, reach, view=(0.62, -0.93, 0.42), lens=85, far=2.35):
    cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    cam.data.lens = lens
    v = Vector(view).normalized()
    cam.location = middle + v * reach * far
    cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def lights(scene, middle, reach):
    for w, power, spread in (((-0.5, -1.1, 0.9), 30, 0.6), ((1.2, -0.2, 0.5), 20, 0.7), ((0.1, 0.4, 1.3), 20, 0.7)):
        li = bpy.data.lights.new("Light", "AREA")
        li.energy, li.size = power * reach * reach, spread * reach
        o = bpy.data.objects.new("Light", li)
        o.location = middle + Vector(w) * reach * 1.3
        o.rotation_euler = (-Vector(w)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(o)
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    for n in world.node_tree.nodes:
        if n.type == "BACKGROUND":
            n.inputs[0].default_value, n.inputs[1].default_value = (0.5, 0.55, 0.62, 1), 0.55
    scene.world = world


def shoot(scene, path, w, h):
    r = scene.render
    r.engine, r.film_transparent, r.resolution_x, r.resolution_y, r.resolution_percentage = "BLENDER_EEVEE", True, w, h, 100
    r.image_settings.file_format, r.image_settings.color_mode, r.filepath = "PNG", "RGBA", path
    scene.view_settings.view_transform = "Standard"
    bpy.ops.render.render(write_still=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps, scene.frame_start, scene.frame_end = FPS, 0, FRAMES
    textures = os.path.join(CONTENT, "Textures")
    for d in (WORK, textures):
        os.makedirs(d, exist_ok=True)

    lods, counts, desks = [], [], []
    for i, detail in enumerate((2, 1, 0)):
        p = Part()
        base(p, detail), tower(p, detail), clear(p, detail)
        me = finish(f"{NAME}_LOD{i}", p.mesh("farm"))
        lods.append(place(scene, me.name, me, {"SECTION": "Farm"}))
        counts.append(len(me.polygons))
        me = finish(f"Terminal_LOD{i}", terminal(detail))
        desks.append(place(scene, me.name, me, {"SECTION": "Terminal"}))
    frame = place(scene, "Scaffold", finish("Scaffold", scaffold()), {"GROUP": "Scaffold"})
    bent = [place(scene, o.name + "_bent", deformed(o.data, o.name + "_bent"), {"SECTION": "Farm"}) for o in lods[:2]]
    for sub, suffix, sets in (("NonFractured", "", [[o, d] for o, d in zip(lods, desks)]), ("Fractured", "_Fractured", [[o, d, frame] for o, d in zip(lods, desks)]), ("Deformed", "_Deformed", [[o, d] for o, d in zip((bent[0], bent[1], lods[2]), desks)])):
        for i, objects in enumerate(sets):
            export(os.path.join(WORK, "fbx", sub, NAME + suffix + (f"_LOD{i}" if i else "") + ".fbx"), objects)
    co = np.array([v.co for v in lods[0].data.vertices])
    print("BLOCK triangles", counts, "scaffold", len(frame.data.polygons), "box", gf.G(co).min(0).round(4), gf.G(co).max(0).round(4))

    maps = paint_life()
    gf.write_dds(os.path.join(textures, LIFE + "_nr.dds"), maps["nr"], False)
    for s in ("on", "night", "off"):
        gf.write_dds(os.path.join(textures, f"{LIFE}_{s}_cm.dds"), maps["cm_" + s], True)
        gf.write_dds(os.path.join(textures, f"{LIFE}_{s}_add.dds"), maps["add_" + s], False)
    # Water: the colour is what it adds to the picture (the shader wants it multiplied by the opacity), the last map's alpha its opacity.
    flat = lambda *c: np.tile(np.array(c, F), (16, 16, 1))
    gf.write_dds(os.path.join(textures, "FarmWater_cm.dds"), flat(0.10, 0.30, 0.31, 0), True)
    gf.write_dds(os.path.join(textures, "FarmWater_nr.dds"), flat(0.498, 0.498, 1, 0.06), False)
    gf.write_dds(os.path.join(textures, "FarmWater_add.dds"), flat(1, 0, 0, 0.26), False)

    on = life_material(maps, "on")
    bones = skeleton()
    life = [grow(d).build(scene, f"{LIFE}_LOD{i}", on) for i, d in enumerate((2, 1, 0))]
    # keep unused bones' groups harmless in the far model: every group is a bone's name
    print("LIFE bones", len(bones), "triangles", [sum(len(p.vertices) - 2 for p in o.data.polygons) for o in life])
    gf.write_mesh(os.path.join(WORK, LIFE + ".mesh"), bones, life)
    arm = armature(scene, bones)
    clips = [("grow", animate(arm, "grow", 1.25, 7.0, True), FRAMES), ("rest", animate(arm, "rest", 0.45, 2.2, False), FRAMES)]
    bpy.ops.object.mode_set(mode="OBJECT")
    gf.write_animation(os.path.join(CONTENT, LIFE + ".anim"), scene, arm, bones, clips, STEP, FPS)
    for o in life:
        m = o.modifiers.new("Bones", "ARMATURE")
        m.object = arm

    # does anything poke through the glass, at any time?
    arm.animation_data.action = clips[0][1]
    arm.animation_data.action_slot = clips[0][1].slots[0]
    worst, high = 0, 0
    for f in range(0, FRAMES, 24):
        scene.frame_set(f)
        e = life[0].evaluated_get(bpy.context.evaluated_depsgraph_get())
        c = np.empty(len(e.data.vertices) * 3, F)
        e.data.vertices.foreach_get("co", c)
        c = c.reshape(-1, 3) - np.array(PLACE)
        c = c[(c[:, 2] > BED + 0.02) & (c[:, 2] < 6.9)]
        worst, high = max(worst, np.linalg.norm(c[:, :2], axis=1).max()), max(high, c[:, 2].max())
    print(f"REACH {worst:.3f} m of {WATER_R} (water), highest point {high:.3f} of {WATER_TOP}")

    for o in scene.objects:
        o.hide_render = o not in (lods[0], desks[0], life[0])
        o.hide_set(o not in (lods[0], desks[0], life[0], arm))
    middle = PLACE + Vector((0, 0, TOP / 2))
    lights(scene, middle, 8)
    preview = os.path.join(WORK, "preview")
    os.makedirs(preview, exist_ok=True)
    cam = studio(scene, middle, 8)
    shots = [("whole", (0.62, -0.93, 0.42), middle, 8, 2.35, 40, 560, 900), ("tube", (0.5, -0.9, 0.12), middle + Z * 1.0, 4, 2.35, 200, 620, 900), ("under", (0.5, -0.8, -0.75), middle - Z * 2.2, 3.4, 2.35, 0, 700, 700), ("top", (0.5, -0.8, 0.75), middle + Z * 2.6, 3.0, 2.35, 100, 700, 700),
             ("terminal", (0.25, -0.95, 0.12), middle + Vector((0, -1.2, -2.15)), 2.0, 2.35, 40, 800, 700)]
    for name, view, target, reach, far, f, w, h in shots:
        v = Vector(view).normalized()
        cam.location, cam.rotation_euler = target + v * reach * far, (-v).to_track_quat("-Z", "Y").to_euler()
        scene.frame_set(f)
        shoot(scene, os.path.join(preview, name + ".png"), w, h)
    for state in ("night", "off"):      # the last view again, without sun and without power
        life[0].data.materials[0] = life_material(maps, state)
        shoot(scene, os.path.join(preview, f"terminal_{state}.png"), 800, 700)
    life[0].data.materials[0] = on
    v = Vector((0.62, -0.93, 0.50)).normalized()
    cam.location, cam.rotation_euler = middle + v * 8 * 2.45, (-v).to_track_quat("-Z", "Y").to_euler()
    scene.frame_set(40)
    shoot(scene, os.path.join(preview, "icon.png"), 200, 200)
    img = bpy.data.images.load(os.path.join(preview, "icon.png"))
    px = np.array(img.pixels[:], F).reshape(200, 200, 4)[::-1]
    open(os.path.join(WORK, "icon.raw"), "wb").write(np.clip(np.round(px * 255), 0, 255).astype(np.uint8).tobytes())
    bpy.data.images.remove(img)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.dirname(os.path.abspath(__file__)), NAME + ".blend"))


main()

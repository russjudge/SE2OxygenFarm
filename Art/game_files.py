"""Textures and files for the game: BC7 textures, skinned meshes and animations. Runs inside Blender.
Blender's axes (z up) become the game's (y up) in G()."""
import struct
import bpy
import numpy as np

F = np.float32


def _hash(ix, iy, iz):
    n = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791)
    n = (n ^ (n >> 13)) * 1274126177 & 0x7FFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF).astype(F) / 65535.0


def noise(p):
    i = np.floor(p).astype(np.int64)
    f = (p - i).astype(F)
    f = f * f * (3 - 2 * f)
    x, y, z = i[..., 0], i[..., 1], i[..., 2]
    fx, fy, fz = f[..., 0], f[..., 1], f[..., 2]
    def lx(a, b): return a + (b - a) * fx
    a = lx(_hash(x, y, z), _hash(x + 1, y, z))
    b = lx(_hash(x, y + 1, z), _hash(x + 1, y + 1, z))
    c = lx(_hash(x, y, z + 1), _hash(x + 1, y, z + 1))
    d = lx(_hash(x, y + 1, z + 1), _hash(x + 1, y + 1, z + 1))
    e = a + (b - a) * fy
    g = c + (d - c) * fy
    return e + (g - e) * fz


def fbm(p, octaves=3):
    r, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        r = r + noise(p * (2 ** o) + o * 17.3) * amp
        tot += amp
        amp *= 0.5
    return r / tot


def bc7(img):
    """BC7 mode 6: one line of colours per 4 x 4 block, 16 steps, alpha included."""
    H, W = img.shape[:2]
    px = np.clip(np.round(img * 255), 0, 255).astype(F)
    if H < 4 or W < 4:
        px = np.pad(px, ((0, max(0, 4 - H)), (0, max(0, 4 - W)), (0, 0)), 'edge'); H, W = px.shape[:2]
    bl = px.reshape(H // 4, 4, W // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    mean = bl.mean(1, keepdims=True); d = bl - mean
    ax = np.ptp(bl, axis=1) + 1e-3
    cov = np.einsum('nij,nik->njk', d, d)
    for _ in range(5):
        ax = np.einsum('njk,nk->nj', cov, ax) + 1e-6 * ax
        ax /= np.linalg.norm(ax, axis=1, keepdims=True) + 1e-9
    pr = np.einsum('nij,nj->ni', d, ax)
    e = np.stack([mean[:, 0] + ax * pr.min(1)[:, None], mean[:, 0] + ax * pr.max(1)[:, None]], 1)
    e = np.clip(e, 0, 255)
    best, bp, be = None, None, None
    for P in (0, 1):
        q = np.clip(np.round((e - P) / 2), 0, 127)
        err = ((q * 2 + P - e) ** 2).sum(2)
        if best is None:
            best, bp, be = err, np.full(err.shape, P), q
        else:
            c = err < best; bp = np.where(c, P, bp); be = np.where(c[..., None], q, be)
    ends = be * 2 + bp[..., None]
    w = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], F) / 64
    dv = ends[:, 1] - ends[:, 0]
    t = np.einsum('nij,nj->ni', bl - ends[:, :1], dv) / ((dv ** 2).sum(1)[:, None] + 1e-6)
    ix = np.abs(np.clip(t, 0, 1)[..., None] - w).argmin(-1).astype(np.uint64)
    sw = ix[:, 0] > 7
    ix[sw] = 15 - ix[sw]; be[sw] = be[sw][:, ::-1]; bp[sw] = bp[sw][:, ::-1]
    be = be.astype(np.uint64); bp = bp.astype(np.uint64)
    lo = np.full(len(bl), 64, np.uint64); hi = np.zeros(len(bl), np.uint64)
    pos = 7
    for c in range(4):
        for k in range(2):
            lo |= be[:, k, c] << np.uint64(pos)
            pos += 7
    lo |= bp[:, 0] << np.uint64(63)
    hi |= bp[:, 1]
    pos = 1
    for i in range(16):
        hi |= ix[:, i] << np.uint64(pos)
        pos += 3 if i == 0 else 4
    return np.stack([lo, hi], 1).astype('<u8').tobytes()


def write_dds(path, img, srgb):
    H, W = img.shape[:2]
    data, n, im = b'', 0, img.astype(F)
    while True:
        data += bc7(im); n += 1
        if min(im.shape[:2]) <= 1:
            break
        im = (im[::2, ::2] + im[1::2, ::2] + im[::2, 1::2] + im[1::2, 1::2]) / 4
    hd = struct.pack('<4s7I44x', b'DDS ', 124, 0xA1007, H, W, H * W, 1, n)
    hd += struct.pack('<2I4s5I', 32, 4, b'DX10', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x401008, 0, 0, 0, 0)
    hd += struct.pack('<5I', 99 if srgb else 98, 3, 0, 1, 0)
    open(path, 'wb').write(hd + data)


def G(v):     # Blender axes -> the game's (y up, forward is -z)
    v = np.asarray(v)
    return np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)


def write_mesh(path, bones, lods):
    """bones: (name, parent, head) in Blender's axes. lods: meshes with vertex groups named after the bones."""
    with open(path, 'wb') as f:
        f.write(struct.pack('<2i', len(bones), len(lods)))
        for n, p, h in bones:
            s = n.encode(); f.write(struct.pack('<i', len(s)) + s + struct.pack('<i3f', p, *G(h)))
        for o in lods:
            me = o.data
            me.calc_loop_triangles(); me.calc_tangents(uvmap='UV')

            def get(col, attr, n, dt=F):
                x = np.empty(len(col) * n, dt); col.foreach_get(attr, x); return x.reshape(-1, n) if n > 1 else x
            co, li = get(me.vertices, 'co', 3), get(me.loops, 'vertex_index', 1, np.int32)
            nrm, tan = get(me.corner_normals, 'vector', 3), get(me.loops, 'tangent', 3)
            uv, sign = get(me.uv_layers['UV'].uv, 'vector', 2), get(me.loops, 'bitangent_sign', 1)
            tris = get(me.loop_triangles, 'loops', 3, np.int32)
            bad = np.linalg.norm(tan, axis=1) < 1e-4
            if bad.any():
                alt = np.cross(nrm[bad], [0.3, 0.5, 0.81]); tan[bad] = alt / np.linalg.norm(alt, axis=1, keepdims=True)
            index = {g.index: next(i for i, b in enumerate(bones) if b[0] == g.name) for g in o.vertex_groups}
            W = np.zeros((len(co), len(bones)), F)
            for v in me.vertices:
                for g in v.groups:
                    W[v.index, index[g.group]] = g.weight
            order = np.argsort(-W, 1)[:, :4]
            w4 = np.take_along_axis(W, order, 1); w4 /= w4.sum(1, keepdims=True)
            uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
            # the game's sideways axis is cross(T, N), the opposite of Blender's: the normal maps have their green turned round for it
            row = np.concatenate([G(co[li]), G(nrm), G(tan), np.ones((len(li), 1), F), uv, order[li].astype(F), w4[li]], 1).astype('<f4')
            key = np.concatenate([li[:, None], np.round(row[:, 3:12] * 200).astype(np.int32)], 1)
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            idx = inv.reshape(-1)[tris][:, [0, 2, 1]].astype('<i4')      # the game winds its triangles clockwise
            f.write(struct.pack('<2i', len(first), idx.size)); f.write(row[first].tobytes()); f.write(idx.tobytes())


def write_animation(path, scene, arm, bones, actions, step, fps):
    """Every bone's place, turn and size in the model's own space, for every `step`-th frame.
    actions: (name, action, frames); the last frame is the same as the first."""
    from mathutils import Matrix
    inverse = [np.linalg.inv(np.array(arm.data.bones[n].matrix_local)) for n, _, _ in bones]
    with open(path, 'wb') as f:
        f.write(struct.pack('<2if', len(bones), len(actions), fps / step))
        for name, act, frames in actions:
            arm.animation_data.action = act
            if act.slots:
                arm.animation_data.action_slot = act.slots[0]
            s = name.encode(); f.write(struct.pack('<i', len(s)) + s + struct.pack('<i', frames // step + 1))
            for fr in range(0, frames + 1, step):
                scene.frame_set(fr)
                for i, (b, _, h) in enumerate(bones):
                    D = np.array(arm.pose.bones[b].matrix) @ inverse[i]
                    size = np.linalg.norm(D[:3, 0])
                    q = Matrix(D[:3, :3] / max(size, 1e-6)).to_quaternion()
                    f.write(struct.pack('<8f', *G((D @ np.append(h, 1))[:3]), q.x, q.z, -q.y, q.w, size))

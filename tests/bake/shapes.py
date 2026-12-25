#!/usr/bin/env python3
# shapes.py DIR: surfaces that are hard to cut into clusters, as GLB files.
# Rounded, so that they are the same wherever they are made.
import json, math, os, random, struct, sys
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
def glb(name, at, tris, out=None, uv=None):
    b = b''; acc = []; views = []; attr = {}
    def col(kind, comp, rows, fmt):
        nonlocal b
        raw = b''.join(struct.pack(fmt, *r) for r in rows); views.append({'buffer': 0, 'byteOffset': len(b), 'byteLength': len(raw)}); b += raw
        a = {'bufferView': len(views) - 1, 'componentType': comp, 'count': len(rows), 'type': kind}
        acc.append(a); return len(acc) - 1
    attr['POSITION'] = col('VEC3', 5126, at, '<3f'); p = struct.unpack(f'<{len(at) * 3}f', b)
    acc[0]['min'] = [min(p[i::3]) for i in range(3)]; acc[0]['max'] = [max(p[i::3]) for i in range(3)]
    if out: attr['NORMAL'] = col('VEC3', 5126, out, '<3f')
    if uv: attr['TEXCOORD_0'] = col('VEC2', 5126, uv, '<2f')
    ix = col('SCALAR', 5125, [(x,) for t in tris for x in t], '<I')
    j = json.dumps({'asset': {'version': '2.0'}, 'buffers': [{'byteLength': len(b)}], 'bufferViews': views, 'accessors': acc, 'meshes': [{'primitives': [{'attributes': attr, 'indices': ix}]}]}).encode()
    j += b' ' * (-len(j) % 4)
    open(f'{d}/{name}.glb', 'wb').write(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(b)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(b), 0x004E4942) + b)
def grid(n, m, f):
    v = [f(x / n, y / m) for y in range(m + 1) for x in range(n + 1)]; t = []
    for y in range(m):
        for x in range(n): a = y * (n + 1) + x; t += [(a, a + 1, a + n + 2), (a, a + n + 2, a + n + 1)]
    return v, t
def ball(u, v):
    a, b = u * 2 * math.pi, v * math.pi; r = 1 + .1 * math.sin(5 * a) * math.sin(4 * b) if 0 < v < 1 else 1
    p = (0.0, r if v == 0 else -r, 0.0) if v in (0, 1) else (r * math.cos(a if u < 1 else 0) * math.sin(b), r * math.cos(b), r * math.sin(a if u < 1 else 0) * math.sin(b)); return tuple(round(x, 5) for x in p), (u, v)
v, t = grid(96, 60, ball); at = [p for p, _ in v]
unit = lambda p: tuple(round(x / math.hypot(*p), 5) for x in p)
glb('ball', at, t, [unit(p) for p in at], [q for _, q in v])                       # a seam, poles of many, triangles of no size
glb('edges', [at[x] for q in t for x in q], [(i, i + 1, i + 2) for i in range(0, len(t) * 3, 3)])  # no corner shared
glb('tiny', [tuple(x * 1e-6 for x in p) for p in at], t); glb('vast', [tuple(x * 1e30 for x in p) for p in at], t)
v, t = grid(80, 80, lambda u, v: (u, round(.1 * math.sin(9 * u) * math.cos(7 * v), 5), v)); glb('field', v, t)
glb('flat', [(x, 0, z) for x, _, z in v], t)
r = random.Random(4); v = []; t = []
for _ in range(900):
    p = [r.uniform(-1, 1) for _ in range(3)]; q = [x + r.uniform(-.2, .2) for x in p]; n = len(v)
    v += [p, q, [x + .01 for x in q], [x + .01 for x in p]]; t += [(n, n + 1, n + 2), (n, n + 2, n + 3)]
glb('straws', v, t)
v = [(0, 0, 0)] + [(round(math.cos(i / 500), 5), round(math.sin(i / 500), 5), i * 1e-4) for i in range(3000)]; glb('fan', v, [(0, i, i + 1) for i in range(1, 3000)])
v = [(0, 0, 0), (0, 0, 1)] + [(round(math.cos(i), 5), round(math.sin(i), 5), .5) for i in range(3000)]; glb('book', v, [(0, 1, i) for i in range(2, 3002)])  # one edge, 3,000 triangles
glb('point', [(1, 2, 3)] * 50, [(i % 50, (i * 7) % 50, (i * 11) % 50) for i in range(1000)])
v = [tuple(r.uniform(-1, 1) for _ in range(3)) for _ in range(300)]; glb('noise', v, [tuple(r.randrange(300) for _ in range(3)) for _ in range(4000)])
glb('twice', *(lambda v, t: (v, t + t + [(c, b, a) for a, b, c in t]))(*grid(20, 20, lambda u, v: (u, u * v, v))))

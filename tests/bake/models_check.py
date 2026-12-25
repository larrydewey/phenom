#!/usr/bin/env python3
# models_check.py FROM TO [ONLY]: how far each baked model is from its file. Reads
# both itself (numpy only): where nodes stand, where corners lie and face, which
# joints hold them, and where clips put the skin at each of the file's times. Says
# the worst of each, and fails on what no eye would forgive.
import json, os, struct, sys
import numpy as np
def cbor(b):                                            # what engine/save.resid writes
    p = 1; o = {}; n = b[0] & 31
    if b[0] >> 5 != 5: raise SystemExit('no map')
    def head(p):
        k = b[p] & 31; w = {24: 1, 25: 2, 26: 4, 27: 8}.get(k, 0)
        return b[p] >> 5, (int.from_bytes(b[p + 1:p + 1 + w], 'big') if w else k), p + 1 + w
    if n == 24: n = b[1]; p = 2
    for _ in range(n):
        _, k, p = head(p); name = b[p:p + k].decode(); p += k
        m, v, p = head(p)
        if m == 1: v = -1 - v
        if m == 6: _, k, p = head(p); o[name] = np.frombuffer(b, {64: 'u1', 78: '<i4', 79: '<i8', 85: '<f4'}[v], k // {64: 1, 78: 4, 79: 8, 85: 4}[v], p); p += k
        else: o[name] = v
    assert p == len(b); return o
class File:
    def __init__(s, path):
        b = open(path, 'rb').read()
        if path.endswith('.glb'):
            n = struct.unpack('<I', b[12:16])[0]; s.j = json.loads(b[20:20 + n]); s.bin = b[28 + n:]
        else: s.j = json.loads(b); s.bin = open(os.path.join(os.path.dirname(path), s.j['buffers'][0]['uri']), 'rb').read()
    def col(s, i):
        a = s.j['accessors'][i]; v = s.j['bufferViews'][a['bufferView']]
        t = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}[a['componentType']]
        k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]; z = np.dtype(t).itemsize * k
        at = v.get('byteOffset', 0) + a.get('byteOffset', 0); st = v.get('byteStride', z)
        r = np.lib.stride_tricks.as_strided(np.frombuffer(s.bin, 'u1', st * (a['count'] - 1) + z, at), (a['count'], z), (st, 1))
        r = np.ascontiguousarray(r).view(t).reshape(a['count'], k)
        return r / float(np.iinfo(np.dtype(t)).max) if a.get('normalized') else r
def mat(t, q, s):
    x, y, z, w = np.moveaxis(q, -1, 0); m = np.zeros(q.shape[:-1] + (4, 4)); m[..., 3, 3] = 1
    m[..., 0, 0] = 1 - 2 * (y * y + z * z); m[..., 0, 1] = 2 * (x * y - z * w); m[..., 0, 2] = 2 * (x * z + y * w)
    m[..., 1, 0] = 2 * (x * y + z * w); m[..., 1, 1] = 1 - 2 * (x * x + z * z); m[..., 1, 2] = 2 * (y * z - x * w)
    m[..., 2, 0] = 2 * (x * z - y * w); m[..., 2, 1] = 2 * (y * z + x * w); m[..., 2, 2] = 1 - 2 * (x * x + y * y)
    m[..., :3, :3] *= s[..., None, :]; m[..., :3, 3] = t; return m
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-30)
def world(local, up, order):
    w = [None] * len(local)
    for i in order: w[i] = local[i] if up[i] < 0 else w[up[i]] @ local[i]
    return w
def way(w):
    u = ((w & 65535) - 32768.) / 32767; v = (((w >> 16) & 65535) - 32768.) / 32767; z = 1 - abs(u) - abs(v)
    s = lambda a: np.where(a < 0, -1., 1.)
    return unit(np.stack([np.where(z < 0, (1 - abs(v)) * s(u), u), np.where(z < 0, (1 - abs(u)) * s(v), v), z], -1))
def lerp(when, to, t, turn, jump):
    k = np.clip(np.searchsorted(when, t, 'right') - 1, 0, len(when) - 1); n = np.minimum(k + 1, len(when) - 1)
    f = np.where(n > k, (t - when[k]) / np.maximum(when[n] - when[k], 1e-12), 0).clip(0, 1)[:, None]; a, b = to[k], to[n]
    if jump: return a
    if turn == 0: return a * (1 - f) + b * f
    d = (a * b).sum(-1, keepdims=True); b = np.where(d < 0, -b, b); d = abs(d).clip(0, 1)
    if turn == 1: return unit(a * (1 - f) + b * f)      # as the game will
    h = np.arccos(d); s = np.sin(h); far = d < .9995    # as glTF says
    with np.errstate(all='ignore'): return unit(np.where(far, a * np.sin((1 - f) * h) / s + b * np.sin(f * h) / s, a * (1 - f) + b * f))
def check(path, l):
    g = File(path); j = g.j; bad = []; say = {}
    ns = j.get('nodes', []); up = [-1] * len(ns)
    for i, n in enumerate(ns):
        for c in n.get('children', []): up[c] = i
    order = []; todo = [i for i in range(len(ns)) if up[i] < 0]
    while todo: i = todo.pop(); order.append(i); todo += ns[i].get('children', [])
    def trs(n):
        if 'matrix' in n: return None
        return [np.array(n.get(k, d), float) for k, d in (('translation', (0, 0, 0)), ('rotation', (0, 0, 0, 1)), ('scale', (1, 1, 1)))]
    rest = [trs(n) for n in ns]; local = [np.array(n['matrix'], float).reshape(4, 4).T if r is None else mat(r[0], unit(r[1]), r[2]) for n, r in zip(ns, rest)]
    w0 = world(local, up, order)
    # the file's node i went to at[i]: deeper ones later, else in order
    depth = [0] * len(ns)
    for i in order: depth[i] = 0 if up[i] < 0 else depth[up[i]] + 1
    at = [0] * len(ns)
    for k, i in enumerate(sorted(range(len(ns)), key=lambda i: (depth[i], i))): at[i] = k
    N = l['nodes'].reshape(-1, 3); S = l['stands'].reshape(-1, 10).astype(float); n1 = len(N); M = mat(S[:, :3], S[:, 3:7], S[:, 7:])
    w1 = world(list(M), list(N[:, 0]), range(n1))
    say['nodes'] = max([abs(w0[i] - w1[at[i]]).max() / max(1e-9, abs(w0[i]).max()) for i in range(len(ns))] + [0])
    if say['nodes'] > 1e-4: bad.append('nodes')
    # corners
    P = l['place'].view('u4').reshape(-1, 2).astype(int); grid = np.stack([P[:, 0] & 65535, P[:, 0] >> 16, P[:, 1] & 65535], 1) * float(l['step'][0]) + l['low']; side = np.where(P[:, 1] >> 16 & 1, -1, 1)
    L = l['lean'].reshape(-1, 2).astype(int); out, along = way(L[:, 0]), way(L[:, 1]); F = l['surfaces'].reshape(-1, 6); k = 0
    say['grid'] = float(l['step'][0]); say.update(corner=0, normal=0, along=0, side=0, weight=0); angle = lambda a, b: np.degrees(np.arccos((unit(a) * unit(b)).sum(-1).clip(-1, 1)))
    surf = []
    for mi, m in enumerate(j.get('meshes', [])):
        for q in m['primitives']:
            a = q['attributes']; s = F[k]; k += 1; r = slice(s[2], s[2] + s[3]); p = g.col(a['POSITION'])
            pick = np.arange(len(p)) if 'NORMAL' in a else (g.col(q['indices'])[:, 0] if 'indices' in q else np.arange(len(p)))
            surf.append((mi, r, pick, q))
            if s[0] != mi or s[3] != len(pick): bad.append('surface'); continue
            say['corner'] = max(say['corner'], abs(grid[r] - p[pick]).max() / say['grid'])
            if 'NORMAL' in a:
                n = g.col(a['NORMAL']).astype(float); ok = np.linalg.norm(n, axis=1) > .5
                if ok.any(): say['normal'] = max(say['normal'], angle(n, out[r])[ok].max())
            if 'TANGENT' in a:
                n = g.col(a['TANGENT']).astype(float); ok = np.linalg.norm(n[:, :3], axis=1) > .5
                if ok.any(): say['along'] = max(say['along'], angle(n[:, :3], along[r])[ok].max()); say['side'] = max(say['side'], (np.sign(n[:, 3]) != side[r])[ok].mean())
            if 'JOINTS_0' in a and 'JOINTS_1' not in a:
                W = l['weights'][r].view('u4')[:, None] >> np.array([0, 8, 16, 24]) & 255; J = l['joints'].view('u4').reshape(-1, 2)[r]; J = np.stack([J[:, 0] & 65535, J[:, 0] >> 16, J[:, 1] & 65535, J[:, 1] >> 16], 1)
                nj = len(j['skins'][next(n['skin'] for n in ns if n.get('mesh') == mi and 'skin' in n)]['joints']) if any(n.get('mesh') == mi and 'skin' in n for n in ns) else 1 + int(g.col(a['JOINTS_0']).max())
                X = np.zeros((len(p), nj)); Y = X.copy(); i = np.arange(len(p))[:, None]; w = g.col(a['WEIGHTS_0']).astype(float)[pick]; np.add.at(X, (i, g.col(a['JOINTS_0'])[pick].astype(int)), w / np.maximum(w.sum(1, keepdims=True), 1e-9)); np.add.at(Y, (i, J.astype(int)), W / 255)
                say['weight'] = max(say['weight'], abs(X - Y)[w.sum(1) > 0].max() if (w.sum(1) > 0).any() else 0)
    if say['corner'] > .51 or say['normal'] > .02 or say['along'] > .02 or say['side'] > 0 or say['weight'] > .0062: bad.append('corners')
    # clips, on some corners of each skin (or mesh) and at some of the file's times
    rng = np.random.default_rng(1); probes = []
    for i, n in enumerate(ns):
        if 'mesh' not in n: continue
        for mi, r, pick, q in surf:
            if mi != n['mesh']: continue
            c = rng.choice(len(pick), min(60, len(pick)), False); a = q['attributes']; p = np.c_[g.col(a['POSITION'])[pick[c]].astype(float), np.ones(len(c))]
            if 'skin' in n and 'WEIGHTS_0' in a:
                sk = j['skins'][n['skin']]; ib = np.moveaxis(g.col(sk['inverseBindMatrices']).astype(float).reshape(-1, 4, 4), 1, 2) if 'inverseBindMatrices' in sk else np.eye(4)[None].repeat(len(sk['joints']), 0)
                for s in range(4):
                    J = g.col(a['JOINTS_0'])[pick[c], s].astype(int); w = g.col(a['WEIGHTS_0'])[pick[c], s] > .01
                    for x in np.unique(J[w]): probes.append((sk['joints'][x], (ib[x] @ p[w & (J == x)].T).T))
            else: probes.append((i, p))
    if len(probes) > 400: probes = [probes[i] for i in rng.choice(len(probes), 400, False)]
    T = l['tracks'].reshape(-1, 5); R = l['ranges'].reshape(-1, 6).astype(float); K = l['keys'].view('u4').astype(np.int64); C = l['clips'].reshape(-1, 2); say.update(skin=0, before=0, after=len(K) * 4)
    for ci, clip in enumerate(j.get('animations', [])):
        last = float(l['lasts'][ci]); old = {}; new = {}; times = set()
        for ch in clip['channels']:
            s = clip['samplers'][ch['sampler']]; a = g.col(s['input'])[:, 0].astype(float); b = g.col(s['output']).astype(float); say['before'] += a.nbytes // 2 + b.nbytes // 2
            if ch['target']['path'] != 'weights': old[ch['target']['node'], 'trs'.index(ch['target']['path'][0])] = a, b, s.get('interpolation') == 'STEP'; times |= set(a[rng.choice(len(a), min(4, len(a)), False)])
        for t in range(C[ci][0], C[ci][0] + C[ci][1]):
            node, what, ways, frm, many = T[t]
            if what % 4 == 3: continue
            k = K[frm:frm + many * 2].reshape(-1, 2); b = (k[:, 0] >> 16) << 32 | k[:, 1]; when = (k[:, 0] & 65535) * last / 65535
            if what % 4 == 1:
                big = b >> 45; v = np.stack([(b >> 30 & 32767), (b >> 15 & 32767), b & 32767], 1); v = (v - 16384) / 16383 * .5 ** .5; z = np.sqrt((1 - (v * v).sum(1)).clip(0)); o = np.zeros((many, 4))
                for i in range(4): m = big == i; o[m, i] = z[m]; o[np.ix_(m, [x for x in range(4) if x != i])] = v[m]
                v = o
            else: v = np.stack([b >> 32, b >> 16 & 65535, b & 65535], 1) * R[t][3:] + R[t][:3]
            new[node, what % 4] = when, v, what > 3
        ts = np.array(sorted(times)); ts = ts[rng.choice(len(ts), min(12, len(ts)), False)] if len(ts) else ts
        if not len(ts) or not probes: continue
        def pose(tr, base, up, order, turn):
            loc = [None] * len(up)
            for i in range(len(up)):
                x = [lerp(*tr[i, k][:2], ts, turn if k == 1 else 0, tr[i, k][2]) if (i, k) in tr else None for k in range(3)]
                if all(y is None for y in x): loc[i] = base[i][None].repeat(len(ts), 0); continue
                d = [S[i, :3], S[i, 3:7], S[i, 7:]] if up is not UP else rest[i]
                x = [np.broadcast_to(d[k], (len(ts), len(d[k]))) if x[k] is None else x[k] for k in range(3)]; loc[i] = mat(x[0], unit(x[1]), x[2])
            return world(loc, up, order)
        UP = up; a = pose(old, local, up, order, 2); b = pose(new, M, list(N[:, 0]), range(n1), 1)
        for i, p in probes: say['skin'] = max(say['skin'], np.linalg.norm(((a[i] - b[at[i]]) @ p.T)[:, :3], axis=1).max())
    if say['skin'] > .001: bad.append('clips')
    return bad, say
if __name__ == '__main__':
    src, to = sys.argv[1:3]; only = sys.argv[3] if len(sys.argv) > 3 else ''; n = wrong = 0; worst = {}
    for line in open(f'{to}/names'):
        f, r = line.rstrip('\n').split('\t'); k = r.split(' ')
        if k[0] != 'model' or only not in f: continue
        bad, say = check(f'{src}/{f}', cbor(open(f'{to}/{k[1]}', 'rb').read())); n += 1; wrong += bool(bad)
        for x, v in say.items():
            if x in ('before', 'after'): worst[x] = worst.get(x, 0) + v
            elif v > worst.get(x, (0, ''))[0]: worst[x] = (float(v), f)
        if bad: print(f, *bad, {k: round(float(v), 6) for k, v in say.items()}, flush=True)
    print(f'{n} models, {wrong} wrong'); print(*worst.items(), sep='\n'); sys.exit(wrong > 0)

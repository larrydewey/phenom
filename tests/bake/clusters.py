#!/usr/bin/env python3
# clusters.py CLUSTER FILES: the clusters of each model hold together: the
# finest are the surface, triangle for triangle; none is too large; what stands
# in for a group is coarser and its ball holds the group's; and whatever an eye
# picks from anywhere has no crack: every open edge lies on an open edge of the
# surface or between spots of one. With SUMS=file, what was written must have the
# sums in it (SUMS_WRITE=1 makes them).
import collections, hashlib, os, random, struct, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
def read(b):
    p = 0; out = []
    while p < len(b):
        na, nt, nc = struct.unpack_from('<III', b, p); p += 12
        at = struct.unpack_from(f'<{na}f', b, p); p += 4 * na
        t = struct.unpack_from(f'<{nt}i', b, p); p += 4 * nt; cs = []
        for _ in range(nc):
            k, n = struct.unpack_from('<II', b, p); p += 8
            c = struct.unpack_from(f'<{k}i', b, p); p += 4 * k
            q = b[p:p + n]; p += n
            f = struct.unpack_from('<14f', b, p); p += 56
            cs.append(([c[x] for x in q], k, f[:4], f[4], f[5:9], f[9], f[10:14]))
        out.append((at, t, cs))
    return out
def rims(tris, spot):
    e = collections.Counter()
    for i in range(0, len(tris), 3):
        a, b, c = (spot[x] for x in tris[i:i + 3])
        if a != b and b != c and c != a:
            for x, y in ((a, b), (b, c), (c, a)): e[min(x, y), max(x, y)] += 1
    return {k for k, n in e.items() if n % 2}
dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(a[:3], b[:3])) ** .5
def check(at, t, cs):
    bad = []; ids = {}; pts = [at[i:i + 3] for i in range(0, len(at), 3)]
    spot = [ids.setdefault(p, len(ids)) for p in pts]
    tri = lambda q: sorted(tuple(q[i:i + 3]) for i in range(0, len(q), 3))
    if collections.Counter(tri(t)) - collections.Counter(tri([x for c in cs if c[3] == 0 and c[4] == c[2] for x in c[0]])): bad.append('the finest are not the surface')
    for q, k, ball, off, lod, up, ul in cs:
        if k > 128 or len(q) > 372 or not q: bad.append('size')
        if any(dist(pts[x], ball) > ball[3] * 1.00001 + 1e-6 for x in q): bad.append('ball')
        if up >= 0 and (up < off or dist(lod, ul) + lod[3] > ul[3] * 1.00001 + 1e-6): bad.append('order')
    was = {x for e in rims(t, spot) for x in e}; r = random.Random(1); least = len(t)
    size = max([c[6][3] for c in cs] + [c[2][3] for c in cs] + [1e-9])
    for n in range(12):
        eye = [r.uniform(-3, 3) * size for _ in range(3)]; k = 10 ** r.uniform(-4, 0)
        far = lambda b: max(dist(eye, b) - b[3], 1e-9)
        if n == 0: far = lambda b: 1; k = 1e30
        pick = [x for c in cs if c[3] / far(c[4]) <= k and (c[5] < 0 or c[5] / far(c[6]) > k) for x in c[0]]
        if any(x not in was or y not in was for x, y in rims(pick, spot)): bad.append(f'a crack ({n})')
        least = min(least, len(pick))
    return bad, least
def one(f):
    with tempfile.NamedTemporaryFile() as o:
        s = time.time(); p = subprocess.run([tool, f, o.name], capture_output=True, text=True); s = time.time() - s
        if p.returncode: return f, [p.stdout + p.stderr], 0, 0, 0, s
        b = o.read(); x = read(b)
    bad = []; left = 0; sums[os.path.basename(f)] = hashlib.sha256(b).hexdigest()[:32]
    for a in x: b, l = check(*a); bad += b; left += l
    return f, sorted(set(bad)), sum(len(a[1]) for a in x) // 3, sum(len(a[2]) for a in x), left // 3, s
if __name__ == '__main__':
    tool = os.path.abspath(sys.argv[1]); n = 0; sums = {}
    with ThreadPoolExecutor(2) as p:
        for f, bad, t, c, l, s in p.map(one, sys.argv[2:]):
            n += bool(bad)
            if bad or '-v' in os.environ.get('CLUSTERS', ''): print(f'{f[-45:]}: {t} triangles, {c} clusters, coarsest {l}, {s:.1f} s', *bad[:5])
    if 'SUMS' in os.environ:
        now = ''.join(f'{k} {v}\n' for k, v in sorted(sums.items()))
        if 'SUMS_WRITE' in os.environ: open(os.environ['SUMS'], 'w').write(now)
        if now != open(os.environ['SUMS']).read(): n += 1; print('other bytes than', os.environ['SUMS'], now, sep='\n')
    print(f'{len(sys.argv) - 2} models, {n} wrong'); sys.exit(n > 0)

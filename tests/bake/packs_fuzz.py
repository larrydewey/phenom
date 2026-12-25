#!/usr/bin/env python3
# packs_fuzz.py READ DIR [ROUNDS [SEED]]: the packs in DIR, damaged at random: at
# any byte, and at the numbers of their columns. The game's readers may refuse
# one or read it; they may not stop, hang, or use more than a set amount of
# memory. A model that is read must hold together, looked at from outside.
import os, random, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from models_check import cbor
import numpy as np
read, dir_ = sys.argv[1:3]; rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 40; seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
packs = {}                                              # the smallest few of each kind
for f in sorted(os.listdir(dir_), key=lambda f: (os.path.getsize(f'{dir_}/{f}'), f)):
    if len(f) == 64: b = open(f'{dir_}/{f}', 'rb').read(); packs.setdefault(b[2:20], []).append(b)
packs = [b for k in packs.values() for b in k[:3]]
ODD = [0, 1, -1, 2, 3, 23, 24, 255, 256, 65535, 65536, 2**24 - 1, 2**24, 2**31 - 1, -2**31, 0x7f800000, 0x7fc00000 - 2**32, 0x3f800000]
def columns(b):                                         # where the numbers of each are, and how wide
    o = []; p = 2 if b[0] & 31 == 24 else 1
    def head(p): k = b[p] & 31; w = {24: 1, 25: 2, 26: 4, 27: 8}.get(k, 0); return b[p] >> 5, int.from_bytes(b[p + 1:p + 1 + w], 'big') if w else k, p + 1 + w
    while p < len(b):
        _, k, p = head(p); p += k; m, v, q = head(p)
        if m == 6: _, k, q = head(q); o.append((q, k, {64: 1, 79: 8}.get(v, 4))); q += k
        else: o.append((p, 1, 1))
        p = q
    return o
def spoil(r, b):
    c = [x for x in columns(b) if x[1]]; b = bytearray(b); k = r.randrange(4)
    if k == 0: b[r.randrange(len(b))] ^= 1 << r.randrange(8)
    elif k == 1: i = r.randrange(len(b)); del b[i:i + r.choice((1, 4, 10**9))]
    else:
        for _ in range(r.choice((1, 1, 1, 2, 4))):
            at, n, w = r.choice(c); i = at + r.randrange(max(1, n // w)) * w; old = int.from_bytes(b[i:i + w], 'little', signed=True)
            b[i:i + w] = (r.choice(ODD + [old + 1, old - 1, old * 2]) & (1 << w * 8) - 1).to_bytes(w, 'little')
    return bytes(b)
def holds(l):                                           # what every reader after the first relies on
    n = len(l['place']) // 2; s = l['surfaces'].reshape(-1, 6); c = l['clusters'].reshape(-1, 4); t = l['tris']
    assert ((s[:, 2:] >= 0).all() and (s[:, 2] + s[:, 3] <= n).all() and (s[:, 4] + s[:, 5] <= len(c)).all() and (s[:, 1] < len(l['matters']) // 32).all()), 'surfaces'
    for x in s:
        for k in c[x[4]:x[4] + x[5]]:
            q = t[k[2]:k[2] + k[3]]; m = l['named'][k[0]:k[0] + k[1]]
            assert len(q) == k[3] and len(m) == k[1] and all(((q >> i & 255) < k[1]).all() for i in (0, 8, 16)) and ((m >= x[2]) & (m < x[2] + x[3])).all(), 'clusters'
    o = l['nodes'].reshape(-1, 3); assert (o[:, 0] < np.arange(len(o))).all() and (o[:, 2] < len(l['skins']) // 2).all(), 'nodes'
    k = l['skins'].reshape(-1, 2); assert (k[:, 0] + k[:, 1] <= len(l['bones'])).all() and (l['bones'] < len(o)).all() and len(l['into']) == 16 * len(l['bones']), 'skins'
    for _, m, z in o:
        for x in s:
            if m >= 0 and z >= 0 and x[0] == m and len(l['joints']): assert (l['joints'].view('<u2').reshape(-1, 4)[x[2]:x[2] + x[3]] < k[z, 1]).all(), 'joints'
    a = l['tracks'].reshape(-1, 5); w = np.where(a[:, 1] % 4 == 3, 1 + a[:, 2], 2); assert (a[:, 0] < len(o)).all() and (a[:, 3] + a[:, 4] * w <= len(l['keys'])).all() and len(l['ranges']) == 6 * len(a), 'tracks'
    h = l['shapes'].reshape(-1, 3); assert (h[:, 1] + h[:, 2] <= len(l['moved']) // 4).all() and (h[:, 0] < len(s)).all(), 'shapes'
    m = l['matters'].reshape(-1, 32)[:, 4::4]; assert (m < len(l['textures']) // 32).all(), 'materials'
    for name, v in l.items(): assert getattr(v, 'dtype', None) != np.dtype('<f4') or np.isfinite(v).all(), name
def turn(i):
    r = random.Random(seed * 100003 + i); bad = []; good = 0
    with tempfile.TemporaryDirectory() as d:
        made = [spoil(r, r.choice(packs)) for _ in range(60)]
        for k, b in enumerate(made): open(f'{d}/{k}', 'wb').write(b)
        try: p = subprocess.run([read] + [f'{d}/{k}' for k in range(len(made))], capture_output=True, text=True, timeout=60, env=dict(os.environ, RESID_MEM_LIMIT='400'))
        except subprocess.TimeoutExpired: return 0, [f'round {i}: it hangs']
        said = p.stdout.splitlines()
        if p.returncode or len(said) != len(made): return 0, [f'round {i}, file {len(said)}: exit {p.returncode} {p.stderr[-300:]}']
        for k, x in enumerate(said):
            if '\tgood' not in x: continue
            good += 1
            if x.endswith('good model'):
                try: holds(cbor(made[k]))
                except (AssertionError, IndexError, ValueError) as e: bad.append(f'round {i}, file {k}: read, but its {e} are wrong')
    return good, bad
with ThreadPoolExecutor(4) as t: got = list(t.map(turn, range(rounds)))
bad = [b for _, x in got for b in x]
print(*bad[:20], sep='\n') if bad else None
print(f'{rounds * 60} damaged packs, {sum(g for g, _ in got)} read, {len(bad)} wrong'); sys.exit(bool(bad))

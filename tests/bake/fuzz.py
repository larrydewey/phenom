#!/usr/bin/env python3
# fuzz.py LOOK [ROUNDS [SEED]]: the files in files/, damaged at random. The
# reader may refuse what it gets or read it; it may not stop, hang, or use
# more than a set amount of memory.
import copy, json, os, random, struct, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__)) + '/files/'
look = sys.argv[1]; rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 40; seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
files = [f for f in sorted(os.listdir(here)) if not f.endswith(('.bin', '.gltf'))]
ODD = [0, -1, 1, 2, 3, 255, 65535, 65536, 2**31 - 1, 2**31, 2**32, 2**53, 2**63 - 1, 2**64, -2**63, 1.5, 1e308, 1e-300, '', 'a', None, True, [], {}, [0], [[]], 5126, 5121]
def spoil(r, b):
    b = bytearray(b)
    for _ in range(r.choice((1, 1, 2, 5, 20))):
        k = r.randrange(5); i = r.randrange(len(b)) if b else 0
        if not b: break
        if k == 0: b[i] = r.randrange(256)
        elif k == 1: b[i] ^= 1 << r.randrange(8)
        elif k == 2: del b[i:i + r.choice((1, 4, 100, 10**9))]
        elif k == 3: b[i:i] = bytes(r.randrange(256) for _ in range(r.choice((1, 2, 30))))
        else: b[i:i + 2] = r.choice((b'\0\0', b'\xff\xff', b'\xff\xd9', b'\xff\xc4', b'\x7f\xff'))
    return bytes(b)
def places(v, o):
    for k in (v if isinstance(v, dict) else range(len(v))):
        o.append((v, k))
        if isinstance(v[k], (dict, list)): places(v[k], o)
    return o
def one(n):
    r = random.Random(n); f = r.choice(files); b = open(here + f, 'rb').read(); k = r.random()
    if f.endswith('.glb') and k < .8:
        # the text read and one or more of its values changed, so that it gets past the JSON
        l = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + l]); d = b[28 + l:]
        for _ in range(r.choice((1, 1, 1, 2, 4))):
            o, key = r.choice(places(j, []))
            if r.random() < .2: del o[key]
            else: o[key] = copy.deepcopy(r.choice(ODD + [r.randrange(300), r.choice(places(j, []))[1]]))
            if not j: break
        t = json.dumps(j).encode(); return b'glTF' + struct.pack('<III', 2, 28 + len(t) + len(d), len(t)) + b'JSON' + t + struct.pack('<I', len(d)) + b'BIN\0' + d
    if f.endswith('.png') and k < .8:
        # damage below the check sums, which are then made right
        o = b[:8]; at = 8
        while at + 12 <= len(b):
            n = struct.unpack('>I', b[at:at + 4])[0]; t = b[at + 4:at + 8]; x = b[at + 8:at + 8 + n]; at += 12 + n
            if r.random() < .3: x = zlib.compress(spoil(r, zlib.decompress(x))) if t == b'IDAT' and r.random() < .5 and f != 'stored.png' else spoil(r, x)
            o += struct.pack('>I', len(x)) + t + x + struct.pack('>I', zlib.crc32(t + x))
        return o
    if f.endswith('.ogg') and k < .8:
        o = b''; at = 0
        while at + 27 <= len(b):
            s = b[at + 27:at + 27 + b[at + 26]]; e = at + 27 + len(s) + sum(s); h = b[at:at + 27]; x = b[at + 27:e]; at = e
            if r.random() < .3:
                q = spoil(r, x[len(s):]); x = (s if len(q) >= sum(s) or r.random() < .1 else s[:-1]) + (q + bytes(sum(s)))[:sum(s)]
            if r.random() < .05: h = h[:5] + spoil(r, h[5:18] + bytes(30))[:13] + h[18:]
            x = h[:22] + bytes(4) + h[26:] + x; o += x[:22] + struct.pack('<I', crc(x)) + x[26:]
        return o
    if f.endswith('.svg') and k < .8:
        t = b.decode()
        for _ in range(r.choice((1, 2, 6))): i = r.randrange(len(t)); t = t[:i] + r.choice(('M', 'z', 'a', 'S', 't', ' ', '-', '.', '1e6', '1e999', '999999', '0', '"', '<', '/>', '<path d="', '<circle r="1"/>', '1' * 50, 'e')) + t[i + r.choice((0, 1, 3, 30)):]
        return t.encode()
    return spoil(r, b)
STEP = []
for i in range(256):
    c = i << 24
    for _ in range(8): c = (c << 1 ^ (0x04c11db7 if c >> 31 else 0)) & 0xffffffff
    STEP.append(c)
def crc(b):
    c = 0
    for x in b: c = (c << 8 & 0xffffffff) ^ STEP[c >> 24 ^ x]
    return c
def batch(n):
    with tempfile.TemporaryDirectory() as tmp:
        fs = []
        for i in range(100):
            fs.append(f'{tmp}/{i}'); open(fs[-1], 'wb').write(one(seed * 10**6 + n * 100 + i))
        try: p = subprocess.run([look] + fs, capture_output=True, timeout=300, env={**os.environ, 'RESID_MEM_LIMIT': '1500'})
        except subprocess.TimeoutExpired: return [f'batch {n} hangs'], 0
        done = p.stdout.count(b'\t'); no = p.stdout.count(b'\trefused')
        if p.returncode == 0 and done == 100: return [], no
        keep = os.path.join(tempfile.gettempdir(), f'bake-fuzz-{seed}-{n}'); open(keep, 'wb').write(open(fs[min(done, 99)], 'rb').read())
        return [f'exit {p.returncode} at {keep} or the one before: {p.stderr.decode()[-300:]}'], no
with ThreadPoolExecutor(os.cpu_count()) as p: rs = list(p.map(batch, range(rounds)))
for e, _ in rs:
    for x in e: print(x)
print(f'{rounds * 100} damaged files, {sum(n for _, n in rs)} refused, {sum(len(e) for e, _ in rs)} batches failed')
sys.exit(1 if any(e for e, _ in rs) else 0)

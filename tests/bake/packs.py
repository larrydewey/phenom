#!/usr/bin/env python3
# packs.py PACK [--write]: pictures packed for the GPU, and their smaller
# copies, are the same bytes as packs.txt says, on any machine. --write makes
# that list again; before that, see that packs_check.py is content.
import hashlib, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
pack = os.path.abspath(sys.argv[1]).split(); os.chdir(os.path.dirname(os.path.abspath(__file__)))
FILES = ['stored.png', 'j444_37x29.jpg', 'p6_8.png', 'p4_8.png', 'p0_8.png', 'j444_1x1.jpg', 'j411.jpg']
WAYS = ['bc7', 'bc7-slow', 'bc5', 'bc5-slow', 'astc', 'astc-slow', 'astcn', 'astcn-slow', 'mips-colour', 'mips-normal', 'mips-number', 'mips-leaf']
def one(x):
    with tempfile.NamedTemporaryFile() as o:
        p = subprocess.run(pack + [x[0], 'files/' + x[1], o.name], capture_output=True, text=True)
        return f'{x[0]} {x[1]} {hashlib.sha256(o.read()).hexdigest()[:32] if p.returncode == 0 else "failed: " + p.stdout + p.stderr[-200:]}'
with ThreadPoolExecutor(os.cpu_count()) as p: got = list(p.map(one, [(w, f) for w in WAYS for f in FILES]))
if '--write' in sys.argv: open('packs.txt', 'w').write('\n'.join(got) + '\n')
want = open('packs.txt').read().split('\n')[:-1]
bad = [(a, b) for a, b in zip(got, want) if a != b]
for a, b in bad: print(f'now {a}\nwas {b}')
print(f'{len(got)} packed, {len(bad)} otherwise'); sys.exit(1 if bad or len(got) != len(want) else 0)

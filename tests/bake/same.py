#!/usr/bin/env python3
# same.py LOOK: every file in files/ read as want.txt says. Curves may differ
# in their last bits and sounds by a millionth; all else must be the same.
import array, os, subprocess, sys, tempfile
def alike(a, b):
    if a == b: return True
    a = a.split(); b = b.split()
    if 'icon' not in a[:2] or len(a) != len(b): return False
    def near(x, y):
        try: return abs(float(x) - float(y)) <= 2e-4 * max(1, abs(float(y)) / 100)
        except ValueError: return x == y
    return all(near(x, y) for x, y in zip(a, b))
def heard(look, f):
    with tempfile.NamedTemporaryFile() as o:
        subprocess.run([look, 'heard', f, o.name], check=True); a = array.array('f'); a.frombytes(o.read()); return a
if __name__ == '__main__':
    look = os.path.abspath(sys.argv[1]); os.chdir(os.path.dirname(os.path.abspath(__file__)))
    want = [l for l in open('want.txt').read().split('\n') if l]; fs = [l.split('\t')[0] for l in want if '\t' in l]
    p = subprocess.run([look] + fs, capture_output=True, text=True); got = p.stdout.split('\n'); k = bad = 0; last = ''
    for l in want:
        if l.startswith('heard'):
            a = heard(look, last); off, *b = [float(v) for v in l.split()[1:]]; _, _, ways, _, n = got[k - 1].split()
            # ffmpeg may leave out the last block
            if len(a) != int(ways) * int(n) or not 0 <= len(a) - 61 * len(b) + 60 <= 2048 or any(abs(a[61 * i] - v) > off for i, v in enumerate(b)): bad += 1; print(f'{last} sounds otherwise')
            continue
        last = l.split('\t')[0]
        if k >= len(got) or not alike(got[k], l): bad += 1; print(f'read {got[k][:400] if k < len(got) else p.stderr[-400:]}\nwant {l[:400]}')
        k += 1
    print(f'{len(fs)} files, {bad} read otherwise'); sys.exit(1 if bad else 0)

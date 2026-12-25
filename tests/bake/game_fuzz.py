"""game_fuzz.py BAKE SHOW PACKS N: damages the packs of the tables and scenes in
PACKS, and the files they are made of; the game's readers and the baker answer
each time, with what it is or why it is none."""
import os, random, shutil, subprocess, sys, tempfile
bake, show, packs, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game")
rnd = random.Random(20261225)
names = dict(l.rstrip("\n").split("\t") for l in open(packs + "/names"))
pack = lambda f: packs + "/" + names[f].split(" ")[1]

def damaged(b, text):
    b = bytearray(b)
    if not text and rnd.random() < 0.6:
        # the values themselves, behind all that says what the file is
        for _ in range(rnd.choice([1, 1, 2, 4])): b[rnd.randrange(110, len(b))] = rnd.choice([0, 1, 2, 3, 255, 128, 127, rnd.randrange(256)])
        return bytes(b)
    for _ in range(rnd.choice([1, 1, 1, 2, 5])):
        i, how = rnd.randrange(len(b)), rnd.randrange(5)
        if how == 0: b[i] = rnd.choice(b'{}[]",:.=-0129eE\n #;()|&<>' if text else bytes([0, 1, 255, 128, 127, 2]))
        elif how == 1: b[i] ^= 1 << rnd.randrange(8)
        elif how == 2: del b[i:i + rnd.randrange(1, 9)]
        elif how == 3: b[i:i] = b[i:i + rnd.randrange(1, 40)] * rnd.choice([1, 1, 2, 30])
        else: del b[i:]
        if not b: b = bytearray(b"0")
    return bytes(b)
def run(*a):
    p = subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, env={"RESID_MEM_LIMIT": "1000"})
    return p.returncode, p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")

bad = good = 0
with tempfile.TemporaryDirectory() as t:
    rows = open(pack("data/rows.resid"), "rb").read()
    scene = open(pack("scenes/vale.toml"), "rb").read()
    files = []
    for i in range(n):
        files.append(f"{t}/{i}"); open(files[-1], "wb").write(damaged(rows, False))
    code, out = run(show, "each", *files)
    lines = out.splitlines()
    if code != 0 or len(lines) != n or not all(l == "good" or l.startswith("none: ") for l in lines): bad += 1; print("tables:", code, out[-300:])
    good += lines.count("good")
    files = []
    for i in range(n):
        files.append(f"{t}/{i}"); open(files[-1], "wb").write(damaged(scene, False))
    code, out = run(show, pack("data/rows.resid"), *files)
    said = sum(l.startswith(("none: ", "scene ")) for l in out.splitlines())
    if code != 0 or said != n: bad += 1; print("scenes:", code, said, out[-300:])
    shutil.copytree(here, t + "/g"); os.remove(t + "/g/data/rows_read.resid"); os.remove(t + "/g/show.resid")
    sources = ["data/rows.resid", "data/ores.json", "data/gems.json", "data/world.json", "scenes/vale.toml", "scenes/houses/cottage.toml"]
    for i in range(n):
        f = sources[i % len(sources)]
        was = open(f"{here}/{f}", "rb").read()
        b = damaged(was, True)
        open(f"{t}/g/{f}", "wb").write(b)
        code, out = run(bake, t + "/g", t + "/to", "only=data")
        last = (out.splitlines() or [""])[-1]
        # it bakes, or something is refused, and each line says in which file
        fine = code == 0 and last == "1 baked, 0 refused" or code == 0 and last == "3 baked, 0 refused" or code == 1 and all(l.startswith(("data/", "scenes/")) for l in out.splitlines()[:-1]) and len(out.splitlines()) > 1
        if not fine or "RegionError" in out or "limit" in out or "abort" in out: bad += 1; print(f, code, out[-300:]); open(f"/tmp/bad.{i}", "wb").write(b) if os.environ.get("KEEP") else 0
        open(f"{t}/g/{f}", "wb").write(was)
print(f"{n * 3} damaged, {bad} wrong")
sys.exit(1 if bad else 0)

#!/usr/bin/env python3
# check.py LOOK DIR: every picture and model below DIR, and every picture
# inside a model, as the baker reads it against numpy's and Pillow's reading (and ffmpeg's
# and fontTools').
import os, struct, subprocess, sys, tempfile, time, json, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ref, same
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor

def inside(f, to):
    b=open(f,'rb').read(); l=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+l]); d=b[28+l:]; o=[]
    for i in j.get('images',[]):
        if 'bufferView' not in i: continue
        v=j['bufferViews'][i['bufferView']]; at=v.get('byteOffset',0); x=d[at:at+v['byteLength']]
        n=to+'/'+hashlib.sha1(x).hexdigest(); open(n,'wb').write(x); o.append(n)
    return o
def run(c): return subprocess.run([sys.argv[1]]+c,capture_output=True,text=True)
def heard(f):
    a=ref.np.array(same.heard(sys.argv[1],f)); b=ref.samples(f); n=min(len(a),len(b)); return float(abs(a[:n]-b[:n]).max()) if n else 0.0
def one(f):
    try: return ref.look(f)
    except Exception as e: return f'{f}: the reference failed: {e!r}\n'
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        fs=[os.path.join(d,n) for d,_,ns in os.walk(sys.argv[2]) for n in ns if n.lower().endswith(('.png','.jpg','.jpeg','.glb','.gltf','.hdr','.ttf','.ogg','.svg'))]
        fs=sorted(set(fs+[x for f in fs if f.endswith('.glb') for x in inside(f,tmp)]),key=lambda f:-os.path.getsize(f))
        t=time.time()
        with ThreadPoolExecutor(os.cpu_count()) as p: got=list(p.map(lambda f:run([f]),fs))
        t=time.time()-t
        with ProcessPoolExecutor(os.cpu_count()) as p: want=list(p.map(one,fs,chunksize=4))
        bad=[(f,g,w) for f,g,w in zip(fs,got,want) if g.returncode or not same.alike(g.stdout,w)]
        for f,g,w in bad[:4]:
            a=g.stdout.split('\n'); b=w.split('\n'); k=next((i for i in range(min(len(a),len(b))) if a[i]!=b[i]),-1)
            print(f'{f}: exit {g.returncode} {g.stderr[:200]}\n  read {a[k][:400]}\n  want {b[k][:400]}')
        print(f'{len(fs)-len(bad)} of {len(fs)} files read the same, in {t:.1f} s')
        oggs=[f for f in fs if f.endswith('.ogg')]
        with ThreadPoolExecutor(os.cpu_count()) as p: off=max(p.map(heard,oggs),default=0)
        if oggs: print(f'{len(oggs)} sounds, no sample off by more than {off:.1e}')
        sys.exit(1 if bad or off>1e-6 else 0)

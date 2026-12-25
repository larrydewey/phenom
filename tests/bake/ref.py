# What the baker's readers should make of a file, by numpy, Pillow,
# fontTools and ffmpeg: the text `look` prints. Needs them; the suite itself does not (want.txt is kept).
import hashlib, io, json, os, struct, subprocess
import numpy as np
from PIL import Image

T={5120:'<i1',5121:'<u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'};W={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}
bit=lambda x:struct.unpack('<I',struct.pack('<f',x))[0]
bits=lambda v:','.join(str(bit(x)) for x in v)
def s(a):
    if a is None or a.size==0: return '-'
    return f'{a.size}:{hashlib.sha256(a.tobytes()).hexdigest()[:16]}'
def model(f):
    b=open(f,'rb').read()
    if b[:4]==b'glTF':
        l=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+l]);d=b[28+l:]
    else: j=json.loads(b);d=open(os.path.dirname(f)+'/'+j['buffers'][0]['uri'],'rb').read()
    def acc(i,fl):
        if i is None: return None
        a=j['accessors'][i];v=j['bufferViews'][a['bufferView']];t=np.dtype(T[a['componentType']]);w=W[a['type']];sz=t.itemsize*w
        o=v.get('byteOffset',0)+a.get('byteOffset',0);st=v.get('byteStride') or sz
        x=np.ndarray((a['count'],w),t,d,o,(st,t.itemsize)).copy()
        if fl and t.kind!='f': x=np.maximum(x.astype('f8')/np.iinfo(t).max,-1).astype('<f4')
        return x.astype('<f4') if fl else x.astype('<u4')
    out=[];ends=[];n=0
    for m,me in enumerate(j.get('meshes',[])):
        for p in me['primitives']:
            A=p['attributes'];g=A.get;at=acc(g('POSITION'),1);c=len(at);tint=acc(g('COLOR_0'),1)
            if tint is not None and tint.shape[1]==3: tint=np.hstack([tint,np.ones((c,1),'<f4')])
            tr=acc(p.get('indices'),0)
            if tr is None: tr=np.arange(c,dtype='<u4')
            uv='';k=0
            while f'TEXCOORD_{k}' in A: uv+=s(acc(A[f'TEXCOORD_{k}'],1))+' ';k+=1
            js=[acc(A[x],0) for x in sorted(A) if x.startswith('JOINTS')];ws=[acc(A[x],1) for x in sorted(A) if x.startswith('WEIGHTS')]
            sh=''.join(s(acc(t.get('POSITION'),1))+'/'+s(acc(t.get('NORMAL'),1))+' ' for t in p.get('targets',[]))
            out.append(f"part {m} {p.get('material',-1)} {c} at {s(at)} out {s(acc(g('NORMAL'),1))} along {s(acc(g('TANGENT'),1))} uv {uv}tint {s(tint)} joints {s(np.concatenate(js) if js else None)} weights {s(np.concatenate(ws) if ws else None)} tris {s(tr)} shapes {sh}");n+=1
        ends.append(n)
    out.insert(0,f"{f}\tmodel [{', '.join(map(str,ends))}]")
    ns=j.get('nodes',[]);up=[-1]*len(ns)
    for i,x in enumerate(ns):
        for k in x.get('children',[]): up[k]=i
    for i,x in enumerate(ns):
        st=x.get('matrix') or x.get('translation',[0,0,0])+x.get('rotation',[0,0,0,1])+x.get('scale',[1,1,1])
        out.append(f"node {x.get('name','')} | {up[i]} {x.get('mesh',-1)} {x.get('skin',-1)} {bits(st)}")
    E={10497:0,33071:1,33648:2}
    def pic(o,k):
        t=o.get(k)
        if t is None: return '-'
        x=j['textures'][t['index']];sa=j['samplers'][x['sampler']] if 'sampler' in x else {};r=t.get('extensions',{}).get('KHR_texture_transform',{})
        return f"{x['source']}/{r.get('texCoord',t.get('texCoord',0))}/{E[sa.get('wrapS',10497)]}{E[sa.get('wrapT',10497)]}/{bits(r.get('offset',[0,0])+r.get('scale',[1,1])+[r.get('rotation',0)])}"
    q=lambda b:str(bool(b)).lower()
    for m in j.get('materials',[]):
        X=m.get('extensions',{});e=lambda n:X.get('KHR_materials_'+n,{});go='KHR_materials_pbrSpecularGlossiness' in X;o=e('pbrSpecularGlossiness');r=m.get('pbrMetallicRoughness',{});sp=e('specular')
        F=np.float32;gl=[float(F(a)*F(e('emissive_strength').get('emissiveStrength',1))) for a in m.get('emissiveFactor',[0,0,0])]
        out.append(' '.join(['matter',m.get('name',''),'|',q(go),bits(o.get('diffuseFactor',[1]*4) if go else r.get('baseColorFactor',[1]*4)),pic(o,'diffuseTexture') if go else pic(r,'baseColorTexture'),
            str(bit(r.get('metallicFactor',1))),str(bit(r.get('roughnessFactor',1))),pic(r,'metallicRoughnessTexture'),
            bits((o.get('specularFactor',[1]*3)+[o.get('glossinessFactor',1)]) if go else sp.get('specularColorFactor',[1]*3)+[sp.get('specularFactor',1)]),pic(o,'specularGlossinessTexture') if go else pic(sp,'specularTexture'),
            pic(m,'normalTexture'),str(bit(m.get('normalTexture',{}).get('scale',1))),pic(m,'occlusionTexture'),str(bit(m.get('occlusionTexture',{}).get('strength',1))),bits(gl),pic(m,'emissiveTexture'),
            str({'OPAQUE':0,'MASK':1,'BLEND':2}[m.get('alphaMode','OPAQUE')]),str(bit(m.get('alphaCutoff',.5))),q(m.get('doubleSided')),q('KHR_materials_unlit' in X),str(bit(e('clearcoat').get('clearcoatFactor',0))),str(bit(e('transmission').get('transmissionFactor',0))),str(bit(e('ior').get('ior',1.5)))]))
    for k in j.get('skins',[]):
        out.append(f"skin {k.get('name','')} | {k['joints']} {s(acc(k['inverseBindMatrices'],1)[:len(k['joints'])])}")
    for c in j.get('animations',[]):
        ts=[]
        for h in c['channels']:
            t=h['target'];a=c['samplers'][h['sampler']]
            if 'node' not in t: continue
            w=acc(a['input'],1);v=acc(a['output'],1)
            ts.append(f"track {t['node']} {['translation','rotation','scale','weights'].index(t['path'])} {q(a.get('interpolation')=='STEP')} {v.size//w.size} {s(w)} {s(v)}")
        out.append(f"clip {c.get('name','')} | {len(ts)}");out+=ts
    for i in j.get('images',[]):
        if 'uri' in i: out.append(f"image {i['uri']} 0 0")
        else: v=j['bufferViews'][i['bufferView']];o=v.get('byteOffset',0);out.append(f"image  {o} {o+v['byteLength']}")
    return '\n'.join(out)+'\n'

def picture(b):
    i=Image.open(io.BytesIO(b))
    if i.mode=='P': i=i.convert('RGBA' if 'transparency' in i.info else 'RGB')
    if i.mode=='1': i=i.convert('L')
    return f'{i.width} {i.height} {len(i.getbands())} {hashlib.sha256(i.tobytes()).hexdigest()}'
def hdr(b):
    at=b.index(b'\n\n')+2;e=b.index(b'\n',at);_,h,_,w=b[at:e].split();h=int(h);w=int(w);p=e+1;o=np.zeros((h,w,4),'u1')
    for y in range(h):
        if not(8<=w<32768 and b[p:p+2]==b'\2\2'): o[y]=np.frombuffer(b[p:p+4*w],'u1').reshape(w,4);p+=4*w;continue
        p+=4
        for k in range(4):
            x=0
            while x<w:
                n=b[p]
                if n>128: o[y,x:x+n-128,k]=b[p+1];x+=n-128;p+=2
                else: o[y,x:x+n,k]=np.frombuffer(b[p+1:p+1+n],'u1');x+=n;p+=1+n
    return f'{w} {h} 4 {hashlib.sha256(o.tobytes()).hexdigest()}'
def font(f):
    from fontTools.ttLib import TTFont
    t=TTFont(f);g=t['glyf'];I=lambda v:s(np.array(v,'<i4'));names=t.getGlyphOrder();c=sorted((k,t.getGlyphID(v)) for k,v in t.getBestCmap().items());c=[x for x in c if x[1]]
    first=[];ends=[];xy=[];on=[]
    for n in names:
        first.append(len(ends));p,e,f_=g[n].getCoordinates(g);ends+=[len(on)+x+1 for x in e];xy+=[v for q in p for v in q];on+=[x&1 for x in f_]
    first.append(len(ends));h=t['hhea'];k=sorted(((t.getGlyphID(a),t.getGlyphID(b)),v) for (a,b),v in t['kern'].kernTables[0].kernTable.items()) if 'kern' in t else []
    return f"font {t['head'].unitsPerEm} {h.ascent} {h.descent} {h.lineGap} codes {I([x[0] for x in c])} {I([x[1] for x in c])} moves {I([t['hmtx'][n][0] for n in names])} rings {I(first)} {I(ends)} {s(np.array(xy,'<f4'))} {I(on)} pairs {I([x for q,_ in k for x in q])} {I([v for _,v in k])}"
def sound(f):
    # the clock may start past 0; the samples before it are there all the same
    v=json.loads(subprocess.run(['ffprobe','-v','error','-show_entries','stream=channels,sample_rate,duration_ts,start_pts','-of','json',f],capture_output=True,check=True).stdout)['streams'][0]
    return f"sound {v['channels']} {v['sample_rate']} {v['duration_ts']+v['start_pts']}"
def samples(f,by='vorbis'): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-c:a',by,'-i',f,'-f','f32le','-'],capture_output=True,check=True).stdout,'<f4')
def icon(f):
    import re
    from fontTools.svgLib.path import parse_path
    from fontTools.pens.recordingPen import RecordingPen
    t=open(f).read();v=re.search(r'viewBox="([^"]*)"',t)[1];o='icon '+v
    def ring(x,y,r): return f'M{x+r} {y}A{r} {r} 0 0 1 {x} {y+r}A{r} {r} 0 0 1 {x-r} {y}A{r} {r} 0 0 1 {x} {y-r}A{r} {r} 0 0 1 {x+r} {y}'
    shapes=[]
    for tag,a in re.findall(r'<(path|circle)\b([^>]*?)/?>',t):
        a=dict(re.findall(r'([\w-]+)="([^"]*)"',a.replace("'",'"')))
        if tag=='circle':
            x,y,r=float(a['cx']),float(a['cy']),float(a['r']);a['d']=ring(x,y,r);shapes.append(a)
            if a.get('stroke','none')!='none': w=float(a.get('stroke-width',1))/2;shapes.append({'fill':a['stroke'],'fill-rule':'evenodd','d':ring(x,y,r+w)+ring(x,y,r-w)})
        else: shapes.append(a)
    for a in shapes:
        c=a.get('fill','#000').lstrip('#')
        if c=='none': continue
        c=int(''.join(x*2 for x in c) if len(c)==3 else c,16)
        p=RecordingPen();parse_path(a['d'],p);ends=[];xy=[];s=q=None;n=0
        def line(e): xy.extend([(q[0]+(e[0]-q[0])*k,q[1]+(e[1]-q[1])*k) for k in(1/3,2/3)]+[e])
        def shut(z):
            if len(xy)>(ends[-1] if ends else 0)+1: ends.append(len(xy))
            elif xy and len(xy)==(ends[-1] if ends else 0)+1: xy.pop()
        for op,z in p.value:
            if op=='moveTo': shut(0);s=q=z[0];xy.append(s)
            elif op=='lineTo':
                if s==z[0] and 0<abs(q[0]-s[0])+abs(q[1]-s[1])<=1.5e-3: continue
                line(z[0]);q=z[0]
            elif op=='curveTo': xy.extend(z);q=z[-1]
            elif op=='qCurveTo': k,e=z;xy.extend([tuple(u+(w-u)*2/3 for u,w in zip(q,k)),tuple(u+(w-u)*2/3 for u,w in zip(e,k)),e]);q=e
            elif op=='closePath':
                if abs(q[0]-s[0])+abs(q[1]-s[1])>1.5e-3: line(s)
                q=s;shut(0)
            else: shut(0)
        shut(0)
        o+=f" layer {c} {str(a.get('fill-rule')=='evenodd').lower()} {len(ends)}"+''.join(f' {e}' for e in ends)+''.join(f' {float(u)}' for z in xy for u in z)
    return o
def look(f):
    b=open(f,'rb').read()
    if f.endswith('.svg'): return f'{f}\t{icon(f)}\n'
    if b[:4]==b'OggS': return f'{f}\t{sound(f)}\n'
    if b[:4] in(b'\0\1\0\0',b'true'): return f'{f}\t{font(f)}\n'
    if b[:6]==b'#?RADI': return f'{f}\t{hdr(b)}\n'
    return model(f) if b[:4]==b'glTF' or f.endswith('.gltf') else f'{f}\t{picture(b)}\n'

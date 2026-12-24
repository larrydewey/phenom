# What the baker's readers should make of a file, by numpy and Pillow: the text
# `look` prints. Needs both; the suite itself does not (want.txt is kept).
import hashlib, io, json, os, struct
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
def look(f):
    b=open(f,'rb').read()
    return model(f) if b[:4]==b'glTF' or f.endswith('.gltf') else f'{f}\t{picture(b)}\n'

#!/usr/bin/env python3
# packs_check.py PACK WAY FILES: how near a packed picture is to the picture,
# unpacked by texture2ddecoder, and what the encoders others use make of it at
# about the same pains (bc7enc in etcpak, astcenc). Needs those, numpy, Pillow.
import tempfile,sys,subprocess,time,struct,numpy as np,texture2ddecoder as T,etcpak
from PIL import Image
TMP=tempfile.mktemp();way=sys.argv[2]
for f in sys.argv[3:]:
    t=time.time();p=subprocess.run([sys.argv[1],way,f,TMP],check=True);t=time.time()-t
    b=open(TMP,'rb').read();w,h=struct.unpack('<II',b[:8]);b=b[8:]
    dec={'bc7':T.decode_bc7,'bc5':T.decode_bc5}.get(way[:3]) or (lambda b,w,h:T.decode_astc(b,w,h,4,4))
    d=np.frombuffer(dec(b,w,h),'u1').reshape(h,w,4)[...,[2,1,0,3]].astype(float)
    i=Image.open(f);ch=4 if 'A' in i.getbands() or 'transparency' in i.info else 3;a=np.asarray(i.convert('RGBA')).astype(float)
    if way[:3]=='bc5': ch=2
    if way[:5]=='astcn': d[...,1]=d[...,3]; ch=2
    ps=lambda d:10*np.log10(255**2/max(1e-9,((a-d)[...,:ch]**2).mean()))
    o=''
    if way[:3]=='bc7' and w%4==0 and h%4==0:
        P=etcpak.BC7CompressBlockParams();P.init_linear_weights();P.m_uber_level=4 if 'slow' in way else 0;P.m_max_partitions=64 if 'slow' in way else 0
        t2=time.time();e=etcpak.compress_bc7(a.astype('u1').tobytes(),w,h,P);t2=time.time()-t2
        o=f' | bc7enc {ps(np.frombuffer(T.decode_bc7(e,w,h),"u1").reshape(h,w,4)[...,[2,1,0,3]]):.2f} dB {w*h/1e6/t2:.1f} Mpix/s'
    if way[:4]=='astc':
        import astc_encoder as A
        c=A.ASTCConfig(A.ASTCProfile.LDR,4,4,1,60 if 'slow' in way else 10);X=A.ASTCContext(c);sw=A.ASTCSwizzle.from_str('RRRG' if way[:5]=='astcn' else 'RGBA');I=A.ASTCImage(A.ASTCType.U8,w,h,1,a.astype('u1').tobytes())
        t2=time.time();e=X.compress(I,sw);t2=time.time()-t2;z=np.frombuffer(T.decode_astc(e,w,h,4,4),'u1').reshape(h,w,4)[...,[2,1,0,3]].astype(float)
        if way[:5]=='astcn': z[...,1]=z[...,3]
        o=f' | astcenc {ps(z):.2f} dB {w*h/1e6/t2:.1f} Mpix/s'
    print(f'{f[-28:]} {w}x{h} {ch}: {ps(d):.2f} dB {w*h/1e6/t:.2f} Mpix/s'+o)

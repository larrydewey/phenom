#!/usr/bin/env python3
# whole.py DIR: small models that have everything the baker keeps, for models_check.py.
import json, os, struct, sys, zlib
import numpy as np
d = sys.argv[1]; os.makedirs(d + '/pics', exist_ok=True); r = np.random.default_rng(5)
def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b))
def png(a): h, w, k = a.shape; return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, {3: 2, 4: 6}[k], 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + y.tobytes() for y in a))) + chunk(b'IEND', b'')
def art(w, h, k): y, x = np.mgrid[:h, :w]; return np.stack([(128 + 100 * np.sin(x / (3 + i) + y / (5 - i)) + r.normal(0, 4, (h, w))).clip(0, 255) for i in range(k)], -1).astype('u1')
T = {'f': 5126, 'H': 5123, 'B': 5121, 'h': 5122, 'I': 5125}; W = {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4', 16: 'MAT4'}
class Made:
    def __init__(s): s.d = b''; s.j = {'asset': {'version': '2.0'}, 'accessors': [], 'bufferViews': []}
    def raw(s, x): s.d += b'\0' * (-len(s.d) % 4); s.j['bufferViews'].append({'buffer': 0, 'byteOffset': len(s.d), 'byteLength': len(x)}); s.d += x; return len(s.j['bufferViews']) - 1
    def col(s, a, norm=False):
        a = np.asarray(a); w = a.shape[1] if a.ndim > 1 else 1
        s.j['accessors'].append({'bufferView': s.raw(a.tobytes()), 'componentType': T[a.dtype.char], 'count': len(a), 'type': W[w], **({'normalized': True} if norm else {})}); return len(s.j['accessors']) - 1
    def glb(s): t = json.dumps(dict(s.j, buffers=[{'byteLength': len(s.d)}])).encode(); t += b' ' * (-len(t) % 4); b = s.d + b'\0' * (-len(s.d) % 4); return b'glTF' + struct.pack('<III', 2, 28 + len(t) + len(b), len(t)) + b'JSON' + t + struct.pack('<I', len(b)) + b'BIN\0' + b
f = lambda a: np.asarray(a, 'f4'); unit = lambda v: v / np.linalg.norm(v, axis=-1, keepdims=True)
def tube(n, m, far=0.):     # along y from 0 to 2; every corner on its own spot, uv round and up
    a, y = np.meshgrid(np.linspace(0, 2 * np.pi, n), np.linspace(0, 2, m)); a = a.ravel(); y = y.ravel(); o = np.stack([np.cos(a), 0 * a, np.sin(a)], 1)
    q = np.arange(n * (m - 1)).reshape(m - 1, n)[:, :-1].ravel(); t = np.stack([q, q + n, q + 1, q + 1, q + n, q + n + 1], 1).ravel()
    return o * .3 + np.stack([0 * y + far, y, 0 * y], 1), o, np.stack([-np.sin(a), 0 * a, np.cos(a), 0 * a - 1], 1), np.stack([a / 2 / np.pi, y / 2], 1), t.astype('H')
def bent(m, at, out, along, uv, t, **more): return {'attributes': dict({'POSITION': m.col(f(at)), 'NORMAL': m.col(f(out)), 'TANGENT': m.col(f(along)), 'TEXCOORD_0': m.col(f(uv))}, **more), 'indices': m.col(t)}
# A tube on 5 bones that wave, with every kind of track, joints that a mesh far from 0 hangs on, two shapes, and nodes in an order no one expects
m = Made(); at, out, along, uv, t = tube(33, 41); n = len(at); near = at[:, 1:2] / .5 - np.arange(5); w = np.maximum(0, 1.3 - abs(near)); w /= w.sum(1, keepdims=True); pick = np.argsort(-w, 1)[:, :4]
hold = dict(JOINTS_0=m.col(pick.astype('B')), WEIGHTS_0=m.col(f(np.take_along_axis(w, pick, 1))))
shape = lambda k: f(out * (.1 * np.exp(-(at[:, 1:2] - k) ** 2 * 40)) * (abs(at[:, 1:2] - k) < .4))
m.j['meshes'] = [{'primitives': [dict(bent(m, at, out, along, uv, t, **hold, COLOR_0=m.col(r.integers(0, 256, (n, 4)).astype('B'), True)), material=0, targets=[{'POSITION': m.col(shape(.5))}, {'POSITION': m.col(shape(1.5)), 'NORMAL': m.col(shape(1.5))}])]},
    {'primitives': [dict(bent(m, *tube(9, 5, 40.)), material=1)]}, {'primitives': [{'attributes': {'POSITION': m.col(f(tube(9, 5)[0])), 'TEXCOORD_0': m.col(f(tube(9, 5)[3])), 'TEXCOORD_1': m.col(f(tube(9, 5)[3] * 2))}, 'indices': m.col(tube(9, 5)[4]), 'material': 1}]}]
bind = np.tile(np.eye(4), (5, 1, 1)); bind[:, 1, 3] = -.5 * np.arange(5)
m.j['skins'] = [{'joints': [4, 3, 2, 1, 0], 'inverseBindMatrices': m.col(f(np.swapaxes(bind, 1, 2).reshape(5, 16)))}]
m.j['nodes'] = [{'name': 'bone 4', 'translation': [0, .5, 0]}] + [{'name': f'bone {4 - i}', 'translation': [0, .5 * (i < 4), 0], 'children': [i - 1]} for i in range(1, 5)] + [{'name': 'tube', 'mesh': 0, 'skin': 0}, {'name': 'all \u2713', 'children': [5, 4, 7]},
    {'name': 'left', 'matrix': [float(x) for x in (np.diag([-2, 1, .5, 1]) @ np.array([[.8, 0, .6, 0], [0, 1, 0, 0], [-.6, 0, .8, 0], [0, 0, 0, 1]])).T.ravel(order='F')], 'mesh': 1}, {'mesh': 2, 'scale': [3, 3, 3]}]
when = f(np.linspace(0, 3, 181)); ch = []; sa = []
def track(node, path, x, v, norm=False, how='LINEAR'): sa.append({'input': m.col(x), 'output': m.col(v, norm), 'interpolation': how}); ch.append({'sampler': len(sa) - 1, 'target': {'node': node, 'path': path}})
for b in range(5): a = .35 * np.sin(when * 2.1 + b) + .1 * np.sin(when * 9); q = np.stack([np.sin(a / 2) * .6, 0 * a, np.sin(a / 2) * .8, np.cos(a / 2)], 1); track(b, 'rotation', when, f(q) if b % 2 else np.round(q * 32767).astype('h'), b % 2 == 0)
track(4, 'translation', when, f(np.stack([np.sin(when), .1 * when, 0 * when], 1))); track(2, 'scale', f([0, 1, 3]), f([[1, 1, 1], [1.2, 1, 1.2], [1, 1, 1]])); track(6, 'translation', f([0, 1, 2.5]), f([[0, 0, 0], [1, 0, 0], [0, 2, 0]]), how='STEP'); track(5, 'rotation', when, f(np.tile([0, 0, 0, 1], (181, 1))))
one = lambda path: next(i for i, c in enumerate(ch) if c['target']['path'] == path)
m.j['animations'] = [{'name': 'wave', 'samplers': sa, 'channels': ch}, {'name': 'still', 'samplers': sa[one('scale'):one('scale') + 1], 'channels': [dict(ch[one('scale')], sampler=0)]}]
leaf = art(64, 32, 4); leaf[..., 3] = np.where(leaf[..., 0] > 120, 255, 0); pics = [leaf, art(32, 32, 3), np.full((8, 8, 3), (128, 128, 255), 'u1')]
m.j['images'] = [{'bufferView': m.raw(png(p)), 'mimeType': 'image/png'} for p in pics]; m.j['textures'] = [{'source': i} for i in range(3)]
m.j['materials'] = [{'name': 'cut', 'alphaMode': 'MASK', 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicRoughnessTexture': {'index': 1}}, 'normalTexture': {'index': 2}, 'occlusionTexture': {'index': 1}}, {'name': 'solid', 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}, 'emissiveTexture': {'index': 1, 'texCoord': 1}}]
open(d + '/whole.glb', 'wb').write(m.glb())
# the same with its bytes and pictures beside it
j = json.loads(json.dumps(m.j)); j['buffers'] = [{'byteLength': len(m.d), 'uri': 'whole.bin'}]
for i, p in enumerate(pics): j['images'][i] = {'uri': f'pics/{i}.png'}; open(f'{d}/pics/{i}.png', 'wb').write(png(p))
open(d + '/whole.gltf', 'w').write(json.dumps(j)); open(d + '/whole.bin', 'wb').write(m.d)

#!/usr/bin/env python3
# Makes files/ and want.txt again: small files of every kind the readers know
# and the assets at hand may lack. Needs numpy, Pillow, fontTools and ffmpeg.
import io, json, os, struct, subprocess, sys, zlib
os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, '.')
import numpy as np
from PIL import Image
import ref
r = np.random.default_rng(1)
def art(w, h, n):
    y, x = np.mgrid[0:h, 0:w]
    a = np.stack([(x * (3 + k) + y * (5 - k) + 40 * np.sin(x / (4 + k)) + 60 * k) % 256 for k in range(n)], -1)
    a[h // 3:h // 2] = r.integers(0, 256, a[h // 3:h // 2].shape)
    return a.astype('u1')
out = {}
def save(n, im, **k): b = io.BytesIO(); im.save(b, **k); out[n] = b.getvalue()
# JPEG: each way of thinning the colours, sizes that end inside a block,
# grey, restarts, coarse steps, Adobe's plain RGB, 16-bit steps
for s, t in ((0, '444'), (1, '422'), (2, '420')):
    for w, h in ((37, 29), (16, 16), (1, 1), (17, 3)): save(f'j{t}_{w}x{h}.jpg', Image.fromarray(art(w, h, 3)), format='JPEG', subsampling=s, quality=88)
# Pillow writes no others: the same blocks in another order, by the header
def other(n, w, h, sub, to, w2, h2):
    save(n, Image.fromarray(art(w, h, 3)), format='JPEG', subsampling=sub, quality=90)
    b = bytearray(out[n]); k = b.index(b'\xff\xc0'); b[k + 5:k + 9] = struct.pack('>HH', h2, w2); b[k + 11] = to; out[n] = bytes(b)
other('j440.jpg', 45, 37, 1, 0x12, 37, 45)
other('j411.jpg', 60, 30, 2, 0x41, 60, 30)
save('grey.jpg', Image.fromarray(art(41, 23, 3)[..., 0]), format='JPEG', quality=70)
save('restart.jpg', Image.fromarray(art(90, 41, 3)), format='JPEG', quality=80, restart_marker_blocks=2)
save('coarse.jpg', Image.fromarray(art(40, 40, 3)), format='JPEG', quality=1)
save('rgb.jpg', Image.fromarray(art(33, 20, 3)), format='JPEG', quality=92, keep_rgb=True)
save('tight.jpg', Image.fromarray(art(64, 40, 3)), format='JPEG', quality=60, optimize=True)
save('late.jpg', Image.fromarray(art(40, 40, 3)), format='JPEG', progressive=True)
save('cmyk.jpg', Image.fromarray(art(20, 20, 4), 'CMYK'), format='JPEG')
# PNG: every kind and depth, every filter
def png(w, h, depth, kind, rows, extra=b'', filters=None, lace=0, cut=1 << 20, level=9):
    def ch(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    bpp = max(1, depth * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind] // 8); o = b''; last = bytes(len(rows[0]))
    for y, row in enumerate(rows):
        f = (y % 5) if filters is None else filters
        def p(i):
            a = row[i - bpp] if i >= bpp else 0; b = last[i]; c = last[i - bpp] if i >= bpp else 0
            if f == 4: q = a + b - c; return min((abs(q - a), 0, a), (abs(q - b), 1, b), (abs(q - c), 2, c))[2]
            return (0, a, b, (a + b) // 2)[f]
        o += bytes([f]) + bytes((row[i] - p(i)) & 255 for i in range(len(row))); last = row
    z = zlib.compress(o, level)
    return b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, depth, kind, 0, 0, lace)) + extra + b''.join(ch(b'IDAT', z[i:i + cut]) for i in range(0, len(z), cut)) + ch(b'IEND', b'')
def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
for kind, n in ((0, 1), (2, 3), (4, 2), (6, 4)):
    out[f'p{kind}_8.png'] = png(19, 13, 8, kind, [bytes(x) for x in art(19, 13, n).reshape(13, -1)])
pal = chunk(b'PLTE', bytes(r.integers(0, 256, 48, 'u1')))
for d in (1, 2, 4):
    rows = [bytes(r.integers(0, 256, (19 * d + 7) // 8, 'u1')) for _ in range(13)]
    out[f'p0_{d}.png'] = png(19, 13, d, 0, rows)
    out[f'p3_{d}.png'] = png(19, 13, d, 3, rows, pal, 0)
    out[f'p3_{d}_clear.png'] = png(19, 13, d, 3, rows, pal + chunk(b'tRNS', bytes([0, 9])), 0)
out['stored.png'] = png(300, 90, 8, 2, [bytes(x) for x in art(300, 90, 3).reshape(90, -1)], level=0, cut=777)
out['fixed.png'] = png(5, 3, 8, 0, [b'abcab', b'cabca', b'bcabc'], filters=0)
out['laced.png'] = png(8, 8, 8, 0, [bytes(8)] * 8, lace=1)
# glTF: what Veilmark's files have none of
def glb(j, d): t = json.dumps(j).encode(); t += b' ' * (-len(t) % 4); d += b'\0' * (-len(d) % 4); return b'glTF' + struct.pack('<III', 2, 28 + len(t) + len(d), len(t)) + b'JSON' + t + struct.pack('<I', len(d)) + b'BIN\0' + d
T = {'b': 5120, 'B': 5121, 'h': 5122, 'H': 5123, 'I': 5125, 'f': 5126}; W = {1: 'SCALAR', 2: 'VEC2', 3: 'VEC3', 4: 'VEC4', 16: 'MAT4'}
class Made:
    def __init__(s): s.d = b''; s.j = {'asset': {'version': '2.0'}, 'accessors': [], 'bufferViews': []}
    def acc(s, a, norm=False, stride=0):
        a = np.asarray(a); w = a.shape[1] if a.ndim > 1 else 1; b = a.reshape(len(a), -1); row = b.dtype.itemsize * w
        x = b''.join(q.tobytes() + b'\xee' * (stride - row if stride else 0) for q in b); s.d += b'\0' * (-len(s.d) % 4)
        s.j['bufferViews'].append({'buffer': 0, 'byteOffset': len(s.d), 'byteLength': len(x), **({'byteStride': stride} if stride else {})}); s.d += x
        s.j['accessors'].append({'bufferView': len(s.j['bufferViews']) - 1, 'componentType': T[a.dtype.char if a.dtype.char != 'L' else 'I'], 'count': len(a), 'type': W[w], **({'normalized': True} if norm else {})}); return len(s.j['accessors']) - 1
    def end(s): s.j['buffers'] = [{'byteLength': len(s.d)}]; return glb(s.j, s.d)
m = Made(); f4 = lambda *n: r.normal(size=n).astype('f4'); n = 9
sub = np.frombuffer(np.array([1, 0x80000001, 0x7fffff, 0x7f7fffff, 0x80000000, 0x00800000], '<u4').tobytes(), '<f4')
at = f4(n, 3); at[0] = sub[:3]; at[1] = sub[3:]
base = {'POSITION': m.acc(at, stride=20), 'NORMAL': m.acc(r.integers(-128, 128, (n, 3)).astype('i1'), True, 4), 'TANGENT': m.acc(r.integers(-32768, 32768, (n, 4)).astype('i2'), True),
        'TEXCOORD_0': m.acc(r.integers(0, 65536, (n, 2)).astype('u2'), True), 'TEXCOORD_1': m.acc(r.integers(0, 256, (n, 2)).astype('u1'), True, 4), 'COLOR_0': m.acc(r.integers(0, 256, (n, 3)).astype('u1'), True, 4),
        'JOINTS_0': m.acc(r.integers(0, 2, (n, 4)).astype('u1')), 'WEIGHTS_0': m.acc(r.integers(0, 256, (n, 4)).astype('u1'), True), 'JOINTS_1': m.acc(r.integers(0, 2, (n, 4)).astype('u2')), 'WEIGHTS_1': m.acc(r.random((n, 4)).astype('f4'))}
m.j['meshes'] = [{'primitives': [{'attributes': base, 'indices': m.acc(np.array([0, 1, 8, 2, 3, 4], 'u1')), 'material': 1, 'targets': [{'POSITION': m.acc(f4(n, 3))}, {'POSITION': m.acc(f4(n, 3)), 'NORMAL': m.acc(f4(n, 3))}]}, {'attributes': {'POSITION': m.acc(f4(n, 3))}, 'mode': 4}]}]
x = {'index': 0, 'texCoord': 1, 'extensions': {'KHR_texture_transform': {'offset': [.25, -1e-3], 'rotation': 1.5, 'scale': [2, 3.5], 'texCoord': 0}}}
m.j['images'] = [{'bufferView': 0}, {'uri': 'a dir/a..b.png'}]; m.j['samplers'] = [{'wrapS': 33071, 'wrapT': 33648}]; m.j['textures'] = [{'source': 1, 'sampler': 0}, {'source': 0}]
m.j['materials'] = [{'name': 'na\u00efve \u2713 \U0001f600 "x"', 'pbrMetallicRoughness': {'baseColorFactor': [.1, .2, .3, 1], 'baseColorTexture': x, 'metallicFactor': 0, 'roughnessFactor': 1e-7}, 'alphaMode': 'MASK', 'alphaCutoff': .3, 'doubleSided': True, 'emissiveFactor': [1, .5, 0],
    'normalTexture': {'index': 1, 'scale': -.5}, 'occlusionTexture': {'index': 1, 'strength': .7}, 'emissiveTexture': {'index': 0},
    'extensions': {'KHR_materials_emissive_strength': {'emissiveStrength': 7.3}, 'KHR_materials_clearcoat': {'clearcoatFactor': .4}, 'KHR_materials_transmission': {'transmissionFactor': .9}, 'KHR_materials_ior': {'ior': 1.33}, 'KHR_materials_specular': {'specularFactor': .2, 'specularColorFactor': [1, .9, .8], 'specularTexture': {'index': 1}}}},
    {'alphaMode': 'BLEND', 'extensions': {'KHR_materials_unlit': {}, 'KHR_materials_pbrSpecularGlossiness': {'diffuseFactor': [1, 0, 1, .5], 'specularFactor': [0, 1, 0], 'glossinessFactor': .25, 'diffuseTexture': {'index': 1}, 'specularGlossinessTexture': {'index': 0}}}}]
m.j['extensionsRequired'] = ['KHR_texture_transform']
m.j['nodes'] = [{'name': 'root', 'children': [2, 1], 'matrix': [float(k) for k in range(16)]}, {'mesh': 0, 'skin': 0, 'translation': [1, 2, 3]}, {'children': [3], 'rotation': [0, 1, 0, 0]}, {'scale': [2, 2, .5]}]
m.j['skins'] = [{'joints': [3, 2], 'inverseBindMatrices': m.acc(f4(3, 16))}]
back = m.acc(np.array([0, .5, .25], 'f4')); when = m.acc(np.array([0, .5, 2], 'f4'))
m.j['animations'] = [{'name': 'go', 'samplers': [{'input': when, 'output': m.acc(f4(3, 3)), 'interpolation': 'STEP'}, {'input': when, 'output': m.acc(r.integers(-32768, 32768, (3, 4)).astype('i2'), True)}, {'input': when, 'output': m.acc(f4(6))}],
    'channels': [{'sampler': 0, 'target': {'node': 2, 'path': 'translation'}}, {'sampler': 1, 'target': {'node': 3, 'path': 'rotation'}}, {'sampler': 2, 'target': {'node': 1, 'path': 'weights'}}, {'sampler': 0, 'target': {'path': 'scale'}}]}]
good = m.end(); out['all.glb'] = good
# the same one as text with a file beside it
j = json.loads(json.dumps(m.j)); j['buffers'] = [{'byteLength': len(m.d), 'uri': 'all.bin'}]; out['all.gltf'] = json.dumps(j, indent=1).encode(); out['all.bin'] = m.d

# Files that are wrong in one place: what must be said of each
wrong = {'late.jpg': 'it is progressive: save it as a baseline JPEG', 'cmyk.jpg': '4 colours: only grey and red, green, blue are read', 'laced.png': 'it is interlaced: save it without'}
def broken(n, why, f):
    j = json.loads(json.dumps(m.j)); f(j); out[n + '.glb'] = glb(j, m.d); wrong[n + '.glb'] = why
P = lambda j: j['meshes'][0]['primitives'][0]
broken('x_corner', 'a triangle has a corner that is not there', lambda j: j['accessors'][P(j)['attributes']['POSITION']].update(count=8) or [j['accessors'][v].update(count=8) for v in P(j)['attributes'].values()] or P(j).pop('targets'))
broken('x_past', 'POSITION: accessor 0 runs past its buffer', lambda j: j['accessors'][0].update(count=10))
broken('x_view', 'image 0 runs past its buffer', lambda j: j['bufferViews'][0].update(byteOffset=len(m.d)))
broken('x_huge', 'POSITION: accessor 0 runs past its buffer', lambda j: j['accessors'][0].update(count=2 ** 52))
broken('x_minus', 'POSITION: accessor 0 is wrong', lambda j: j['accessors'][0].update(byteOffset=-4))
broken('x_step', 'POSITION: accessor 0 is wrong', lambda j: j['bufferViews'][0].update(byteStride=1))
broken('x_lines', 'it is not made of plain triangles', lambda j: P(j).update(mode=1))
broken('x_sparse', 'POSITION: accessor 0 is sparse', lambda j: j['accessors'][0].update(sparse={}))
broken('x_ring', 'a node is its own forebear', lambda j: j['nodes'][3].update(children=[2]) or j['nodes'][0].update(children=[1]))
broken('x_two', 'node 1 has two parents', lambda j: j['nodes'][3].update(children=[1]))
broken('x_joint', 'a mesh hangs on a joint its skin lacks', lambda j: j['skins'][0].update(joints=[3]))
broken('x_draco', 'it needs KHR_draco_mesh_compression', lambda j: j.update(extensionsRequired=['KHR_draco_mesh_compression']))
broken('x_curve', 'a clip has curves: save it sampled', lambda j: j['animations'][0]['samplers'][0].update(interpolation='CUBICSPLINE'))
broken('x_times', "a clip's times go back", lambda j: j['animations'][0]['samplers'][0].update(input=back))
broken('x_out', 'image 1 is not a file beside this one', lambda j: j['images'][1].update(uri='../../etc/passwd'))
broken('x_image', 'source 2, where there are 2', lambda j: j['textures'][0].update(source=2))

# A sky: plain points, runs of the same byte, and a row too narrow for runs
def runs(row):
    o = bytes([2, 2, row.shape[0] >> 8, row.shape[0] & 255])
    for k in range(4):
        v = row[:, k].tobytes(); i = 0
        while i < len(v):
            n = 1
            while i + n < len(v) and n < 127 and v[i + n] == v[i]: n += 1
            if n > 2: o += bytes([128 + n, v[i]]); i += n; continue
            n = min(len(v) - i, 1 + i % 128, 128); o += bytes([n]) + v[i:i + n]; i += n
    return o
def sky(a, packed, w=None, turn='-Y %d +X %d'): return b'#?RADIANCE\nFORMAT=32-bit_rle_rgbe\nEXPOSURE=1\n\n' + (turn % a.shape[:2]).encode() + b'\n' + b''.join(runs(y) if packed else y.tobytes() for y in a)
a = art(300, 6, 4); a[:, 40:200, 1] = 7; a[2] = 9
out['runs.hdr'] = sky(a, True); out['plain.hdr'] = sky(a[:, :50] | 4, False); out['thin.hdr'] = sky(art(7, 5, 4), False)
out['turned.hdr'] = sky(a, True, turn='+Y %d +X %d'); wrong['turned.hdr'] = 'it does not go from the left and the top'
out['cut.hdr'] = out['runs.hdr'][:-9]; wrong['cut.hdr'] = 'its rows are wrong'

# Sounds: both encoders at hand, whose books, floors and residues differ
def song(rate, n, ways):
    t = np.arange(int(rate * n)) / rate; a = np.stack([.3 * np.sin(2 * np.pi * (220 + 90 * k) * t * (1 + t)) + .2 * np.sin(2 * np.pi * 1330 * t) + .1 * r.normal(size=len(t)) * (t % .1 < .01) for k in range(ways)], -1)
    a[len(t) // 2:len(t) // 2 + len(t) // 8] = 0; return a.astype('<f4').tobytes()
for n, rate, long, ways, how in (('mono', 22050, .4, 1, ['libvorbis', '-q', '3']), ('stereo', 44100, .3, 2, ['libvorbis', '-q', '9']), ('low', 8000, .5, 2, ['libvorbis', '-q', '-1']), ('six', 48000, .2, 6, ['libvorbis', '-q', '2']), ('other', 32000, .4, 2, ['vorbis', '-strict', '-2', '-q', '4']), ('short', 44100, .001, 1, ['libvorbis'])):
    out[n + '.ogg'] = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'f32le', '-ar', str(rate), '-ac', str(ways), '-i', '-', '-c:a', *how, '-fflags', '+bitexact', '-flags:a', '+bitexact', '-serial_offset', '7', '-f', 'ogg', '-'], input=song(rate, long, ways), capture_output=True, check=True).stdout
b = bytearray(out['mono.ogg']); b[2000] ^= 1; out['x_page.ogg'] = bytes(b)
at = out['mono.ogg'].index(b'OggS', 1); wrong['x_page.ogg'] = f"page {out['mono.ogg'][:2000].count(b'OggS') - 1} is damaged"
out['x_cut.ogg'] = out['mono.ogg'][:-50]; wrong['x_cut.ogg'] = 'it is cut'
out['x_gone.ogg'] = out['mono.ogg'][:out['mono.ogg'].rindex(b'OggS')]; wrong['x_gone.ogg'] = 'it is cut'

# A font: letters made of letters, turned and scaled ones, letters past
# U+FFFF, a pair that is drawn closer
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
def pen(f, g=None): p = TTGlyphPen(g); f(p); return p.glyph()
def box(p, x, y, w, h): p.moveTo((x, y)); p.lineTo((x, y + h)); p.lineTo((x + w, y + h)); p.lineTo((x + w, y)); p.closePath()
def bowl(p): p.moveTo((50, 0)); p.qCurveTo((50, 700), (400, 700)); p.qCurveTo((750, 700), (750, 300), (600, -20), (300, -200), (50, 0)); p.closePath(); box(p, 200, 100, 90, 300)
def dots(p): p.qCurveTo((0, 0), (0, 500), (500, 500), (500, 0), None); p.closePath()
g = {'.notdef': pen(lambda p: box(p, 0, 0, 500, 700)), 'space': pen(lambda p: 0), 'A': pen(bowl), 'dot': pen(dots)}
g['Aring'] = pen(lambda p: (p.addComponent('A', (1, 0, 0, 1, 0, 0)), p.addComponent('dot', (.5, 0, 0, .25, -300, 900))), g)
g['turned'] = pen(lambda p: (p.addComponent('Aring', (0, 1, -1, 0, 12, -7)), p.addComponent('dot', (-1, 0, 0, -1, 0, 0))), g)
def font(cmap, over={}):
    f = FontBuilder(1000, isTTF=True); f.setupGlyphOrder(list(g)); f.setupCharacterMap(cmap); f.setupGlyf({**g, **over}); f.setupHorizontalMetrics({n: (500 + 40 * i if i < 5 else 660, 0) for i, n in enumerate(g)}); f.setupHorizontalHeader(ascent=900, descent=-250)
    f.setupNameTable({'familyName': 'Made up', 'styleName': 'Plain'}); f.setupOS2(); f.setupPost(); f.setupMaxp() if 'maxp' not in f.font else None; return f
from fontTools.ttLib import newTable
from fontTools.ttLib.tables._k_e_r_n import KernTable_format_0
def bytes_of(f): b = io.BytesIO(); f.font['head'].created = f.font['head'].modified = 0; f.font.recalcTimestamp = False; f.save(b); return b.getvalue()
f = font({32: 'space', 65: 'A', 66: 'dot', 197: 'Aring', 0x2713: 'turned', 0x1F600: 'turned'})
k = KernTable_format_0(); k.coverage = 1; k.apple = False; k.kernTable = {('A', 'dot'): -80, ('dot', 'A'): 30, ('Aring', 'Aring'): -5}; f.font['kern'] = newTable('kern'); f.font['kern'].version = 0; f.font['kern'].kernTables = [k]
out['made.ttf'] = bytes_of(f); out['few.ttf'] = bytes_of(font({65: 'A', 67: 'dot'}))
import fontTools.ttLib.tables._g_l_y_f as gl
b = bytearray(out['few.ttf']); n = int.from_bytes(b[4:6], 'big'); at = next(int.from_bytes(b[12 + 16 * i + 8:12 + 16 * i + 12], 'big') for i in range(n) if b[12 + 16 * i:16 + 16 * i] == b'glyf')
lo = next(int.from_bytes(b[12 + 16 * i + 8:12 + 16 * i + 12], 'big') for i in range(n) if b[12 + 16 * i:16 + 16 * i] == b'loca'); q = at + 2 * int.from_bytes(b[lo + 8:lo + 10], 'big')
b[q + 12:q + 14] = b'\0\4'; out['x_ring.ttf'] = bytes(b); wrong['x_ring.ttf'] = 'letters are made of letters without end'

# Icons: every way to write a curve
svg = lambda t, head='viewBox="-10 0 200 100.5"': ('<?xml version="1.0"?>\n<!-- made --><svg xmlns="http://www.w3.org/2000/svg" ' + head + '>' + t + '</svg>').encode()
out['curves.svg'] = svg('<title>x</title><g><path d="M10 20L30 20 40-5.5.5.5zl5,5 6e0 1E+1zm1 1 2 2-3 4zM0 0H50v5h-5V9Z"/></g><path fill="#fA0" fill-rule="evenodd" d="M10 80C40 10 65 10 95 80S150 150 180 80s1 2 3 4c1 1 2 2 3 3M10 80Q52.5 10 95 80T180 80t9-9q1 2 3 4z"/>'
    '<path fill=\'#0080ff\' d="M10 50A25 10-30 0150 90a25 10 10 1 0-9 9A5 5 0 01 7 7zM5 5"/><circle cx="7.5" cy="8" r="3"/><circle cx="40" cy="40" r="20" fill="none" stroke="#fff" stroke-width="4"/><path fill="none" d="M0 0h9"/>')
for n, t, why in (('style', '<path style="fill:red" d="M0 0h1"/>', 'it uses style'), ('move', '<path transform="scale(2)" d="M0 0h1"/>', 'it uses transform'), ('rect', '<rect width="9" height="9"/>', 'it uses rect'), ('line', '<path stroke="#000" d="M0 0h1"/>', 'it uses stroke on a path: turn it into a filled one'),
                  ('lack', '<path d="M0 0h1c1 2 3"/>', 'a path lacks a number'), ('none', '<path d="M0 0b1"/>', 'a path lacks a number'), ('red', '<path fill="tomato" d="M0 0h1"/>', 'a colour is not known: tomato'), ('group', '<g fill="#fff"><path d="M0 0h1"/></g>', 'it uses g')):
    out[f'x_{n}.svg'] = svg(t); wrong[f'x_{n}.svg'] = why
out['x_box.svg'] = svg('', ''); wrong['x_box.svg'] = 'it says no viewBox'
os.makedirs('files', exist_ok=True)
for f in os.listdir('files'): os.remove('files/' + f)
for f, b in out.items(): open('files/' + f, 'wb').write(b)
want = ''
for f in sorted(out):
    if f == 'all.bin': continue
    want += f'files/{f}\trefused: {wrong[f]}\n' if f in wrong else ref.look('files/' + f)
    # Every 61st sample as ffmpeg plays it, after how far off it may be. Its
    # own reader takes the right side of other.ogg wrongly; Xiph's does not,
    # but gives 16-bit steps. It has its own order for six ways.
    if f.endswith('.ogg') and f not in wrong:
        k, l = (1e-4, 'libvorbis') if f == 'other.ogg' else (1e-6, 'vorbis'); a = ref.samples('files/' + f, l)
        if f == 'six.ogg': a = a.reshape(-1, 6)[:, [0, 2, 1, 4, 5, 3]].reshape(-1)
        _, ways, _, n = ref.sound('files/' + f).split()
        want += f'heard {k}' + ''.join(f' {v:.7f}' for v in a[:int(ways) * int(n)][::61]) + '\n'
open('want.txt', 'w').write(want)
print(len(out), 'files,', sum(map(len, out.values())), 'bytes')

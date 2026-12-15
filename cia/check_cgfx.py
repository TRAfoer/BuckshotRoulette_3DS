"""Audit the project's rigid HOME banners without rebuilding or installing them.

With no arguments, verify the release chain from the CIA down to the exported
CGFX, animation plan and BCWAV. Pass a standalone .cia, .cxi, .bnr or .cgfx
to check an older design without comparing it to the current project.
Only work/check_cgfx.json is written. This is a byte-level check of the
pycgfx subset used here, not an emulation of the HOME renderer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'
BUILD = HERE.parent / 'build'
REPORT = HERE / 'work' / 'check_cgfx.json'


def require(condition, *details):
    if not condition:
        raise ValueError(' '.join(str(x) for x in details))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def word(data, pos, size=4):
    require(0 <= pos <= len(data)-size, 'invalid read', pos, size)
    return int.from_bytes(data[pos:pos+size], 'little')


def align(n, step):
    return (n + step-1) // step * step


def inflate_lz11(src):
    require(src[0] == 0x11, 'expected LZ11')
    size = word(src, 1, 3)
    require(0 < size <= 0x80000, 'bad CGFX size', size)
    buf = bytearray()
    i = 4
    while len(buf) < size:
        mask = src[i]
        i += 1
        for bit in reversed(range(8)):
            if len(buf) == size:
                break
            if not mask & (1 << bit):
                buf.append(src[i])
                i += 1
                continue
            hi, lo = divmod(src[i], 16)
            if hi == 1:
                n = 273 + (lo << 12) + (src[i+1] << 4) + (src[i+2] >> 4)
                i += 2
            elif hi == 0:
                n = 17 + (lo << 4) + (src[i+1] >> 4)
                i += 1
            else:
                n = hi + 1
            distance = 1 + ((src[i] & 15) << 8) + src[i+1]
            i += 2
            require(distance <= len(buf) and len(buf)+n <= size, 'invalid LZ11 run', i)
            for _ in range(n):
                buf.append(buf[-distance])
    require(not any(src[i:]), 'unexpected data after compressed CGFX')
    return bytes(buf), i


def unpack(path, report, release):
    data = path.read_bytes()
    if path.suffix.lower() == '.cia':
        report['cia'] = digest(data)
        tmd = sum(align(word(data, p), 64) for p in (0, 8, 12))
        start = tmd + align(word(data, 16), 64)
        count = word(data, 24, 8)
        cxi = data[start:start+count]
        # This release has one content record in an RSA-2048 TMD.
        require(len(cxi) == count and count == int.from_bytes(data[tmd+0xb0c:tmd+0xb14], 'big')
                and hashlib.sha256(cxi).digest() == data[tmd+0xb14:tmd+0xb34], 'bad TMD content')
        data = cxi
    if path.suffix.lower() in ('.cia', '.cxi'):
        require(data[256:260] == b'NCCH', 'CXI header')
    if data[256:260] == b'NCCH':
        report['cxi'] = digest(data)
        if release:
            require(data == (OUT/'game.cxi').read_bytes(), 'extracted CXI differs from CIA')
        ex = word(data, 0x1a0) * 512
        end = ex + word(data, 0x1a4) * 512
        require(len(data) == word(data, 260)*512 and 512 <= ex < end <= len(data), 'bad CXI size')
        table = data[ex:ex+512]
        require(hashlib.sha256(table).digest() == data[0x1c0:0x1e0], 'bad ExeFS header hash')
        parts = {}
        banner = None
        for i in range(10):
            name, offset, length = struct.unpack_from('<8sII', table, i*16)
            name = name.rstrip(b'\0').decode('ascii')
            if not name:
                continue
            start = ex + 512 + offset
            chunk = data[start:start+length]
            require(name not in parts and length and start+length <= end
                    and hashlib.sha256(chunk).digest() == table[480-i*32:512-i*32],
                    'bad ExeFS entry', name)
            parts[name] = digest(chunk)
            if name == 'banner':
                banner = chunk
        require(banner and {'.code', 'icon', 'banner'} <= parts.keys(), 'missing ExeFS entry')
        report['exefs'] = parts
        data = banner
    if path.suffix.lower() in ('.cia', '.cxi', '.bnr'):
        require(data[:4] == b'CBMD', 'BNR header')
    if data[:4] == b'CBMD':
        require(word(data, 8) == 136 and not any(data[12:132]), 'expected one COMMON model')
        cut = word(data, 132)
        require(136 < cut < len(data) and cut % 16 == 0, 'BCWAV alignment', cut)
        audio = data[cut:]
        require(audio[:4] == b'CWAV' and word(audio, 12) == len(audio), 'bad audio')
        model, used = inflate_lz11(data[136:cut])
        if release:
            require(data == (OUT/'banner.bnr').read_bytes() and audio == (OUT/'banner.bcwav').read_bytes()
                    and model == (OUT/'banner.cgfx').read_bytes(), 'stale banner component')
        report.update(bnr=digest(data), bnr_bytes=len(data), lz11_bytes=used,
                      audio_offset=cut, audio=digest(audio), audio_bytes=len(audio))
        data = model
    require(data[:4] == b'CGFX', 'unrecognized banner format')
    report.update(cgfx=digest(data), cgfx_bytes=len(data))
    if release:
        build = json.loads((BUILD/'cia_R35.json').read_bytes())
        require(report['cia'] == build['sha256'] and report['cxi'] == build['cxi']
                and report['cgfx'] == build['cgfx']['sha256'] and report['audio'] == build['audio']
                and all(build['exefs'][k]['sha256'] == v for k, v in report['exefs'].items()),
                'cia.json hashes differ')
    return data


class Audit:
    def __init__(self, data, report):
        self.d = data
        self.result = report
        self.notes = report['notes'] = []
        self.regions = {}
        self.buffers = {}
        self.strings = {}
        self.refs = {}
        self.dict_count = self.entries = self.floats = 0
        self.end = 20 + self.u(24)
        require(len(data) <= 0x80000 and self.get('4sHHIII', 0) ==
                (b'CGFX', 0xfeff, 20, 0x05000000, len(data), 2), 'CGFX header')
        require(data[20:24] == b'DATA' and self.get('4sI', self.end) ==
                (b'IMAG', len(data)-self.end) and (self.end+8) % 128 == 0, 'DATA/IMAG size or alignment')
        self.region(0, 148, 'CGFX')

    def get(self, fmt, p):
        return struct.unpack_from('<'+fmt, self.d, p)

    def u(self, p):
        return self.get('I', p)[0]

    def numbers(self, p, count):
        a = np.frombuffer(self.d, '<f4', count, p)
        require(np.isfinite(a).all(), 'non-finite float', p)
        self.floats += count
        return a

    def region(self, p, n, label):
        require(p % 4 == 0 and 0 <= p < p+n <= self.end and p not in self.regions,
                'invalid or duplicate record', label, p)
        self.regions[p] = (n, label)

    def ptr(self, p, optional=False):
        delta = self.get('i', p)[0]
        if not delta and optional:
            return None
        target = p + delta
        require(delta and 148 <= target < self.end and target % 4 == 0, 'object pointer', p, target)
        self.refs[p] = target
        return target

    def name(self, p):
        q = p + self.get('i', p)[0]
        require(self.u(p) and 148 <= q < self.end, 'name pointer', p, q)
        s = self.d[q:self.d.index(b'\0', q, self.end)].decode('utf-8')
        self.strings[p] = q
        return s

    def record(self, p, size, magic, expected=None):
        self.region(p, size, magic)
        require(self.d[p+4:p+8] == magic.encode(), 'signature', p, magic)
        name = self.name(p+12)
        require(expected is None or name == expected, 'name mismatch', p, name, expected)
        return name

    def blob(self, p, kind):
        n, delta = self.get('Ii', p)
        start = p+4+delta
        require(start % 128 == 0 and self.end+8 <= start < start+n <= len(self.d),
                'buffer size or alignment', kind, p, start, n)
        b = self.buffers.setdefault(start, dict(bytes=n, references=[]))
        require(n == b['bytes'], 'shared buffer size mismatch', start)
        b['references'].append(kind)
        return self.d[start:start+n]

    def array(self, p, pointers=True):
        n = self.u(p)
        q = self.ptr(p+4, not n)
        if not n:
            require(q is None, 'nonempty null list', p)
            return []
        self.region(q, 4*n, 'list')
        return [(self.ptr if pointers else self.u)(q+4*i) for i in range(n)]

    def directory(self, p):
        n = self.u(p)
        q = self.ptr(p+4, not n)
        if not n:
            require(q is None, 'nonempty null directory', p)
            return {}
        size = 28+16*n
        self.region(q, size, 'DICT')
        require(self.get('4sII', q) == (b'DICT', size, n), 'directory header', q)
        nodes = [self.get('IHH', q+12+i*16) for i in range(n+1)]
        require(nodes[0][0] == 0xffffffff and not any(self.d[q+20:q+28])
                and all(l <= n and r <= n for _, l, r in nodes), 'dictionary indices', q)
        result = {}
        for i in range(1, n+1):
            pos = q + 12 + 16*i
            key = self.name(pos+8)
            require(key and key not in result, 'invalid or repeated key', key)
            bits = int.from_bytes(key.encode(), 'little')
            cur, nxt = 0, nodes[0][1]
            while nodes[cur][0] > nodes[nxt][0]:
                cur = nxt
                nxt = nodes[cur][1 + ((bits >> nodes[cur][0]) & 1)]
            require(nxt == i, 'Patricia lookup failed', key)
            result[key] = self.ptr(pos+12)
        self.dict_count += 1
        self.entries += n
        return result

    def resources(self, dirs):
        textures = self.result['textures'] = {}
        for name, p in dirs[1].items():
            self.record(p, 60, 'TXOB', name)
            h, w = self.get('II', p+24)
            fmt = self.u(p+52)
            q = self.ptr(p+56)
            self.region(q, 32, 'PixelBasedImage')
            require(self.get('II', q) == (h, w) and self.u(p+40) == 1
                    and all(8 <= x <= 1024 and not x & (x-1) for x in (h, w)), 'texture size', name)
            raw = self.blob(q+8, name)
            # The bundled pycgfx specifically warns against RGBA8 on HOME.
            require(fmt in (1, 2, 3, 4) and len(raw) == w*h*(3 if fmt == 1 else 2),
                    'unsupported HOME texture', name, fmt)
            count = dict(width=w, height=h, format=['', 'RGB8', 'RGBA5551', 'RGB565', 'RGBA4'][fmt],
                         sha256=digest(raw))
            if fmt in (2, 4):
                mask = 15 if fmt == 4 else 1
                a = np.frombuffer(raw, '<u2') & mask
                count.update(clear=int((a == 0).sum()), partial=int(((a > 0) & (a < mask)).sum()),
                             opaque=int((a == mask).sum()))
            textures[name] = count
        self.luts = {}
        for name, p in dirs[2].items():
            self.record(p, 32, 'LUTS', name)
            self.luts[name] = self.directory(p+24)
            for q in self.luts[name].values():
                self.region(q, 20, 'LUT')
                self.name(q+4)
                self.blob(q+12, 'lookup')
        for name, p in dirs[6].items():
            self.record(p, 308, 'CFLT', name)
            for offset, n in [(48, 33), (188, 16), (268, 3)]:
                self.numbers(p+offset, n)
        for name, p in dirs[8].items():
            self.record(p, 48, 'CENV', name)
            for q in self.array(p+32):
                self.region(q, 12, 'light set')
                for r in self.array(q+4):
                    self.region(r, 12, 'light reference')
                    require(self.name(r+4) in dirs[6], 'unknown light')

    def materials(self, table, textures):
        result = self.result['materials'] = {}
        for name, p in table.items():
            self.record(p, 728, 'MTOB', name)
            for offset, n in [(36, 44), (268, 1), (304, 4), (380, 5), (404, 12),
                              (468, 5), (492, 12), (556, 5), (580, 12)]:
                self.numbers(p+offset, n)
            images = []
            for offset in range(628, 644, 4):
                q = self.ptr(p+offset, True)
                if q is None:
                    continue
                self.region(q, 76, 'TexInfo')
                ref = self.ptr(q+8)
                self.record(ref, 32, 'TXOB')
                tex = self.name(ref+24)
                require(textures.get(tex) == self.ptr(ref+28), 'texture reference', name, tex)
                images.append(tex)
                sampler = self.ptr(q+12)
                self.region(sampler, 28, 'TextureSampler')
                self.numbers(sampler+12, 4)
                require(self.ptr(sampler+4) == q, 'sampler owner')
            s = self.ptr(p+644)
            self.record(s, 32, 'SHDR')
            self.name(s+24)
            f = self.ptr(p+648)
            self.region(f, 244, 'FragmentShader')
            self.numbers(f, 4)
            lighting = self.ptr(f+40)
            self.region(lighting, 24, 'FragmentLightingTable')
            for offset in range(0, 24, 4):
                q = self.ptr(lighting+offset, True)
                if q is None:
                    continue
                self.region(q, 12, 'LightingLookupTable')
                r = self.ptr(q+8)
                self.region(r, 16, 'ReferenceLookupTable')
                require(self.name(r+8) in self.luts[self.name(r+4)], 'unknown lighting table')
            alpha = self.u(f+212)
            require(self.u(f+216) == 0xf0104, 'alpha test register')
            result[name] = dict(textures=images, alpha_test=bool(alpha & 1), cutoff=alpha >> 8 & 255,
                                blend_word=hex(self.u(p+328)), culling=self.u(p+272))
            if not alpha & 1 and self.u(p+328) == 0x1010000:
                for tex in images:
                    if self.result['textures'][tex].get('clear'):
                        self.notes.append(f'{name} has clear texels without alpha test or blending')

    @staticmethod
    def at_origin(x):
        return bool(np.array_equal(x[:9],[1,1,1,0,0,0,0,0,0])
                    and (x[9:].reshape(-1,3,4)==np.eye(3,4)).all())

    def skeleton(self, model):
        p = self.ptr(model+224)
        self.record(p, 44, 'SOBJ')
        bones = self.directory(p+24)
        root = self.ptr(p+32)
        require(root in bones.values(), 'skeleton root')
        links = {}
        info = self.result['bones'] = {}
        for i, (name, b) in enumerate(bones.items()):
            self.region(b, 224, 'Bone')
            links[b] = [self.ptr(b+k, True) for k in (16, 20, 24, 28)]
            parent = links[b][0]
            joint, parent_id = self.get('ii', b+8)
            require(self.name(b) == name and i == joint and (parent is None) == (b == root)
                    and parent_id == (-1 if parent is None else self.u(parent+8)), 'bone id', name)
            x = self.numbers(b+32, 45)
            require(np.all(x[:3] != 0) and all(abs(np.linalg.det(m[:, :3])) > 0
                    for m in x[9:].reshape(3, 3, 4)), 'singular transform', name)
            require(self.u(b+212) <= 6, 'billboard mode', name)
            info[name] = dict(index=i, parent=parent_id, billboard=self.u(b+212),
                              flags=self.u(b+4), rest_identity=self.at_origin(x),
                              scale=x[:3].tolist(), rotation=x[3:6].tolist(), translation=x[6:9].tolist())
        seen = set()
        todo = [(root, None, None)]
        while todo:
            b, owner, previous = todo.pop()
            require(b in links and b not in seen, 'bone cycle or invalid link', b)
            seen.add(b)
            parent, child, prev, nxt = links[b]
            require(parent == owner and prev == previous and not (b == root and nxt), 'bone links', b)
            if child:
                todo.append((child, b, None))
            if nxt:
                todo.append((nxt, owner, b))
        require(len(seen) == len(bones), 'detached bone')
        return list(bones)

    def mesh(self, p, bones):
        name = self.record(p, 68, 'SOBJ')
        position = self.numbers(p+32, 3)
        box = self.ptr(p+28)
        self.region(box, 64, 'OBB')
        bounds = self.numbers(box+4, 15)
        attrs = {}
        for q in self.array(p+56):
            self.region(q, 52, 'VertexStream')
            usage, n = self.u(q+4), self.u(q+40)
            require(n in range(1, 5) and self.u(q+36) == 5126 and usage not in attrs,
                    'invalid vertex format', name, usage)
            data = self.blob(q+20, name+' attribute '+str(usage))
            a = np.frombuffer(data, '<f4').reshape(-1, n) * self.numbers(q+44, 1)[0]
            require(np.isfinite(a).all(), 'vertex nonfinite', name)
            attrs[usage] = a
        v = attrs[0] + position
        require(v.shape[1] == 3 and all(len(a) == len(v) for a in attrs.values()),
                'inconsistent vertex counts', name)
        if 1 in attrs:
            require(np.allclose(np.linalg.norm(attrs[1], axis=1), 1, atol=0.003), 'invalid normals', name)
        parts = []
        for q in self.array(p+44):
            self.region(q, 20, 'PrimitiveSet')
            ids = self.array(q, False)
            require(self.u(q+8) == 0 and len(ids) == 1 and ids[0] < len(bones), 'rigid bone index', name)
            for prim in self.array(q+12):
                self.region(prim, 24, 'Primitive')
                indices = self.array(prim)
                require(len(self.array(prim+8, False)) == len(indices), 'primitive buffer count')
                for stream in indices:
                    self.region(stream, 44, 'IndexStream')
                    dtype = {5121: 'u1', 5123: '<u2'}[self.u(stream)]
                    idx = np.frombuffer(self.blob(stream+8, name+' faces'), dtype).reshape(-1, 3)
                    require(idx.size and idx.max() < len(v), 'out of bounds index', name)
                    a, b, c = v[idx].astype(np.float64).transpose(1, 0, 2)
                    cross = np.cross(b-a, c-a)
                    degenerate = int((np.linalg.norm(cross, axis=1) == 0).sum())
                    if degenerate:
                        self.notes.append(f'{name} has {degenerate} zero-area triangles')
                    facing = (cross * ([0, 0, 44.786]-a)).sum(axis=1)
                    parts.append(dict(bone=bones[ids[0]], triangles=len(idx), max_index=int(idx.max()),
                                      degenerate=degenerate, back_in_local_space=int((facing < 0).sum())))
        require(parts, 'empty mesh', name)
        if np.any(np.abs((v-bounds[:3]) @ bounds[3:12].reshape(3, 3)) > bounds[-3:]+1e-4):
            self.notes.append(f'{name} exceeds its local bounding box')
        return dict(shape=name, vertices=len(v), parts=parts, position=position.tolist(), minimum=v.min(axis=0).tolist(),
                    maximum=v.max(axis=0).tolist())

    def animation(self, p, bones, planned):
        require(self.d[p:p+4] == b'CANM' and self.name(p+8) == 'COMMON'
                and self.name(p+12) == 'SkeletalAnimation', 'animation target')
        self.region(p, 40, 'CANM')
        length = float(self.numbers(p+20, 1)[0])
        require(length > 0, 'animation duration')
        tracks = self.directory(p+24)
        clip = self.result['animation'] = dict(frames=length, loop=bool(self.u(p+16)), channels={})
        if planned is not None:
            require({n for n, data in planned.items() if data} == set(tracks), 'animated bone names')
        for name, q in tracks.items():
            self.region(q, 60, 'CANMBoneTransform')
            require(self.name(q+4) == name and name in bones and self.u(q+16) == 5, 'channel target', name)
            self.name(q+8)
            self.name(q+12)
            flags = self.u(q)
            channels = clip['channels'][name] = {}
            for i, prop in enumerate(('scale', 'rotation', 'translation')):
                for axis in range(3):
                    bit = (0, 3, 7)[i] + axis
                    off = q + 20 + bit*4
                    key = prop + '.' + 'xyz'[axis]
                    if flags & (0x10000 << bit):
                        require(not self.u(off), 'ignored axis contains a pointer', name, key)
                        continue
                    if flags & (0x40 << bit):
                        channels[key] = dict(constant=float(self.numbers(off, 1)[0]))
                        continue
                    c = self.ptr(off)
                    self.region(c, 24, 'FloatAnimationCurve')
                    first, last = self.numbers(c, 2)
                    require(0 <= first < last <= length+1e-4 and self.u(c+16) == 1,
                            'invalid animation interval', name, key)
                    s = self.ptr(c+20)
                    n = self.u(s+12)
                    self.region(s, 20+n*8, 'FloatSegment')
                    require(self.u(s+8) == 196 and n >= 2, 'expected linear StepLinear64', name, key)
                    times, values = self.numbers(s+20, n*2).reshape(n, 2).T
                    require(np.all(np.diff(times) > 0)
                            and np.allclose(self.numbers(s, 2), [first, last])
                            and np.allclose(times[[0, -1]], [first, last])
                            and np.isclose(self.numbers(s+16, 1)[0]*(last-first), 1),
                            'invalid animation times', name, key)
                    if prop == 'scale':
                        require(np.all(values > 0) or np.all(values < 0), 'singular scale', name, key)
                    if planned is not None and prop in ('scale', 'translation', 'rotation'):
                        rows = planned[name][prop]
                        frames = [row[0] for row in rows]
                        expected = []
                        for _, v in rows:
                            if isinstance(v, list):
                                expected.append(v[axis])
                            else:
                                expected.append(v if prop == 'scale' or axis == 1 else 0)
                        require(len(frames) == n and np.allclose(frames, times, atol=1e-4)
                                and np.allclose(expected, values, atol=1e-5),
                                'animation plan mismatch', name, key)
                    channels[key] = dict(keys=n, minimum=float(values.min()), maximum=float(values.max()))
            if planned is not None:
                for prop in planned[name]:
                    if prop in ('scale', 'translation', 'rotation'):
                        require(all(prop+'.'+axis in channels for axis in 'xyz'), 'missing axis', name, prop)

    def run(self, plan=None):
        tables = [self.directory(28+8*i) for i in range(15)]
        require(set(tables[0]) == set(tables[9]) == {'COMMON'}, 'expected one animated COMMON model')
        self.resources(tables)
        model = tables[0]['COMMON']
        self.record(model, 228, 'CMDL', 'COMMON')
        self.result['model_identity']=self.at_origin(self.numbers(model+48,33))
        bones = self.skeleton(model)
        for name, g in self.directory(model+40).items():
            self.region(g, 36, 'animation group')
            require(self.name(g+8) == name, 'animation group name')
            self.array(g+24, False)
            for key, p in self.directory(g+16).items():
                has_parent = self.u(p+28) <= 5
                self.region(p, 48 if has_parent else 44, 'animation member')
                # pycgfx writes a longer binding path for texture coordinators.
                path = self.name(p+4)
                require(path == key or (name == 'MaterialAnimation' and
                        path.replace('.FragmentOperation.TextureCoordinators', '.TextureCoordinators')
                        == key), 'animation member name', key)
                for off in (8, 12):
                    if self.u(p+off):
                        self.name(p+off)
                if has_parent:
                    self.name(p+40)
                if self.u(p) == 0x40000000:
                    require(key in bones, 'no matching bone', key)
        materials = self.directory(model+188)
        self.materials(materials, tables[1])
        shapes = [self.mesh(p, bones) for p in self.array(model+196)]
        layers = self.result['layers'] = []
        for p in self.array(model+180):
            name = self.record(p, 116, 'SOBJ')
            self.name(p+112)
            i, j = self.get('II', p+24)
            require(i < len(shapes) and j < len(materials) and self.ptr(p+32) == model, 'mesh link', name)
            layers.append(dict(name=name, material=list(materials)[j], **shapes[i]))
        require(layers, 'no layers')
        self.result['layer_count'] = len(layers)
        self.result['bone_count'] = len(bones)
        self.result['triangles'] = sum(part['triangles'] for layer in layers for part in layer['parts'])
        self.animation(tables[9]['COMMON'], bones, plan['tracks'] if plan else None)

        if plan is not None:
            # Check the serialized CMDL, not just the source animation. CGFX has
            # several independent ways to put a pivot off the scene origin.
            require(self.result['model_identity'], 'model transform must be identity')
            root=self.result['bones']['Scene root']
            require(root['parent']==-1 and root['index']==0,'root bone')
            for name,b in self.result['bones'].items():
                require(b['billboard']==4 and b['flags'] & 0x180 == 0x180,'screen alignment',name)
                require(b['rest_identity'] and (b is root or b['parent']==0),'off-centre pivot',name)
            target={f'scale.{a}' for a in 'xyz'}
            for name,channels in self.result['animation']['channels'].items():
                require(set(channels)==target,'unexpected motion',name)
            require(all(layer['position']==[0,0,0] for layer in layers),'shape offset')
            bindings=[part['bone'] for layer in layers for part in layer['parts']]
            require(sorted(bindings)==sorted(plan['tracks']),'expected one rigid binding per layer')
            self.result['facing_checks']=dict(identity_rest=True,all_direct_children=True,
                centre_pivots=True,billboard=4,uniform_scale_tracks=len(bindings),rotation_tracks=0,translation_tracks=0)

        # No gaps, overlaps or dangling pointers in the pycgfx DATA records.
        pos = 0
        for start, (size, label) in sorted(self.regions.items()):
            require(start == pos, 'record boundary', label, pos, start)
            pos += size
        require(all(target in self.regions for target in self.refs.values()), 'dangling object reference')
        for start in sorted(set(self.strings.values())):
            require(start == pos, 'string table boundary', pos, start)
            pos = self.d.index(b'\0', pos, self.end)+1
        require(not any(self.d[pos:self.end]), 'nonzero padding after strings')
        pos = self.end+8
        for start, b in sorted(self.buffers.items()):
            require(start == align(pos, 128) and not any(self.d[pos:start]), 'unaccounted IMAG bytes', start)
            pos = start + b['bytes']
        require(not any(self.d[pos:]), 'nonzero IMAG padding')
        if plan:
            require(plan['sha256'] == digest(self.d) and plan['buffers'] == sorted(self.buffers)
                    and plan['loop'] == self.result['animation']['loop'], 'animation manifest')
        self.result.update(records=len(self.regions), dictionaries=self.dict_count,
                           dictionary_entries=self.entries, object_refs=len(self.refs),
                           string_refs=len(self.strings), finite_metadata_floats=self.floats,
                           imag_offset=self.end, buffers=self.buffers, buffer_alignment=128,
                           buffer_refs=sum(len(b['references']) for b in self.buffers.values()))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('input', nargs='?', type=Path, help='standalone CIA, CXI, BNR or CGFX')
    source = cli.parse_args().input
    release = source is None
    source = source or BUILD/'BuckshotRoulette_R35.cia'
    report = dict(input=source.name, release_check=release, passed=False)
    try:
        data = unpack(source, report, release)
        plan = json.loads((OUT/'animation.json').read_bytes()) if release else None
        Audit(data, report).run(plan)
        report['passed'] = True
    except Exception as exc:
        report['error'] = f'{type(exc).__name__} {exc}'
        raise
    finally:
        REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print('PASS', report['cgfx'], report['cgfx_bytes'], 'bytes,', len(report['layers']), 'layers,',
          len(report['bones']), 'bones,', report['triangles'], 'triangles,', len(report['buffers']), 'buffers')
    for note in report['notes']:
        print('NOTE', note)


if __name__ == '__main__':
    main()

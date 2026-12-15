"""Verify every camera project file against its source and zero PCK alignment gaps."""
from hashlib import md5, sha256
from pathlib import Path
import struct
from workspace_paths import RAW

ROOT = Path(__file__).resolve().parent
SOURCES = {'res://' + name: ROOT/'project'/name for name in
           ('project.godot', 'camera.tscn', 'camera.gd')}
SOURCES['res://.godot/global_script_class_cache.cfg'] = ROOT/'project/global_script_class_cache.cfg'
for script in ('CameraShaker.gd', 'CameraSocket.gd'):
    SOURCES['res://scripts/' + script] = RAW/'scripts'/script


def validate_pack(pck, normalize=False):
    header = struct.unpack_from('<4s5IQ', pck)
    if header[:-1] != (b'GDPC', 2, 4, 1, 1, 0):
        raise ValueError('Expected unencrypted Godot 4.1.1 PCK v2')
    base = header[-1]
    count, = struct.unpack_from('<I', pck, 96)
    if count != len(SOURCES):
        raise ValueError('Unexpected PCK entry count')
    pos, ranges, files = 100, [], {}
    for _ in range(count):
        length, = struct.unpack_from('<I', pck, pos)
        pos += 4
        name = pck[pos:pos+length].rstrip(b'\0').decode('utf-8')
        pos += length
        offset, size, checksum, flags = struct.unpack_from('<QQ16sI', pck, pos)
        pos += 36
        lo = base + offset
        hi = lo + size
        data = pck[lo:hi]
        if name not in SOURCES or name in files or flags or hi > len(pck):
            raise ValueError(f'Invalid PCK entry {name}')
        if md5(data).digest() != checksum or data != SOURCES[name].read_bytes():
            raise ValueError(f'PCK differs from source {name}')
        files[name] = sha256(data).hexdigest()
        ranges.append((lo, hi))
    if not pos <= base <= len(pck):
        raise ValueError('Invalid PCK file base')
    for lo, hi in sorted(ranges) + [(len(pck), len(pck))]:
        if not 0 <= lo-pos < 32:
            raise ValueError('Overlapping files or unexpected gap in PCK')
        if normalize:
            pck[pos:lo] = bytes(lo-pos)
        elif any(pck[pos:lo]):
            raise ValueError('Nonzero PCK alignment gap')
        pos = hi
    return files


if __name__ == '__main__':
    staging = ROOT/'work/project/camera.staging'
    data = bytearray(staging.read_bytes())
    validate_pack(data, normalize=True)
    staging.write_bytes(data)
    files = validate_pack(staging.read_bytes())
    staging.replace(ROOT/'work/romfs/Game.pck')
    print(f'Game.pck {len(data)} bytes, {len(files)} verified entries, SHA-256 {sha256(data).hexdigest()}')

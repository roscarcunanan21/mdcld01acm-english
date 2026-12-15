"""Cut the two app partitions (miio_fw1, miio_fw2) out of a full flash dump.

usage: python split_dump.py original.bin [outdir]

Reads the partition table at 0x8000 of the dump, so no offsets have to be typed in. Only the two app
partitions are written; nothing else (Wi-Fi settings, Xiaomi token, ...) is copied out of the dump.
"""
import os
import struct
import sys

TABLE_OFFSET = 0x8000
WANTED = ('miio_fw1', 'miio_fw2')


def read_table(dump):
    entries = []
    for i in range(0, 0xC00, 32):
        e = dump[TABLE_OFFSET + i:TABLE_OFFSET + i + 32]
        magic, ptype, subtype, offset, size = struct.unpack('<HBBII', e[:12])
        if magic != 0x50AA:      # 0xAA 0x50 in the file; ends at the MD5 entry (0xEB 0xEB) or blank flash
            break
        name = e[12:28].split(b'\0')[0].decode('ascii', 'replace')
        entries.append((name, ptype, subtype, offset, size))
    return entries


def main(path, outdir='.'):
    with open(path, 'rb') as f:
        dump = f.read()
    if len(dump) < 0x9000:
        raise SystemExit('file is too small to be a full flash dump')
    table = read_table(dump)
    if not table:
        raise SystemExit('no partition table found at 0x8000: is this a full dump that starts at flash offset 0?')
    print('partitions found:')
    for name, t, s, off, size in table:
        print(f'  {name:12s} offset {off:#09x} size {size:#09x}')
    os.makedirs(outdir, exist_ok=True)
    for name in WANTED:
        hit = [e for e in table if e[0] == name]
        if not hit:
            raise SystemExit(f'partition {name!r} not found in the table')
        _, _, _, off, size = hit[0]
        if off + size > len(dump):
            raise SystemExit(f'{name}: partition ends at {off + size:#x} but the dump is only {len(dump):#x} bytes')
        data = dump[off:off + size]
        if data[0] != 0xE9:
            raise SystemExit(f'{name}: no ESP image header (0xE9) at {off:#x}')
        out = os.path.join(outdir, name + '.bin')
        with open(out, 'wb') as f:
            f.write(data)
        print(f'wrote {out} ({size} bytes, from {off:#x})')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:3])

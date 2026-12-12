import struct, sys, json

fw = open(sys.argv[1], 'rb').read()

segs = []
pos = 24
for _ in range(fw[1]):
    load, size = struct.unpack('<II', fw[pos:pos + 8])
    segs.append((load, size, pos + 8))
    pos += 8 + size

dl, ds, do = segs[0]
drom = fw[do:do + ds]


def vaddr(off):
    return dl + (off - do)


# index of every 4-byte word (aligned by vaddr) that points into the DROM segment
ptrs = {}
for load, size, off in segs:
    n = size // 4
    for i, (w,) in enumerate(struct.iter_unpack('<I', fw[off:off + n * 4])):
        if dl <= w < dl + ds:
            ptrs.setdefault(w, []).append(load + i * 4)

rows = []
cur = 0
for chunk in drom.split(b'\x00'):
    start = cur
    cur += len(chunk) + 1
    if len(chunk) < 2 or not any(c >= 0x81 for c in chunk):
        continue
    if not all((0x20 <= c < 0x7f) or c >= 0x81 for c in chunk):
        continue
    try:
        text = chunk.decode('gbk')
    except UnicodeDecodeError:
        continue
    refs = ptrs.get(vaddr(do + start), [])
    rows.append({'off': do + start, 'len': len(chunk), 'text': text, 'refs': refs})

for r in rows:
    print(f"{r['off']:#07x} len={r['len']:3d} refs={len(r['refs'])} {r['text']}")
print(len(rows), 'strings')
json.dump(rows, open('strings.json', 'w'), ensure_ascii=False, indent=1)

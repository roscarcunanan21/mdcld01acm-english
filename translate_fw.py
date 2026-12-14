"""Translate the GBK UI strings of a Xiaomi/Chunmi miio_app ESP32 image to English.

How it works
  * The Chinese strings sit in the flash-mapped DROM segment and are reached through
    32-bit pointers (literal pools in the code, pointer tables in data).
  * Every English string is written to a new block appended to the DROM segment.
    All pointers that point at the *start* of a Chinese string are retargeted to the
    English copy.  The old Chinese strings are left in place (so pointers into the
    middle of them, e.g. one-character glyph keys, keep working).
  * The DROM segment is extended to fill the gap before the code (IROM) segment, so the
    IROM segment keeps its exact file offset.  The four small RAM segments that used to
    fill that gap are moved to the end of the image.
  * The XOR checksum and the appended SHA-256 are recomputed.

usage: python translate_fw.py IN.bin OUT.bin [--allow-missing] [--frame START_SCREEN.bin] [--pictures]
"""
import hashlib
import struct
import sys

# old (GBK) text -> English.  Keep English short: the OLED is 128 px wide and the
# ASCII font is about 6 px per character (about 21 characters for the full width).
#
# The first selection screen (grill plate / induction hobs) only draws 2-byte GBK characters,
# so those two names use FULL-WIDTH Latin letters (GBK 0xA3xx), at most 5 cells of 22 px.
TRANSLATIONS = {
    # cooking modes
    '火锅': 'Hot Pot', '蒸煮': 'Steam', '汤粥': 'Soup', '炒菜': 'Stir-fry',
    '煎炸': 'Fry', '自定义': 'Custom', '烤肉': 'BBQ', '烤蔬菜': 'Grill Veg',
    '煎牛排': 'Steak', '煎饺': 'Dumplings', '炒饭': 'Fried Rice',
    # status
    '专用大烤盘': 'Ｇｒｉｌｌ', '电磁炉模式': 'Ｈｏｂ', '重置中': 'Resetting',
    '已连接': 'Connected', '连接失败': 'Conn Failed', '连接中': 'Connecting',
    '按下旋钮开始烹饪': 'Press knob to start',
    # errors
    '电压过低,请检查电源': 'Low voltage,chk power',
    '请将锅冷却后再用': 'Cool pan before use',
    '请检查进风口是否通畅': 'Check air inlet',
    '设备故障,请联系售后': 'Fault: call service',
    # labels
    '温度:': 'Temp:', '电压:': 'Volt:', '电流:': 'Curr:', '功率:': 'Power:',
    '左侧设备': 'Left Unit', '右侧设备': 'Right Unit',
    '联网:NET': 'Net:NET', '联网:FAIL': 'Net:FAIL', '分钟': 'min',
    # engineering / factory menu
    '工程模式': 'Eng. Mode', '功能检测': 'Func Test', '软件版本号': 'SW Version',
    '底部温度': 'Bottom Temp', 'IGBT温度': 'IGBT Temp',
    '左侧风扇测试': 'L Fan Test', '右侧风扇测试': 'R Fan Test', '触摸测试': 'Touch Test',
    '左侧最小功率校准': 'L Min Pwr Cal', '右侧最小功率校准': 'R Min Pwr Cal',
    '左侧最大功率校准': 'L Max Pwr Cal', '右侧最大功率校准': 'R Max Pwr Cal',
    '校准完成': 'Cal Done', '工厂老化': 'Burn-in', '循环老化': 'Cycle Burn-in',
    '左侧报错': 'L Error', '右侧报错': 'R Error', '双侧报错': 'Both Error',
}

# SHA-256 of the 1024 data bytes of the original Chinese start-up screen ("long-press either knob to start").
# Every picture is stored as a 6-byte header (32 01 00 80 00 40: 128 wide, 0x40 = 64 tall) + 1024 data bytes.
FRAME_SHA256 = '40ae85077f30ae343360cd9f18614863ebff353179a938ea9436edcc970d562d'

DROM_BASE = 0x3F400020
IROM_BASE = 0x400D0018


def parse(fw):
    """-> list of [load, size, data_offset] and the offset just past the last segment."""
    pos = 24
    segs = []
    for _ in range(fw[1]):
        load, size = struct.unpack('<II', fw[pos:pos + 8])
        segs.append([load, size, pos + 8])
        pos += 8 + size
    return segs, pos


def tail(fw, end):
    """checksum byte position for an image whose segments end at `end`"""
    return ((end + 15) // 16) * 16 - 1 if end % 16 else end + 15


def xor_checksum(fw, segs):
    cs = 0xEF
    for _, size, off in segs:
        for b in fw[off:off + size]:
            cs ^= b
    return cs


def check_image(fw):
    segs, end = parse(fw)
    cspos = tail(fw, end)
    ok_cs = fw[cspos] == xor_checksum(fw, segs)
    ok_sha = bytes(fw[cspos + 1:cspos + 33]) == hashlib.sha256(bytes(fw[:cspos + 1])).digest()
    return ok_cs and ok_sha


def build(header, seg_list):
    """seg_list: [(load, data)] -> complete image with checksum and SHA-256"""
    out = bytearray(header)
    out[1] = len(seg_list)
    for load, data in seg_list:
        out += struct.pack('<II', load, len(data)) + data
    cs = 0xEF
    for _, data in seg_list:
        for b in data:
            cs ^= b
    out += b'\x00' * (tail(out, len(out)) - len(out))
    out.append(cs)
    assert out[23] == 1, 'image has no appended SHA-256'
    out += hashlib.sha256(bytes(out)).digest()
    return out


def main(src, dst, allow_missing=False, frame=None, pictures=False):
    fw = bytearray(open(src, 'rb').read())
    assert check_image(fw), 'input image checksum/SHA-256 do not verify'
    segs, end = parse(fw)
    drom_i = next(i for i, s in enumerate(segs) if s[0] == DROM_BASE)
    irom_i = next(i for i, s in enumerate(segs) if s[0] == IROM_BASE)
    assert drom_i == 0 and irom_i == 5, 'unexpected segment layout'
    dl, ds, do = segs[drom_i]
    irom_hdr = segs[irom_i][2] - 8

    # every aligned 32-bit word in every segment that points into the DROM segment
    words = []
    for load, size, off in segs:
        data = bytes(fw[off:off + size // 4 * 4])
        for i, (w,) in enumerate(struct.iter_unpack('<I', data)):
            if dl <= w < dl + ds:
                words.append((off + i * 4, w))

    # locate each Chinese source string
    drom = bytes(fw[do:do + ds])
    found = {}
    cur = 0
    for chunk in drom.split(b'\x00'):
        start = cur
        cur += len(chunk) + 1
        if len(chunk) < 2 or not any(c >= 0x81 for c in chunk):
            continue
        try:
            text = chunk.decode('gbk')
        except UnicodeDecodeError:
            continue
        if text in TRANSLATIONS:
            assert text not in found, 'duplicate source string ' + text
            found[text] = (do + start, len(chunk))
    missing = sorted(set(TRANSLATIONS) - set(found))
    if missing:
        if not allow_missing:
            raise SystemExit('source strings not found: ' + ', '.join(missing))
        print('skipping strings this build does not contain: ' + ', '.join(missing))
        for text in missing:
            del TRANSLATIONS[text]

    # English block, 4-byte aligned strings, appended to the DROM segment
    block = bytearray()
    new_addr = {}
    for text, eng in TRANSLATIONS.items():
        new_addr[text] = dl + ds + len(block)
        block += eng.encode('gbk') + b'\x00'
        block += b'\x00' * (-len(block) % 4)
    new_ds = irom_hdr - 24 - 8
    assert new_ds % 4 == 0 and new_ds >= ds + len(block), 'English block does not fit'

    # retarget every pointer to the start of a Chinese string
    log = []
    for text, (off, n) in found.items():
        lo = dl + (off - do)
        exact = [woff for woff, w in words if w == lo]
        interior = [w - lo for _, w in words if lo < w < lo + n + 1]
        # make sure the aligned scan found every copy of the pointer value
        needle = struct.pack('<I', lo)
        total, p = 0, fw.find(needle)
        while p != -1:
            total += 1
            p = fw.find(needle, p + 1)
        if total != len(exact):
            raise SystemExit(f'{text!r}: pointer {lo:#x} has {total} raw matches, {len(exact)} aligned')
        if not exact:
            raise SystemExit(f'{text!r}: no pointers found')
        for woff in exact:
            fw[woff:woff + 4] = struct.pack('<I', new_addr[text])
        log.append(f'{off:#07x} {text}  ->  {TRANSLATIONS[text]}   '
                   f'(pointers retargeted: {len(exact)}'
                   + (f', interior refs kept at +{interior}' if interior else '') + ')')

    # optional: replace the pre-rendered 128x64 start-up screen bitmap (1024 bytes, SSD1306
    # page format).  The original is found by its SHA-256, so no vendor data is needed here.
    if frame:
        e = open(frame, 'rb').read()
        assert len(e) == 1024, 'start-up screen must be exactly 1024 bytes (128x64, 1 bit/pixel, page format)'
        pos = None
        for i in range(0, ds - 1024):
            if hashlib.sha256(fw[do + i:do + i + 1024]).hexdigest() == FRAME_SHA256:
                pos = i
                break
        if pos is None:
            raise SystemExit('original start-up screen bitmap not found in this image')
        hdr = bytes(fw[do + pos - 6:do + pos])
        assert hdr == bytes.fromhex('320100800040'), 'unexpected picture header: ' + hdr.hex(' ')
        fw[do + pos:do + pos + 1024] = e
        log.append(f'{pos:#07x} start-up screen bitmap replaced')

    if pictures:
        import pictures as pic
        n = pic.patch(fw, do, ds, log)
        if n == 0:
            raise SystemExit('no known pictures found in this image')

    # rebuild: DROM (extended) | IROM | the segments that followed IROM | the small RAM
    # segments that used to sit between DROM and IROM
    new_drom = bytes(fw[do:do + ds]) + bytes(block)
    new_drom += b'\x00' * (new_ds - len(new_drom))
    data = lambda s: bytes(fw[s[2]:s[2] + s[1]])
    order = [(dl, new_drom), (segs[irom_i][0], data(segs[irom_i]))]
    order += [(s[0], data(s)) for s in segs[irom_i + 1:]]
    order += [(s[0], data(s)) for s in segs[1:irom_i]]
    out = build(fw[:24], order)

    # sanity checks on the result
    assert check_image(out)
    nsegs, nend = parse(out)
    assert nsegs[1][2] - 8 == irom_hdr and nsegs[1][0] == IROM_BASE
    assert nsegs[1][2] % 0x10000 == IROM_BASE % 0x10000
    assert len(out) <= 0x160000, 'image no longer fits the 1.375 MB OTA slot'
    final = bytes(out) + b'\xff' * (len(fw) - len(out))
    open(dst, 'wb').write(final)

    print('\n'.join(log))
    print(f'\n{len(TRANSLATIONS)} strings translated')
    print(f'English block: {len(block)} bytes at {dl + ds:#x}; DROM {ds:#x} -> {new_ds:#x} bytes')
    print(f'image data ends at {len(out):#x} (slot is 0x160000); wrote {dst} ({len(final)} bytes)')


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--allow-missing', action='store_true',
                    help='skip strings the image does not contain (older builds lack 4 error strings)')
    ap.add_argument('--pictures', action='store_true',
                    help='also replace the small pre-drawn pictures (no pan, paused, updating, ...); needs Pillow')
    ap.add_argument('--frame', help='1024-byte replacement for the start-up screen (see gen_frame.py)')
    a = ap.parse_args()
    main(a.src, a.dst, a.allow_missing, a.frame, a.pictures)

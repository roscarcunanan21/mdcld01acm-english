"""Replace the small pre-drawn Chinese pictures (not text strings) with English ones.

Every picture in the firmware is a 6-byte header (32 01 00 W 00 H) followed by W*ceil(H/8) bytes in
SSD1306 page format (one byte = 8 vertical pixels, bit 0 on top).  Pictures are identified by the
SHA-256 of the part that holds the Chinese text, so only the known originals are touched.  Needs Pillow.
"""
import hashlib
import re

from PIL import Image, ImageDraw, ImageFont

FONT = '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf'

# name -> (width, height, text band (first row, last row), English text)
# Pictures are recognised by the SHA-256 of the pages (rows of 8 pixels) that hold the Chinese text,
# see KEY_PAGES: the error pictures keep their E-number on top and only the caption below is replaced.
SPECS = {
    'no_pan':    (63, 48, (6, 20),  'No pan'),       # 无锅具
    'updating':  (128, 64, (22, 41), 'Updating'),    # 升级中
    'paused':    (46, 16, (0, 15),  'Paused'),       # 已暂停
    'on':        (45, 16, (0, 15),  'On'),           # 已开启
    'service':   (63, 48, (32, 47), 'Service'),      # 请报修   (older slot only, under E10/E11/E12/E07/E08)
    'too_hot':   (60, 48, (33, 47), 'Too hot'),      # 温度过高 (older slot only, under E05)
    'bad_volt':  (59, 48, (33, 47), 'Bad volt'),     # 电压不符 (older slot only, under E03/E04)
}
KEY_PAGES = {'service': (4, 5), 'too_hot': (4, 5), 'bad_volt': (4, 5)}   # others: all pages
# (width, height, SHA-256 of the key pages of the original Chinese picture) -> spec name
ORIGINALS = {
    (63, 48, '509d48c3b0d0a94d3045b120706d07bab0ba0fded30b43b4dd69689e2cbe49ab'): 'no_pan',
    (128, 64, '53637187f158828d2cb0fe4d199af433ce67f0f548868a92caf98e96ca44f7ac'): 'updating',
    (46, 16, '4b8136a415296f727f24411bf41ca48ce39c7fa8a1c3d0c4ab77968baf60bf11'): 'paused',
    (45, 16, '364c49e308ab871bacc65075e3399756b8a48451f21a1c41f5aaffc74ce4ec21'): 'on',
    (63, 48, 'fdec2411a5bcda4663910b9b03bef9cb383a86d4ed8b7083a73d40e93e313463'): 'service',
    (60, 48, '1ebe1e26791fa8cbf4b3061095cbbbffae9bc4999161c27fa0139102aebb2bc3'): 'too_hot',
    (59, 48, '54cf3ebc50606ba44762811f28f7532c5e8c5010596165d1a39ad41f5071eb5f'): 'bad_volt',
}


def key_hash(name, data, w, h):
    p0, p1 = KEY_PAGES.get(name, (0, (h + 7) // 8 - 1))
    return hashlib.sha256(data[p0 * w:(p1 + 1) * w]).hexdigest()


def _get(d, w, x, y):
    return (d[(y // 8) * w + x] >> (y % 8)) & 1


def _band_has_text(d, w, band):
    return any(_get(d, w, x, y) for y in range(band[0], band[1] + 1) for x in range(w))


def render(name, data):
    """new picture data for `name`; rows outside the text band are kept"""
    w, h, (y0, y1), text = SPECS[name]
    pages = (h + 7) // 8
    img = Image.new('L', (w, pages * 8), 0)
    px = img.load()
    for y in range(pages * 8):
        if not (y0 <= y <= y1):
            for x in range(w):
                if _get(data, w, x, y):
                    px[x, y] = 255
    d = ImageDraw.Draw(img)
    d.fontmode = '1'
    bh = y1 - y0 + 1
    size = bh
    while size > 6:
        font = ImageFont.truetype(FONT, size)
        l, t, r, b = d.textbbox((0, 0), text, font=font)
        if r - l <= w - 2 and b - t <= bh:
            break
        size -= 1
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    d.text(((w - (r - l)) // 2 - l, y0 + (bh - (b - t)) // 2 - t), text, font=font, fill=255)
    out = bytearray(w * pages)
    for p in range(pages):
        for x in range(w):
            v = 0
            for k in range(8):
                if px[x, p * 8 + k]:
                    v |= 1 << k
            out[p * w + x] = v
    return bytes(out), img


def patch(fw, do, ds, log):
    """patch every known picture inside fw[do:do+ds] (bytearray); returns the number patched"""
    region = bytes(fw[do:do + ds])
    n = 0
    for m in re.finditer(rb'\x32\x01\x00(.)\x00(.)', region, re.S):
        w, h = m.group(1)[0], m.group(2)[0]
        size = w * ((h + 7) // 8)
        o = m.start() + 6
        cands = [nm for (cw, ch, _), nm in ORIGINALS.items() if (cw, ch) == (w, h)]
        for name in cands:
            if (w, h, key_hash(name, region[o:o + size], w, h)) in ORIGINALS:
                new, _ = render(name, region[o:o + size])
                fw[do + o:do + o + size] = new
                log.append(f'{o:#07x} picture {name} ({w}x{h}) replaced')
                n += 1
                break
    return n

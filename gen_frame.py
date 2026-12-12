# usage: python gen_frame.py [preview.png] [start_screen.bin]   (needs Pillow and the Liberation Sans font)
from PIL import Image, ImageDraw, ImageFont
import sys
lines = ["Long press", "either knob", "to start"]
font = ImageFont.truetype('/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf', 17)
# render at 1-bit; centred, 3 lines
img = Image.new('L', (128, 64), 0)
d = ImageDraw.Draw(img)
d.fontmode = '1'
lh = 20
y0 = (64 - lh * len(lines)) // 2 - 1
for i, t in enumerate(lines):
    w = d.textlength(t, font=font)
    d.text(((128 - w) // 2, y0 + i * lh), t, font=font, fill=255)
px = img.load()
out = bytearray(1024)
for p in range(8):
    for x in range(128):
        v = 0
        for k in range(8):
            if px[x, p * 8 + k]: v |= 1 << k
        out[p * 128 + x] = v
open(sys.argv[2] if len(sys.argv) > 2 else 'start_screen.bin', 'wb').write(out)
img.resize((512, 256), Image.NEAREST).save(sys.argv[1] if len(sys.argv) > 1 else 'start_screen_preview.png')

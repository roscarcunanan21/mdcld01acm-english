# English UI patch for the Xiaomi / Mijia dual induction cooker (MDCLD01ACM)

The front-panel OLED of the Xiaomi (Mijia / Chunmi) dual induction cooker is in Chinese.
This project translates it to English by patching the firmware of the ESP32 on the
front-panel board. It was done on one MDCLD01ACM (miot model `chunmi.ihcooker.double`).

> **Unofficial. Not affiliated with or endorsed by Xiaomi / Chunmi.**
> Flashing firmware can brick the front panel. There is mains-voltage electronics
> in the same appliance: unplug it from the wall and keep the cooker unplugged for all
> the steps below. You do everything at your own risk.

## What it changes

| Screen | Before | After |
|---|---|---|
| Start-up (after the Mijia logo) | 长按任一旋钮开始 | `Long press / either knob / to start` |
| First selection screen | 专用大烤盘 / 电磁炉模式 | `Grill` / `Hob` (full-width letters) |
| Modes | 火锅 蒸煮 汤粥 炒菜 煎炸 自定义 烤肉 烤蔬菜 煎牛排 煎饺 炒饭 | Hot Pot, Steam, Soup, Stir-fry, Fry, Custom, BBQ, Grill Veg, Steak, Dumplings, Fried Rice |
| Status | 已连接 连接失败 连接中 重置中 按下旋钮开始烹饪 | Connected, Conn Failed, Connecting, Resetting, Press knob to start |
| Errors | 电压过低… 请将锅冷却后再用 请检查进风口是否通畅 设备故障… | Low voltage, Cool pan before use, Check air inlet, Fault: call service |
| Labels / factory menu | 温度 电压 电流 功率 左侧设备 … | Temp, Volt, Curr, Power, Left Unit, … (49 strings in total) |

Also translated (small pre-drawn pictures): "No pan" (无锅具), "Updating" (升级中), "Paused" (已暂停), "On" (已开启),
and in the older slot the captions under the error codes: "Service" (请报修), "Too hot" (温度过高), "Bad volt" (电压不符).
Nothing in the networking code was changed, and the Wi-Fi settings, the Xiaomi token and the device ID live in other
partitions that are never touched. Verified after patching on the tested unit: the Xiaomi Home app still controls it, and Home Assistant (Xiaomi Miot integration) still works, including automations that announce cook and end times.

## How it works (short)

* The flash holds two copies of the app (`miio_fw1` at 0x10000, `miio_fw2` at 0x170000) and an
  `otadata` partition that says which one boots, like A/B slots on Android. Patch **both** copies
  so it does not matter which one boots.
* UI strings are plain GBK, reached through 32-bit pointers. The patcher writes the English
  strings into a new block and retargets every pointer that points at the start of a Chinese string.
  The old Chinese text stays in place because some glyph-lookup pointers point into the middle of it.
* Flash encryption and secure boot are off on this board, so a patched image only needs
  its XOR checksum and appended SHA-256 recomputed. The patcher does both.
* The first selection screen only draws 2-byte GBK characters, so those two names use
  full-width Latin letters (at most 5 cells of 22 px).
* The start-up text is not text: it is a 128×64 bitmap inside the firmware. The patcher finds
  it by SHA-256 and overwrites it with a bitmap made by `gen_frame.py`.

Details of the investigation are in [docs/NOTES.md](docs/NOTES.md).

## Requirements

* Python 3.9+, [esptool](https://github.com/espressif/esptool) v5, Pillow (for `gen_frame.py` and `--pictures`)
* A USB-to-TTL adapter (3.3 V logic) and soldering skills. The module has no USB port.
* Your **own** firmware dump. This repository contains no Xiaomi firmware.

## Usage

1. **Back up the whole flash first** (16 MB on the tested unit) and keep the file private: it
   contains your Wi-Fi password and Xiaomi token. Never upload it anywhere.
   ```
   esptool --port COM5 --baud 460800 --before no-reset read-flash 0 ALL original.bin
   ```
   (Download mode: bridge pad 7 (IO0) to pad 6 (GND), then tap pad 1 (EN) and pad 2 (GND). The pad
   numbering and adapter wiring are in [docs/NOTES.md](docs/NOTES.md).)
2. Cut the two app partitions out of the dump (it reads the partition table, nothing else is copied):
   ```
   python split_dump.py original.bin parts
   ```
   This writes `parts/miio_fw1.bin` and `parts/miio_fw2.bin`.
3. Build the English images:
   ```
   python gen_frame.py preview.png start_screen.bin
   python translate_fw.py parts/miio_fw2.bin miio_fw2_en.bin --frame start_screen.bin --pictures
   python translate_fw.py parts/miio_fw1.bin miio_fw1_en.bin --frame start_screen.bin --pictures --allow-missing
   esptool image-info miio_fw2_en.bin      # checksum and hash must say "valid"
   ```
   `--allow-missing` is needed for the older slot, which lacks four error strings.
4. Flash both slots, then power-cycle:
   ```
   esptool --port COM5 --baud 460800 --before no-reset write-flash 0x170000 miio_fw2_en.bin
   esptool --port COM5 --baud 460800 --before no-reset write-flash 0x10000  miio_fw1_en.bin
   ```
5. To undo: write the original partitions back, or `write-flash 0 original.bin`.

Edit `TRANSLATIONS` in `translate_fw.py` to change any wording. The English strings
are drawn in a 6 px font on most screens, about 21 characters across the full 128 px width.

## Tested on

| Slot | Build | App version |
|---|---|---|
| `miio_fw2` | Apr 1 2021, ESP-IDF v4.0.1 | 2.1.8_0012 |
| `miio_fw1` | Dec 7 2020, ESP-IDF v4.0.1 | not recorded |

One unit, one hardware revision. Other firmware versions will probably need new string
lists. The patcher refuses to run if it cannot find a string.

## Legal

The code in this repository is MIT licensed (see [LICENSE](LICENSE)). The firmware is
copyright of its owner; do not publish dumps or patched images. This project only provides tools.

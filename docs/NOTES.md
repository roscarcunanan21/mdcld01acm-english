# Notes

## Hardware (front-panel board)

* ESP-WROOM-32D module, 16 MB flash, OLED 128×64 on a 30-pin FPC connector, driven over SPI by the ESP32.
* Flash encryption and secure boot: **off** (checked with `espefuse summary`). Never write eFuses.
* The board has a 7-pad programming header. Hold the board so the pads run left to right with the
  **square pad on the left: that is pad 1**. On the tested unit (found with a multimeter):

  | Pad | Signal | Connect to |
  |---|---|---|
  | 1 (square) | EN (reset) | nothing, only tapped |
  | 2 | GND | adapter GND |
  | 3 | 3V3 | adapter 3.3 V output (never 5 V) |
  | 4 | module RXD0 (chip receive) | adapter **TX** |
  | 5 | module TXD0 (chip transmit) | adapter **RX** |
  | 6 | GND (beeps to pad 2) | another ground |
  | 7 | IO0 | nothing, bridged |

  TX and RX are crossed on purpose. Keep the cable to the power board (CN5) disconnected while
  flashing, and check the pads with a multimeter on your own board: revisions may differ.
  The board was powered from the adapter's 3.3 V.

### Entering download mode

1. Bridge **pad 7 to pad 6** (pulls IO0 to ground).
2. Tap **pad 1 and pad 2** together for a moment (resets the chip, which then starts in download mode).
3. Run esptool straight away with `--before no-reset`.

### Normal boot

Remove the bridge between pad 7 and pad 6, then tap pad 1 and pad 2 again or power-cycle.
If the bridge stays on, the chip goes back into download mode every time.

If esptool says `Failed to connect` or `Invalid head of packet`, the chip booted normally:
redo steps 1 and 2.

* On the bench the app prints `IIC read/write wrong` errors because the other I²C devices are
  not connected: harmless.

## Flash layout (tested unit)

| Name | Offset | Size |
|---|---|---|
| nvs | 0x9000 | 16 KB |
| otadata | 0xd000 | 8 KB |
| phy_init | 0xf000 | 4 KB |
| miio_fw1 (ota_0) | 0x10000 | 1.375 MB |
| miio_fw2 (ota_1) | 0x170000 | 1.375 MB |
| test | 0x2d0000 | 76 KB |
| mimcu | 0x2e3000 | 1 MB (empty) |
| coredump | 0x3e3000 | |
| minvs | 0x3f8000 | holds the Xiaomi credentials, keep private |
| icon1 | 0x400000 | 1 MB (settings/records, no pictures) |
| wordcode1 | 0x500000 | 5 MB, bitmap fonts |
| wordcode2 | 0xa00000 | 3 MB (empty) |
| wordcode3 | 0xd00000 | 3 MB, error / cook log |

## Image format

ESP-IDF v4.0.1 app image: header, segments, a XOR checksum byte (seed 0xEF) padded to
16 bytes, then an appended SHA-256. The bootloader checks both. Segments of the tested build:
DROM 0x3f400020, small DRAM/IRAM segments, IROM 0x400d0018, IRAM.
The patcher extends DROM to the start of the IROM segment so IROM keeps its file offset.

## Text rendering

* Fonts are in `wordcode1`: a GBK-ordered 12×12 font, then larger fonts (22×24 on the big screens).
* A table of 33 pre-drawn 22×24 glyphs (key string + 66 bytes + padding) is in DRAM, plus a 52-entry
  Latin letter table. The first selection screen only draws 2-byte characters, hence the full-width letters.
* Many Chinese strings have interior pointers to their last character, so the old strings are left in place.

## Start-up screen

After the Mijia logo the firmware shows a pre-rendered 128×64 bitmap (1024 bytes, 8 pages of
128 columns, bit 0 = top pixel of each page). It sits in the DROM segment at a non-aligned address.
The logo and other pre-drawn screens (e.g. 升级中, "upgrading") are stored the same way.
The patcher finds the start-up bitmap by its SHA-256.

## Other pictures

All pre-drawn pictures share one format: a 6-byte header `32 01 00 W 00 H` and W×ceil(H/8) data bytes
(page format). Chinese ones: 无锅具 (63×48), 升级中 (128×64), 已暂停 (46×16), 已开启 (45×16), and in the older
slot the error captions 请报修 / 温度过高 / 电压不符 under the E-code. `pictures.py` recognises them by the hash of
the text band and redraws only that band; the header is never touched (an earlier version overwrote the
height byte of the start-up picture, which made it invisible).

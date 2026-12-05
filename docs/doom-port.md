# DOOM Classic for the Hidizs AP80 Pro-X

A native, statically linked MIPS32LE port of Classic DOOM (built on open-source
[`doomgeneric`](https://github.com/ozkl/doomgeneric)) integrated directly into
Page 1 of the AP80 Pro-X main launcher screen — playable with both the
capacitive touchscreen and the physical hardware buttons/scroll wheel.

No WAD files or compiled binaries are distributed in this repository: you build
`ap80_doom` from open-source `doomgeneric` + `musl` and supply your own WAD
(e.g., freely distributable 1995 shareware `DOOM1.WAD`, Freedoom, or retail
`DOOM.WAD` / `DOOM2.WAD`).

## Architecture & AP80 Pro-X hardware specifics

### 1. Ingenic X1000E Smart LCD (SLCD) framebuffer
The AP80 Pro-X display (`/dev/fb0`, 360×480, 32-bpp BGRA, `line_length=1440`,
`smem_len=1384448`) is driven by an Ingenic `jz-fb` Smart LCD controller.
Writing to `mmap(/dev/fb0)` updates RAM only; the physical LCD panel does not
refresh until vendor ioctls (verified from `hiby_player` at `0x470840..0x470f90`)
trigger SLCD DMA:

- `0x80044620` (`JZFB_SET_SLEEP`) — wake display (`arg = &0`)
- `0x80044660` (`JZFB_GET_FREE_BUF`) — acquire active buffer index (`0` or `1`,
  each spaced by `(smem_len / 2) & ~3 = 692,224` bytes)
- `0x80044661` (`JZFB_START_DMA`) — push buffer to the LCD panel over DMA
- **Hardware pixel rotation:** even though `/dev/fb0` reports `xres=360, yres=480`,
  the physical SLCD DMA buffer is `480` pixels wide × `360` rows tall (90° CCW),
  so logical portrait pixel `(x, y)` maps to `fb32[(359 - x) * 480 + y]`
  (verified from `hiby_player` at `0x4709a0..0x4709ec`).

[tools/doom/doomgeneric_ap80.c](../tools/doom/doomgeneric_ap80.c) implements
these exact ioctls plus MIPS32 Linux 3.10-compatible `struct input_event`
(16-byte 32-bit `timeval`), MIPS `_IOR` bit-layout macros, and full GT9XX
Type-A multitouch (`SYN_MT_REPORT`, verified from `hgl_ts` at
`0x470560..0x4706ac`) alongside Type-B and single-touch fallback.

### 2. Portrait layout & controls (360×480)
- **Top `360×250`:** Classic 320×200 DOOM viewport (fingers never block the game).
- **Bottom `360×230`:** Unified-themed multi-touch gamepad HUD:
  - Top strip: `ESC`, `MAP` (`Tab`), `WEP` (cycle weapons), `RUN` (toggle run), `EXIT`
  - Left side: smooth virtual D-Pad (`UP` / `DN` / `LT` / `RT` with diagonal drag)
  - Right side: `USE`, `FIRE`, `ST L`, `ST R`, `OK` (`Enter`)
- **Physical buttons & wheel (active simultaneously):**
  - Play/Pause (`164`) → `FIRE`
  - Next (`163`) → `USE`
  - Prev (`165`) → cycle weapons
  - Volume wheel (`115`/`114`) → real ES9219C headphone hardware volume (shown on the cyan bar above the gamepad HUD)
  - Power (`116`) → `ESC` (hold ≥ 1.5 s to force-exit cleanly back to HiBy Music)

### 3. Native dual-ESS ES9219C headphone audio (SFX + MUS music)
[tools/doom/i_sound_ap80.c](../tools/doom/i_sound_ap80.c) provides a zero-dependency
native audio engine feeding stock `/usr/bin/aplay` (`hw:0,0`, `44100 Hz`, 16-bit
stereo PCM) and configuring the AP80 Pro-X ALSA card 0 (`ap80pro`) via stock
`/usr/bin/amixer`:

- **Verified ALSA controls:** `Output Port Switch` (`2` = 3.5 mm main headphone
  jack, `3` = 2.5 mm balanced auto-detected from `/sys/class/switch/balance/state`),
  `Left/Right Playback Volume` (using the stock `/usr/resource/ot_devices.json`
  `MDB` attenuation table), `Hardware Mute` (`0` on launch, cleanly restored to
  `1` on exit), and `isDSD=0` / `DOP_EN=0`.
- **16-channel stereo DMX SFX mixer:** parses native WAD `DS*` lumps with
  linear interpolation (`11025`/`22050 Hz` → `44100 Hz`) and classic DOOM stereo
  panning.
- **16-voice polyphonic DMX MUS synthesizer:** decodes native WAD `D_*` MUS
  lumps at 140 Hz (`315` samples/tick) with FM guitars, bass, pads, brass, and
  channel-15 percussion so *At Doom's Gate* (E1M1) and every level's soundtrack
  play directly out of the WAD with zero external libraries or soundfonts.

### 4. Clean launcher integration (no reboot needed)
- [tools/doom/patch_doom_launcher.py](../tools/doom/patch_doom_launcher.py)
  adds a **DOOM** tile wired to the dormant `launcher_iv_record` widget ID on
  Page 1 of `hiby_launcher.view` (moving `Step` to Page 2 bottom-left so zero
  stock features are removed) and adds `<doom>DOOM</doom>` to all 12
  `launcher.ini` language files.
- [patches/patch_hiby_player_sql.py](../patches/patch_hiby_player_sql.py) with
  `--doom-launcher` replaces the unused `launcher_iv_record` callback at
  `0x519cc0` with 9 deadlock-free raw MIPS32 Linux syscalls:
  `__NR_open("/tmp/launch_doom", O_CREAT|O_WRONLY, 0666)` followed by
  `__NR_exit_group(0)`.
- [tools/doom/hiby_player.sh](../tools/doom/hiby_player.sh) wraps
  `/usr/bin/hiby_player` in a loop: when `/tmp/launch_doom` is present, it runs
  [tools/doom/run_doom.sh](../tools/doom/run_doom.sh) with exclusive access to
  `/dev/fb0` and `/dev/input/*`, then seamlessly restarts `hiby_player` on exit.

## Building from source

Requires `clang`, `lld`, and `llvm-ar`/`llvm-ranlib` (no cross-GCC required):

```sh
# 1. Build static MIPS32LE musl sysroot
curl -fsSL https://musl.libc.org/releases/musl-1.2.5.tar.gz -o /tmp/musl.tar.gz
tar -xzf /tmp/musl.tar.gz -C /tmp
cd /tmp/musl-1.2.5
CC="clang --target=mipsel-linux-musl -march=mips32 -mabi=32 -mhard-float -mnan=legacy -fuse-ld=lld" \
AR=llvm-ar RANLIB=llvm-ranlib \
./configure --host=mipsel-linux-musl --prefix=/tmp/mipsel-sysroot --disable-shared
make -j$(nproc) install

# 2. Fetch doomgeneric and compile static MIPS32LE ap80_doom
curl -fsSL https://github.com/ozkl/doomgeneric/archive/refs/heads/master.tar.gz -o /tmp/dg.tar.gz
tar -xzf /tmp/dg.tar.gz -C /tmp
./tools/doom/build_ap80_doom.sh /tmp/doomgeneric-master/doomgeneric /tmp/mipsel-sysroot /tmp/ap80_doom
```

## Installing WADs

`/data/doom/run_doom.sh` automatically searches in priority order:
1. `/mnt/sd_0/doom/doom.wad` (or `DOOM.WAD`, `doom2.wad`, `DOOM2.WAD`, `doom1.wad`, `DOOM1.WAD`)
2. `/data/doom/DOOM1.WAD` (or `doom1.wad`)

Drop any retail Doom / Doom II WAD into `/mnt/sd_0/doom/` on your microSD card
to play the full retail episodes without touching `/data`.

## Rollback

Restore stock backups from `/data/ap80_stock_backup_doom/` (`/usr/bin/hiby_player.sh`,
`hiby_launcher.view`, and `str/*/launcher.ini`), remove `/data/doom/` and
`launcher/doom*.png`, and re-install a non-Doom `hiby_player` binary.

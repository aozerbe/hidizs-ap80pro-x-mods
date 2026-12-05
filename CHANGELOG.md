# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-12-05

Verified on-device audio milestone for DOOM Classic through the dual-ESS ES9219C headphone DAC.

### Added

- **Native dual-ESS ES9219C headphone audio for DOOM Classic** (`tools/doom/i_sound_ap80.c`):
  - Drives ALSA card 0 (`hw:0,0`, `44100 Hz` 16-bit stereo PCM) via stock
    `/usr/bin/aplay` and `/usr/bin/amixer` with automatic 3.5 mm headset /
    2.5 mm balanced jack routing (`Output Port Switch` + `/sys/class/switch/balance/state`)
    and clean `Hardware Mute` handoff on launch and exit.
  - 16-channel stereo DMX SFX mixer with linear resampling and classic DOOM
    stereo separation.
  - 16-voice polyphonic DMX MUS synthesizer (FM guitars, bass, pads, brass,
    and channel-15 percussion) playing classic DOOM music directly from WAD
    lumps with zero external libraries.
- **Physical volume wheel control in DOOM** (`tools/doom/doomgeneric_ap80.c`):
  maps the AP80 scroll wheel directly to real ES9219C hardware attenuation
  (using stock `ot_devices.json`'s `MDB` curve) with a live cyan volume bar
  above the touch control deck.

## [0.2.0] - 2026-12-05

Verified on-device milestone: true per-file **Latest added** timestamps, the complete **Unified Theme** port, and native **DOOM Classic** on the main launcher screen.

### Added

- **Per-file scanner timestamp fix (`0x6ea8ac`)** in `patch_hiby_player_sql.py`:
  changes `FindFirstFile` `flags` from `0` to `0x80000000` (`lui $6, 0x8000`)
  so `FindNextFile` calls `__xstat64()` on each file instead of clumping entire
  directories under their parent folder's timestamp. Verified on-device (657
  distinct `ctime` / 985 distinct `mtime` across 1,572 tracks) with full-library
  newest-first ordering as the new default.
- **Complete Unified Theme port** (`themes/ap80-unified/`): expanded from 14
  assets to 220 verified assets across all daily screens (Launcher, Now
  Playing, Quick Menus, Topbar, Category/Module/Lists, Volume wheel, Charge,
  DAC, Settings widgets, Screensaver, and cyan `config.ini` lyrics), fixing
  `manifest.txt` filtering and adding incremental `backup-missing.batch`.
- **DOOM Classic port & main-screen launcher integration** (`tools/doom/`,
  `docs/doom-port.md`): verified on-device static MIPS32LE `doomgeneric`
  backend with Ingenic X1000E SLCD DMA refresh (`0x80044660`/`0x80044661`),
  90° CCW `480×360` hardware framebuffer rotation (`fb32[(359 - x) * 480 + y]`),
  GT9XX Type-A multitouch gamepad + hardware button/wheel controls, Page-1
  launcher tile (`launcher_iv_record`), and deadlock-free raw-syscall handoff
  (`--doom-launcher`).
- Binary-safe ADB `sync:` push/pull support in `legacy_adb`, replacing fragile
  pseudo-terminal/hex transfer as the primary file-transfer path.
- Verified top-strip icon fix in `patch_resources.py`: index 3 of the
  songs-list module icon now uses the clock/recent normal and focus images in
  both module-label layouts.

### Changed

- The cap-50 Latest-added SQL variant is now verified on device; controlled
  scan testing confirmed newest-first behaviour and the approximately
  50-entry cap.

## [0.1.0] - 2026-11-28

Initial public release.

### Added

- `legacy_adb` — libusb ADB client implementing the legacy split-write USB
  framing required by the AP80 Pro-X gadget, with batch exec/pull/push/probe
  operations; `adb_probe` low-level diagnostic
- Firmware analysis tools: dependency-light UBIFS extractor for
  `update.upt`, MIPS ELF disassembly helper with `.dynsym` fallback
- Sorting mod patch scripts, hash-verified byte-exact against the on-device
  proven state: `patch_hiby_player_sql.py` (base variant proven on device;
  `--cap50` experimental) and `patch_resources.py` (songlist layout, listview
  clone, 12 language files)
- Documentation: firmware analysis, root-ADB access walkthrough, media
  database schema reference, sorting-mod guide, prior-art survey, project
  status page
- Build CI for the C tools

[0.2.1]: https://github.com/aozerbe/hidizs-ap80pro-x-mods/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/aozerbe/hidizs-ap80pro-x-mods/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/aozerbe/hidizs-ap80pro-x-mods/releases/tag/v0.1.0

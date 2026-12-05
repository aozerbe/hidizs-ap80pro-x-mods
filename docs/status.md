# Project status

Honest state of the research as of **2026-12-05**, on stock firmware
**2023-07-17**. Confirmed results are separated from experiments — please
read this before trusting anything.

## ✅ Confirmed working (verified on device)

| result | evidence |
|---|---|
| Root shell over USB | full shell service access, `uid=0(root)`, reproducible via [adb-access.md](adb-access.md) |
| Legacy split-write ADB framing diagnosis | modern adb fails at the first write; split-write probe immediately gets `CNXN` |
| `legacy_adb` batch client | used for all shell/pull/push operations; `push`/`pull` use the binary-safe ADB `sync:` service |
| Full onboard flash backup methodology | mtd0–mtd4 hash-verify exactly against device-side SHA256; mtd5 documented as live-UBI-unstable |
| UBIFS static extraction | [extract_ubifs_file.py](../tools/firmware/extract_ubifs_file.py) pulls files out of stock `update.upt` |
| Hidden fourth songlist entry exposed | patched resources installed and hash-verified on device |
| **Latest played** entry | works correctly; confirmed to be the existing 50-entry history behaviour |
| **Latest added** per-file timestamp scanner fix | 4-byte patch at `0x6ea8ac` (`move $6, $zero` → `lui $6, 0x8000`) enables per-file `__xstat64()` during library scans; verified on-device after rescan: 657 distinct `ctime` and 985 distinct `mtime` values across 1,572 tracks (up from ~7 folder-clumped buckets), full library newest-first (`c69a1283…` / `43366fc7…`) |
| Top-strip icon fix | verified on device: `hiby_module_label*.view` binds index 3 to the clock/recent icon |
| Complete **Unified Theme** port | 220 themed files (218 PNGs + `hiby_screensavers.view` + cyan `config.ini` lyrics), 0 dimension/mode mismatches, verified working on-device and frees ~700 KiB on `ubi0:rootfs` ([unified-theme-port.md](unified-theme-port.md)) |
| **DOOM Classic** main-screen port | static MIPS32LE `ap80_doom` (`doomgeneric` + `musl-1.2.5`) verified playing `DOOM1.WAD` on-device with Ingenic SLCD DMA refresh (`JZFB_GET_FREE_BUF`/`JZFB_START_DMA`), 90° CCW rotated `480×360` hardware framebuffer mapping, GT9XX Type-A multitouch gamepad + hardware button/wheel controls, native dual-ESS ES9219C headphone audio (16-channel stereo DMX SFX + 16-voice polyphonic DMX MUS music synth + live hardware volume wheel), deadlock-free raw-syscall launcher hook (`0x519cc0`), and clean exit back to HiBy Music ([doom-port.md](doom-port.md)) |
| Patch reproducibility | patch scripts regenerate every artifact byte-identically and self-verify hashes |

## 🧪 Experimental (boots or partially works — do not rely on)

None at the moment — all active mods in this repository have been verified end-to-end on device.

## ❌ Not working / unknown

| item | state |
|---|---|
| Large one-shot hex-encoded transfers | transport chokes (client rc 29) — obsolete; use sync-backed `push`/`pull` instead |
| Host-side SD writing in mass-storage mode | device enumerates as `c502:006c`; the reference Linux host lacks a matching usb-storage binding |
| Hidden database-export trigger | `hiby_player` embeds `cp /data/usrlocal_media.db /mnt/sd_0/` but the UI trigger is unidentified |
| Recovery updater behaviour | not reverse-engineered; unknown whether custom images are accepted |
| Firmware repack/flash | **never attempted** — format understood, updater enforcement unknown |

## Roadmap

1. Natural numeric sorting research (file explorer `1,2,10` ordering) —
   likely needs code patching, not just SQL strings.
2. Investigate the pinyin-collation patch from prior art on this binary.
3. Distant/optional: firmware repackaging — only after recovery updater
   behaviour is understood. **Not a goal of the current phase.**

## Contributing data points

The most valuable contributions right now are **test reports from other
devices/firmware builds**: does the legacy-ADB access path work on your
unit, and do the stock hashes match? See [CONTRIBUTING.md](../CONTRIBUTING.md).

# Project status

Honest state of the research as of **2026-11-28**, on stock firmware
**2023-07-17**. Confirmed results are separated from experiments — please
read this before trusting anything.

## ✅ Confirmed working (verified on device)

| result | evidence |
|---|---|
| Root shell over USB | full shell service access, `uid=0(root)`, reproducible via [adb-access.md](adb-access.md) |
| Legacy split-write ADB framing diagnosis | modern adb fails at the first write; split-write probe immediately gets `CNXN` |
| `legacy_adb` batch client | used for all shell/pull/push operations; `push`/`pull` now use the binary-safe ADB `sync:` service when available |
| Full onboard flash backup methodology | mtd0–mtd4 hash-verify exactly against device-side SHA256; mtd5 documented as live-UBI-unstable |
| UBIFS static extraction | [extract_ubifs_file.py](../tools/firmware/extract_ubifs_file.py) pulls files out of stock `update.upt` |
| Hidden fourth songlist entry exposed | patched resources installed and hash-verified on device |
| **Latest played** entry | works correctly; confirmed to be the existing 50-entry history behaviour |
| **Latest added** entry ordering | displayed order matches host-side `MEDIA_TABLE ORDER BY ctime desc` exactly — the dormant SQL path works |
| Patched player boots | device boots and runs with patched binary + patched resources; cap-50 variant hash `d7214a12…` is the current verified configuration |
| Patch reproducibility | patch scripts regenerate every artifact byte-identically and self-verify hashes |
| cap-50 Latest added | visually verified on device: the list ends at about 50 entries; fresh `SORTTEST 01..10` tracks appeared newest-first |
| Top-strip icon fix | verified on device: `hiby_module_label*.view` now binds index 3 to the clock/recent icon |

## 🧪 Experimental (boots or partially works — do not rely on)

| item | state |
|---|---|
| Scan timestamp granularity | controlled scan test confirmed newest-first behaviour, but files scanned in one directory/batch share `ctime`; within a tied batch ordering is not meaningful |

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


## Experimental

- **Unified Theme port (practical subset)** — see [unified-theme-port.md](unified-theme-port.md).

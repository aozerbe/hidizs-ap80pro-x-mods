# hidizs-ap80pro-x-mods

**Firmware research, root-access tooling, sorting mods, a complete Unified Theme port, and native DOOM Classic for the Hidizs AP80 Pro-X digital audio player.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-informational)
![Device: AP80 Pro-X](https://img.shields.io/badge/device-Hidizs%20AP80%20Pro--X-orange)
![Firmware: 2023-07-17](https://img.shields.io/badge/firmware-2023--07--17-lightgrey)
[![CI](https://github.com/aozerbe/hidizs-ap80pro-x-mods/actions/workflows/build.yml/badge.svg)](https://github.com/aozerbe/hidizs-ap80pro-x-mods/actions/workflows/build.yml)

> **⚠️ Warning**
> Everything here involves a root shell on a device that was never meant to
> have one. Mistakes can soft-brick the player UI or worse. **No firmware
> flashing is involved or recommended** — all mods are live file-level
> changes with rollback copies — but warranty is void and the risk is yours.
> Hidizs firmware and binaries remain Hidizs property and are **never
> distributed in this repository**: you patch your own files pulled from
> your own device.

## What works today

- **Root shell over USB.** Modern `adb` can't talk to this device at all —
  its legacy gadget expects each ADB message header and payload as *separate
  USB bulk writes*, so the very first connection write times out. The
  diagnosis, the hidden test-mode activation path, and a working
  libusb client are all here: [docs/adb-access.md](docs/adb-access.md),
  [tools/legacy-adb](tools/legacy-adb/).
- **A truly useful "Latest added" songlist entry.** The firmware ships a
  dormant recently-added view AND a scanner bug (`0x6ea8ac` passing `flags=0`
  to `FindFirstFile`) that stamped every file with its parent folder's date.
  The [sorting mod](docs/sorting-mod.md) exposes the view, fixes the 4-byte
  scanner flag so every rescan records true per-file `st_ctime`/`st_mtime`,
  and sorts the full library newest-first.
- **Complete Unified Theme port.** A 220-file dark obsidian + cyan-blue
  adaptation of [hiby-mods Unified Theme](docs/unified-theme-port.md) across
  all daily AP80 Pro-X screens (Launcher, Now Playing, Quick Menus, Library,
  Topbar, Volume wheel, Screensaver, and cyan lyric highlight).
- **DOOM Classic on the main launcher screen.** Native static MIPS32LE
  `doomgeneric` port with Ingenic SLCD DMA refresh, `480×360` rotated
  hardware framebuffer mapping, GT9XX multi-touch gamepad + physical
  button/wheel controls, full dual-ESS ES9219C headphone audio (stereo DMX
  SFX + built-in polyphonic MUS music synth + hardware volume wheel), and
  clean return to HiBy Music without rebooting:
  [docs/doom-port.md](docs/doom-port.md), [tools/doom/](tools/doom/).
- **Full firmware format documentation.** The `update.upt` package is
  ISO-9660 with a MIPS uImage kernel and a raw UBIFS rootfs — parseable and
  extractable with the included tooling: [docs/firmware-analysis.md](docs/firmware-analysis.md),
  [tools/firmware](tools/firmware/).
- **Media database internals.** Complete schema reference with the sorting
  relevant quirks (`pinyin_charater` [sic], scan-batch ctime clustering):
  [docs/media-database.md](docs/media-database.md).

## Quick start

```sh
# build the USB client
cd tools/legacy-adb && make

# on the device: USB mode → Dock, then Settings → About, tap the title
# repeatedly for hidden test mode; replug USB

adb kill-server     # free the interface from any modern adb
./legacy_adb my.batch my.status
```

Then pick any of the verified guides:

- **Latest added sorting & scanner fix:** [docs/sorting-mod.md](docs/sorting-mod.md)
- **Complete Unified Theme port:** [docs/unified-theme-port.md](docs/unified-theme-port.md)
- **DOOM Classic launcher port:** [docs/doom-port.md](docs/doom-port.md)
- **Full verified status:** [docs/status.md](docs/status.md)

## Repository map

| path | contents |
|---|---|
| [tools/legacy-adb/](tools/legacy-adb/) | libusb ADB client for the legacy split-write gadget (`legacy_adb`, `adb_probe`) |
| [tools/firmware/](tools/firmware/) | static firmware analysis: UBIFS extractor, MIPS disassembler helper |
| [tools/doom/](tools/doom/) | native MIPS32LE DOOM Classic display/input (`doomgeneric_ap80.c`), ES9219C audio/MUS synth (`i_sound_ap80.c`), builder, and launcher patcher |
| [patches/](patches/) | reproducible, hash-verified patch scripts for the sorting mod & scanner fix |
| [themes/ap80-unified/](themes/ap80-unified/) | complete AP80-native Unified Theme asset builder & legacy-ADB batch installer |
| [docs/firmware-analysis.md](docs/firmware-analysis.md) | firmware package/kernel/rootfs internals |
| [docs/unified-theme-port.md](docs/unified-theme-port.md) | complete Unified Theme port guide (verified on-device) |
| [docs/doom-port.md](docs/doom-port.md) | DOOM Classic port, Ingenic SLCD DMA notes, and launcher integration |
| [docs/adb-access.md](docs/adb-access.md) | root shell access walkthrough + flash map |
| [docs/media-database.md](docs/media-database.md) | SQLite library schema reference |
| [docs/sorting-mod.md](docs/sorting-mod.md) | the Latest-added mod guide |
| [docs/prior-art.md](docs/prior-art.md) | community projects this builds on |
| [docs/status.md](docs/status.md) | honest confirmed/experimental/failed status |

## Scope

- **In scope:** live modification over ADB, static firmware analysis,
  reproducible patch scripts, documentation.
- **Out of scope:** firmware repacking/flashing (format documented, updater
  behaviour unknown — treated as a separate, riskier project), distributing
  any proprietary Hidizs firmware or commercial game WAD files.

Patches are verified against stock firmware **2023-07-17**
(`hiby_player` SHA256 `ae41b427…`). Other builds are untested — the scripts
will refuse them rather than guess.

## Related work

This project builds on years of HiBy community reverse engineering —
[docs/prior-art.md](docs/prior-art.md) covers the hiby-firmware-tools
collation patch, hiby-mods, FW-tool, hiby_os_crack, and the promising
incomplete [Rockbox port](https://github.com/gsurkov/rockbox/tree/ap80prox)
that may eventually obsolete all of this.

## Contributing

Test reports — especially from other firmware builds — are the most valuable
contribution right now. One hard rule: **no proprietary firmware content in
pull requests**. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE). Applies only to this repository's original
content; Hidizs firmware remains the property of its respective owners.

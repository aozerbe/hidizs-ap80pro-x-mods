# Unified Theme port for the AP80 Pro-X

A complete AP80-native (360×480) adaptation of the
[hiby-mods Unified Theme](https://github.com/hiby-modding/hiby-mods) dark
obsidian + cyan-to-blue (`#19C9FB` → `#1B9DF7`) visual language.
**Status: verified working on-device (220 files, 0 dimension/mode mismatches).**

Upstream targets the HiBy R3 Pro II (480×720, different layouts). This package
combines resized MIT-licensed upstream art (see
`themes/ap80-unified/upstream-src/LICENSE.upstream`) with 200+ original SVG and
procedural redraws rendered at exact AP80 Pro-X native pixel sizes and color
modes (`RGB`/`RGBA`). No proprietary Hidizs/HiBy content is distributed:
stock-derived layout/config inputs (`hiby_screensavers.view`, `config.ini`) are
hash-locked and must be extracted from your own device.

## What it themes (220 files)

| Area | Device path | Changes |
|---|---|---|
| Global surfaces & chrome | `bg/`, `sub_back/`, `touch_set/` | Deep obsidian gradients, hairline borders, unified navigation tabs & back/settings icons |
| Home launcher | `launcher/` | 720×480 dark radial bg, all 8 tile icons (`player`, `bt`, `sysset`, `book`, `fm`, `step`, `theme`, `about`) + optional `doom` tile (normal + cyan-rimmed `_s`), page dots |
| Now Playing | `touch_playing_plane/`, `play_settings/` | Obsidian deck (`bg`, `buttom_bg`, shadows, default vinyl cover), cyan→blue play/pause pills, crisp prev/next/more/play-mode icons, upstream favourite stars, cyan→blue seekbar + white/cyan cursors |
| Topbar | `topbar/` | Green/blue-grey/amber 10×15 battery set, play/pause, BT, play modes, speaker, and output badges (`PO`, `LO`, `BAL`, `USB`, `ADB`, `BT`) |
| Pull-down & pull-up menus | `menu/` | Dark panels, modern circular toggle pills (replacing stock metallic discs), vertical cyan→blue brightness/volume sliders, mini transport controls |
| Library & lists | `category/`, `module/`, `touch_list/`, `playing/` | Unified category tiles (including `recent.png`), top-strip module icons (normal + cyan `_s`), obsidian list rows/scrollbars/dividers, dark rounded-square default tiles, upstream TF/OTG icons, cyan animated EQ indicator |
| Screensaver | `screensavers/` + `hiby_screensavers.view` | Dark atmospheric default bg, crisp geometric clock digits (`0`–`9`, `:`, `AM`/`PM`), centered upstream swipe-unlock arrow, transparent `lock.png` |
| System screens & lyrics | `volume/`, `charge/`, `dac/`, `usb/`, `touch_settings/`, `config.ini` | Unified cyan volume wheel overlay, charging battery/bolt, DAC & upstream USB icons, settings sliders/radios, and cyan active lyric highlight (`0x19c9fb`) |

## Build

Requires Python 3 with Pillow (`PIL`) and `rsvg-convert` (`librsvg`):

```sh
python3 themes/ap80-unified/build_assets.py
python3 themes/ap80-unified/patch_layouts.py \
    <stock hiby_screensavers.view> \
    themes/ap80-unified/generated/layout/theme1/hiby_screensavers.view \
    --config-in <stock config.ini> \
    --config-out themes/ap80-unified/generated/litegui/theme1/config.ini
python3 themes/ap80-unified/gen_install_batch.py
```

Both `hiby_screensavers.view` and `config.ini` are hash-locked to firmware
2023-07-17 and can be pulled from your device or extracted from `update.upt`.

## Install (legacy-ADB, temp-then-rename)

Requires hidden-test-mode root ADB — see [adb-access.md](adb-access.md).
Run from `themes/ap80-unified/generated/`:

```sh
cd themes/ap80-unified/generated
LEGACY=../../../tools/legacy-adb/legacy_adb

# 1. Backup stock files (use backup-missing.batch if upgrading from an earlier version)
$LEGACY batches/backup.batch backup.status

# 2. Push all files as *.tmp and compute on-device SHA256 hashes
$LEGACY batches/install-push.batch push.status
# Verify every hash in verify/chunk_*.out matches batches/expected-sha256.txt

# 3. Commit atomically + sync, then reboot
$LEGACY batches/install-commit.batch commit.status
```

The complete pack (~468 KiB total) is actually smaller than the stock glossy
PNGs it replaces, freeing ~700 KiB on `ubi0:rootfs`.

## Rollback

```sh
cd themes/ap80-unified/generated
$LEGACY batches/rollback-push.batch rbpush.status   # verify hashes
$LEGACY batches/rollback-commit.batch rbcommit.status
```

Rollback restores every backed-up stock file and deletes net-new files
(`screensavers/arrow.png`, `launcher/doom.png`, `launcher/doom_s.png`).

# Unified Theme port (practical subset) for the AP80 Pro-X

An AP80-native adaptation of selected [hiby-mods Unified Theme](https://github.com/hiby-modding/hiby-mods)
elements. **Status: experimental, not yet verified on-device.**

Upstream targets the HiBy R3 Pro II (480×720, different layouts); nothing
could be copied directly. This package re-creates the visual ideas at AP80
native pixel sizes. Upstream assets used here are MIT-licensed — see
`themes/ap80-unified/upstream-src/LICENSE.upstream`. No proprietary
Hidizs/HiBy content is distributed: stock-derived layout input must be
extracted from your own device, and the battery/cursor/progress images are
original redraws.

## What it changes

| Element | Device path | Change |
|---|---|---|
| Favourite star (in/out) | `litegui/theme1/touch_playing_plane/collect_*.png` | upstream 40×40 stars downscaled to native 22×22 |
| Seekbar progress + track | `touch_playing_plane/progress.png`, `progress_bg.png` | cyan→blue upstream gradient at native 320×1 |
| Seekbar cursor | `touch_playing_plane/cursor.png` | white disc (upstream style), native 9×11 |
| USB screen icon | `usb/usb.png` | upstream 300×300 downscaled to native 218×218 |
| TF/OTG explorer icons | `touch_list/tf.png`, `otg.png` | upstream 57×57 adapted to native 72×72 |
| Battery fill/shells | `topbar/battery*.png` | green fill, blue-grey shells, orange charge bolt — native 10×15, same alpha geometry as stock |
| Screensaver arrow | `screensavers/arrow.png` + patched `layout/theme1/hiby_screensavers.view` | upstream swipe-unlock arrow, horizontally centered; stock lock icon blanked with a transparent `lock.png` (it rendered as a second old-style arrow) |

Explicitly not included (upstream design doesn't map): launcher grid,
pull-down menu, dialogs, boot animation.

## Build

```sh
python3 themes/ap80-unified/build_assets.py        # generated/ PNGs + manifest
python3 themes/ap80-unified/patch_layouts.py \
    <stock hiby_screensavers.view> \
    themes/ap80-unified/generated/layout/theme1/hiby_screensavers.view
python3 themes/ap80-unified/gen_install_batch.py   # generated/batches/*
```

The stock `hiby_screensavers.view` can be pulled from the device
(`pull … /usr/resource/layout/theme1/hiby_screensavers.view`) or extracted
from `update.upt`. The patcher is hash-locked to firmware 2023-07-17 and
refuses anything else.

## Install (legacy-ADB, temp-then-rename)

Requires hidden-test-mode root ADB — see [adb-access.md](adb-access.md).
All batches use paths relative to `themes/ap80-unified/generated/`; run from
there. Check status files after every step.

```sh
cd themes/ap80-unified/generated
LEGACY=../../../tools/legacy-adb/legacy_adb

# 1. one-time backup of stock files (keep backup-stock/ safe!)
$LEGACY batches/backup.batch backup.status

# 2. push as *.tmp, then compare the on-device hashes
$LEGACY batches/install-push.batch push.status
cat batches/expected-sha256.txt        # expected values
# inspect verify/*.out — every hash must match before continuing

# 3. commit
$LEGACY batches/install-commit.batch commit.status

# 4. restart the player UI (or reboot) to reload resources
```

## Rollback

```sh
cd themes/ap80-unified/generated
$LEGACY batches/rollback-push.batch rbpush.status   # verify hashes again
$LEGACY batches/rollback-commit.batch rbcommit.status
```
Rollback also deletes the net-new `screensavers/arrow.png`.

## Known limitations

- The 10×15 battery and 320×1 progress bar leave zero room for detail;
  they are flat-color redraws "in upstream spirit", not scaled copies.
- The screensaver arrow is always visible on the screensaver (upstream
  behaves the same). The stock lock icon is a transparent placeholder —
  verified on-device that the stock graphic rendered as a duplicate
  old-style arrow next to the new one.
- TF/OTG icons are upscaled 57→72 and may be slightly soft.
- Visual feedback may warrant a revision round — coordinates in
  `patch_layouts.py` are first-pass estimates.

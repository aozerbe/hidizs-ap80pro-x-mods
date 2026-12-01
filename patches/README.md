# patches — reproducible mod transformations

These scripts transform **your own copies** of the stock firmware files into
the modded versions. Nothing proprietary is distributed in this repository:
no firmware images, no binaries, no extracted UI resources. You pull the
stock files from your own device (or your own firmware download), patch
them locally, and push the results back — the standard modding-community
approach.

## Why hash verification is built in

Both scripts hard-fail unless every input matches the stock firmware
**2023-07-17** SHA256 exactly, and self-check every output against the
values proven on-device. Binary patches and UI resource layouts are
version-specific: applying them to a different firmware build can soft-brick
the player UI or worse. If your hashes differ, stop and open an issue
instead of forcing it.

## patch_hiby_player_sql.py

Length-preserving SQL patch: redirects the dormant *recently added* songlist
query from the (normally empty) scan-delta table `RECENT_TABLE` to the full
library `MEDIA_TABLE`. File size, offsets and control flow are unchanged —
only bytes inside two SQL string literals are rewritten.

```sh
python3 patch_hiby_player_sql.py hiby_player.stock hiby_player.patched
python3 patch_hiby_player_sql.py --cap50 hiby_player.stock hiby_player.cap50   # verified on device
```

| variant | output SHA256 (first 16) | status |
|---|---|---|
| base | `2d715019ae29dce0…` | proven on device |
| `--cap50` | `d7214a12ba18e01e…` | verified on device — Latest added ends at about 50 entries |

## patch_resources.py

UI resource patch: exposes the hidden fourth songlist entry (icon + label),
creates the `recent_add` list row layout, adds the missing fourth top-strip
clock icon binding in both module-label layouts, and adds the `Latest added` /
`Latest played` strings in 12 languages (UTF-16LE/CRLF preserved).

```sh
python3 patch_resources.py STOCK_DIR OUT_DIR
```

`STOCK_DIR` must contain `hiby_main_songlist.view`,
`hiby_module_label.view`, and `vg_listview_history.listview` plus any subset of the twelve
`<lang>__songlist.ini` files — see the script docstring for exact filenames.
Every output is verified against the on-device proven hashes before being
written.

## Obtaining the stock files

Either pull them live from the device with
[legacy_adb](../tools/legacy-adb/README.md) once you have root shell access:

```text
pull	hiby_main_songlist.view	/usr/resource/layout/theme1/hiby_main_songlist.view
pull	hiby_module_label.view	/usr/resource/layout/theme1/hiby_module_label.view
pull	vg_listview_history.listview	/usr/resource/layout/theme1/listview/vg_listview_history.listview
pull	english__songlist.ini	/usr/resource/str/english/songlist.ini
pull	hiby_player.stock	/usr/bin/hiby_player
```

or extract them offline from `update.upt` with
[extract_ubifs_file.py](../tools/firmware/README.md).

## Rollback

Before pushing anything patched, back up the originals on the device itself
(the [sorting mod guide](../docs/sorting-mod.md) walks through this — the
reference copy lives at `/data/ap80_stock_backup_sorting/`). Rolling back is
pushing the untouched backups back and restarting the player. Since no
firmware is ever flashed, a factory reset or firmware reinstall also
restores everything.

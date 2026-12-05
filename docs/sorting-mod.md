# The sorting mod: Latest added in the songlist menu

The stock songlist menu has three entries: My Favorites, Recents (play
history), Playlists. But the firmware ships a **dormant fourth entry** — a
"recently added" view whose UI assets, list layout wiring, and SQL prepared
statements all exist in the stock image, unused.

This mod exposes it:

- **Latest played** — the former *Recents* entry, renamed to what it
  actually is: the existing 50-entry play history.
- **Latest added** — the dormant entry, wired to the full media library
  ordered by scan time (`MEDIA_TABLE ORDER BY ctime desc`).

Everything is applied live over ADB. **No firmware flashing, no repacking,
no persistent partition changes** — and rollback is a file copy away.

> **Firmware scope:** verified on stock firmware **2023-07-17** only. The
> patch scripts hard-verify every input and output hash; do not force them
> onto other builds.

## What changes, technically

| piece | stock behaviour | patched behaviour |
|---|---|---|
| songlist menu layout | 3 entries visible | 4th entry (recent icon + label) visible |
| list row layout | only `vg_listview_history` exists | added `vg_listview_recent_add` clone |
| top module strip | songs-list icon has only indices 0–2 | added index-3 clock/recent normal+focus images |
| language strings (12 languages) | `<history>` = "Recents" etc. | `<history>` = "Latest played" wording + new `<recent_add>` string |
| hidden prepared statement 1 | `SELECT * FROM RECENT_TABLE ORDER BY ctime desc limit ? offset ?` | reads `MEDIA_TABLE` instead (full library newest-first) |
| hidden prepared statement 2 | `SELECT COUNT(id) FROM RECENT_TABLE` | counts `MEDIA_TABLE` instead |
| library scanner `0x6ea8ac` | `move $6, $zero` (`FindFirstFile` `flags=0`, skips per-file `stat64`) | `lui $6, 0x8000` (enables per-file `st_ctime`/`st_mtime` on every scan) |

The SQL and scanner patches are both length-preserving — binary size, offsets,
and control flow are untouched. `RECENT_TABLE` is a scan-delta table that is
normally empty, which is why the dormant feature never showed anything;
`MEDIA_TABLE` matches its schema exactly. Fixing `0x6ea8ac` resolves the stock
folder-timestamp clustering bug so newly copied files inside existing folders
immediately sort to the top after a library rescan.

## Prerequisites

1. Root shell access — follow [adb-access.md](adb-access.md) and verify
   `id` returns `uid=0(root)`.
2. Stock `hiby_player` pulled and hash-verified
   (`ae41b427118477921b5a2617589aa3cdf6cbbfe25f2a953b3dffbbe07270f4ea`).
3. Stock resource files pulled or extracted — see
   [patches/README.md](../patches/README.md#obtaining-the-stock-files).

## Step 1 — back up on the device itself

```text
exec	backup.out	mkdir -p /data/ap80_stock_backup_sorting && cp /usr/bin/hiby_player /data/ap80_stock_backup_sorting/ && cp /usr/resource/layout/theme1/hiby_main_songlist.view /data/ap80_stock_backup_sorting/ && cp /usr/resource/layout/theme1/hiby_module_label.view /data/ap80_stock_backup_sorting/ && cp /usr/resource/layout/theme1/hiby_module_label_c.view /data/ap80_stock_backup_sorting/ && cp -r /usr/resource/str /data/ap80_stock_backup_sorting/str
```

`/data` is a writable partition that survives reboots — the backup is safe
there even if the root filesystem is later restored.

## Step 2 — patch locally

```sh
python3 patches/patch_hiby_player_sql.py hiby_player.stock hiby_player.patched
python3 patches/patch_resources.py stock_resources/ patched_resources/
```

Both scripts must report hash verification. If they refuse anything, stop —
your firmware build differs.

## Step 3 — push the patched files

```text
push	hiby_player.patched	/usr/bin/hiby_player
push	patched_resources/hiby_main_songlist.view	/usr/resource/layout/theme1/hiby_main_songlist.view
push	patched_resources/hiby_module_label.view	/usr/resource/layout/theme1/hiby_module_label.view
push	patched_resources/hiby_module_label_c.view	/usr/resource/layout/theme1/hiby_module_label_c.view
push	patched_resources/vg_listview_recent_add.listview	/usr/resource/layout/theme1/listview/vg_listview_recent_add.listview
push	patched_resources/english__songlist.ini	/usr/resource/str/english/songlist.ini
```

Add one `push` line per language you patched. Then verify on-device:

```text
exec	verify.out	busybox sha256sum /usr/bin/hiby_player /usr/resource/layout/theme1/hiby_main_songlist.view /usr/resource/layout/theme1/hiby_module_label.view /usr/resource/layout/theme1/hiby_module_label_c.view /usr/resource/layout/theme1/listview/vg_listview_recent_add.listview
```

Compare against the expected values printed by the patch scripts.

## Step 4 — restarting the player safely

**Read this before touching anything.** `/usr/bin/hiby_player.sh` **reboots
the device when its foreground player exits**. If you simply `killall
hiby_player`, the wrapper script's player exits and the device reboots —
usually harmless, but it can leave a half-written file if you are mid-push.
The safe sequence:

1. kill the *wrapper script* first (`hiby_player.sh`), then the player;
2. never start two player instances;
3. alternatively, just reboot cleanly — the patched files are already in
   place.

After a clean power cycle the player boots with the patched binary (proven
on device).

## Step 5 — verify

Open the songlist menu. You should see four entries. **Latest added** lists
your library newest-scan-first; cross-check a few albums against
`SELECT name FROM MEDIA_TABLE ORDER BY ctime desc` on the host copy of the
database.

## Known limitations

- **Rescan required after installing the scanner fix**: existing rows keep
  their old folder-clumped `ctime` until you run **Update Database** once with
  the patched binary (`c69a1283…` or `43366fc7…`). After one rescan, every
  track receives its true per-file filesystem `st_ctime`/`st_mtime`
  ([media-database.md](media-database.md#the-stock-ctime-clustering-bug-and-4-byte-fix)).
- **Low free space on `/`**: `ubi0:rootfs` only has ~4.5 MiB free while
  `hiby_player` is 7.1 MiB. Stage the patched binary in `/data/hiby_player.new`,
  verify its SHA256, stop `hiby_player.sh` then `hiby_player`, replace
  `/usr/bin/hiby_player`, re-verify SHA256, remove `/data/hiby_player.new`, and
  `sync` before rebooting.
- **Optional `--cap50`**: pass `--cap50` if you prefer capping Latest added at
  50 tracks; the default is now full-library newest-first.

## Rollback

```text
push	hiby_player.stock	/usr/bin/hiby_player
```

plus re-push the backed-up resource files from step 1 (or copy them back
on-device from `/data/ap80_stock_backup_sorting/`), then reboot. Since no
firmware partition was ever written, a stock firmware reinstall also
restores everything.

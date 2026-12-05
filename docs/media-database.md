# The media library database

`/data/usrlocal_media.db` — SQLite 3, UTF-8. This is the library index the
player UI reads; understanding it is the key to every sorting question.

## Table inventory

Principal media tables — all share the same wide schema:

```
id, path, name, album, artist, genre, year, dis_id, ck_id, has_child_file,
begin_time, end_time, cue_id, character, size, sample_rate, bit_rate, bit,
channel, format, quality, album_pic_path, lrc_path, track_gain, track_peak,
ctime, mtime, pinyin_charater, album_artist     PRIMARY KEY(id, path, cue_id)
```

| table | role |
|---|---|
| `MEDIA_TABLE` | the full scanned library |
| `MEDIA2_TABLE` | secondary media set (subset) |
| `MEDIA3_TABLE` | third media set (observed empty) |
| `RECENT_TABLE` | **scan-delta table — normally empty**; the dormant recently-added query reads it |
| `HISTORY_TABLE` | play history, observed capped at 50 rows — the *Latest played* entry |
| `COLLECT_TABLE` / `COLLECT_OPERATE_TABLE` | favourites |
| `SEARCH_TABLE` | search results snapshot |
| `m3u_1`, `M3U_TABLE`, `PLAYLIST_TABLE` | playlist state |

Sorting/index tables:

| table | role |
|---|---|
| `ALBUM_TABLE`, `ARTIST_TABLE`, `ALBUM_ARTIST_TABLE`, `GENRE_TABLE` | entity indexes with `character`, `cn`, `ctime`, `mtime`, `pinyin_charater` (albums also `mqa`) |
| `ALBUM2_TABLE`, `ARTIST2_TABLE`, … | parallel `*2_TABLE` copies of each index |
| `CTIME_TABLE`, `MTIME_TABLE` | media-id ordering indexes by creation/modification time — row counts match `MEDIA_TABLE` exactly |
| `SORT_TABLE` | observed **empty**; presumably a user/factory sort-state slot |
| `FORMAT_TABLE` / `FORMAT2_TABLE` | codec/format index |

Books/bookmarks use parallel `BOOK_*` tables. `INFO_TABLE` holds album
metadata blobs. `STEP_TABLE` is a step counter. `VERSION_TABLE`/`COUNT_TABLE`
are bookkeeping.

Notable details:

- The pinyin column is spelled **`pinyin_charater`** (sic) everywhere —
  match the typo exactly in any SQL you write.
- `character` (a SQL keyword!) holds the alphabetical index letter; queries
  quote it or use it bare depending on context.
- `dis_id`/`ck_id` are disc/track numbers; `cue_id` supports multi-track
  CUE sheets within one file row set.
- `ctime`/`mtime` are Unix timestamps populated by `hiby_player`'s library
  scanner via `FindFirstFile` (`0x46c340`) / `FindNextFile` (`0x46c240`).

## The stock `ctime` clustering bug (and 4-byte fix)

On stock firmware **2023-07-17**, every track in a directory shares the **same**
`ctime` and `mtime` — specifically its **parent directory's** filesystem
timestamp rather than the file's own timestamp. Earlier notes assumed this was a
scan-batch timestamp, but disassembling `hiby_player` revealed the real cause:

- The main library scanner at `0x6ea8b4` calls `FindFirstFile` (`0x46c340`) with
  `flags = 0` (`move $6, $zero` at `0x6ea8ac`) instead of `0x80000000`
  (`lui $6, 0x8000`, which stock `hiby_player` already passes at `0x435a48`,
  `0x432090`, `0x52b704`, and `0x52ba40`).
- Because bit 31 of `flags` is 0, `FindNextFile` (`0x46c240`) skips
  `__xstat64()` on individual files, leaving `find_data.ctime`/`mtime` stuck at
  the parent directory's timestamp from `FindFirstFile`.
- On an exFAT SD card where each file has accurate 2-second-resolution
  `st_ctime` and `st_mtime`, patching that single 4-byte instruction at
  `0x6ea8ac` (`21 30 00 00` → `00 80 06 3c`, now included by default in
  [patch_hiby_player_sql.py](../patches/patch_hiby_player_sql.py)) makes every
  library rescan record true per-file timestamps across `MEDIA_TABLE`,
  `CTIME_TABLE`, and `MTIME_TABLE` (verified on-device: distinct `ctime` jumped
  from ~7 folder buckets to **657 distinct `ctime` / 985 distinct `mtime`**
  values across 1,572 tracks).

## Inspecting the database yourself

Pull it with legacy_adb (`pull usrlocal_media.db /data/usrlocal_media.db`)
or copy it to the SD card — `hiby_player` embeds the command string
`cp /data/usrlocal_media.db /mnt/sd_0/`, suggesting a hidden export trigger
exists in the UI, not yet identified. Then any SQLite client works:

```sh
sqlite3 usrlocal_media.db '.schema MEDIA_TABLE'
sqlite3 usrlocal_media.db 'SELECT name,ctime FROM MEDIA_TABLE ORDER BY ctime desc LIMIT 20'
```

**Read-only inspection is always safe.** Writing the database live is
possible but any library rescan can regenerate rows and undo manual edits —
treat database writes as ephemeral unless proven otherwise.

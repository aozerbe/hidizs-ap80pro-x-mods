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
- `ctime`/`mtime` are Unix timestamps of when the row entered the library /
  file metadata changed — **not** filesystem timestamps.

## The ctime clustering problem

`ctime` reflects the scan batch, not the calendar order files appeared on
the card. On the reference device, the overwhelming majority of the library
shares *one* mass-scan `ctime` value, with only recent smaller batches
distinct. Consequences for `ORDER BY ctime desc` (the
[sorting mod](sorting-mod.md) ordering):

- recently copied batches order correctly and meaningfully;
- everything from the initial mass scan is one giant tie — within it, order
  is arbitrary (effectively scan order);
- copying albums to the card in small batches over time produces a more
  useful Latest-added view than one giant initial sync.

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

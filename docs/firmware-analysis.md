# AP80 Pro-X firmware analysis

Technical analysis of the stock `update.upt` firmware image, version
**2023-07-17** (`ap80prox`). Everything here was established by static
inspection — no flashing was involved or is required.

## Executive summary

The AP80 Pro-X firmware is modifiable in principle. The update package is
not encrypted or obviously signed: it is an ISO-9660 image containing a MIPS
Linux kernel and a raw UBIFS root filesystem, with only MD5 checksums in
`UPDATE.TXT`. Existing community tools already know how to unpack and repack
this firmware family, and the main player binary contains enough SQL text
and dynamic symbols to make sorting-oriented patching realistic.

The safest practical route is live modification over root ADB access — not
firmware flashing:

1. Enable the stock USB **Dock** mode plus the hidden test mode and confirm
   shell access — see [adb-access.md](adb-access.md).
2. Back up `/usr/bin/hiby_player` and `/data/usrlocal_media.db`.
3. Test modifications live through the shell before changing anything
   persistent.
4. Apply small length-preserving patches — see
   [sorting-mod.md](sorting-mod.md) for a proven example.
5. Treat rebuilding `SYSTEM.UBI` and flashing a custom `.upt` as a separate,
   riskier project — the recovery updater has not been reverse-engineered.

## Firmware package format

`update.upt`:

- Size: 57,028,608 bytes
- SHA256: `6a4dc64a0c2d41faf88045882cf8791b9b6877473512d5cf82dd6afc8da55e3f`
- Actual format: ISO-9660, despite the `.upt` extension

ISO contents:

| File | Size | Meaning |
|---|---:|---|
| `SYSTEM.UBI` | 54,091,776 | raw UBIFS root filesystem image, not a UBI container |
| `UIMAGE.BIN` | 2,573,483 | gzip-compressed U-Boot legacy MIPS Linux kernel image |
| `UPDATE.TXT` | 260 | update manifest with MD5 checksums |
| `VERSION.TXT` | 75 | product/version metadata |
| `_GITIGNO` | 4 | vestigial/build artifact |

`VERSION.TXT`:

```ini
version={
        name=ap80prox
        ver=2023-07-17T11:16:32+08:00
}
```

`UPDATE.TXT` checksums:

- kernel MD5: `2ef965db524f8e0e0be148743cb0e939`
- rootfs MD5: `5f8f7527b7b5f9c98dd775025b33d5bc`
- rootfs uses `full_upgrade=yes`

No public key, signature block, or cryptographic signature metadata is
visible in the update package. This does **not** prove the recovery updater
accepts arbitrary images; the updater may enforce structural details
strictly. It does mean that known community repackaging workflows only need
to regenerate the MD5 entries.

## Kernel and rootfs format

`UIMAGE.BIN`:

- U-Boot legacy uImage, OS: Linux
- architecture: MIPS, little-endian
- kernel version: `3.10.14`
- compiler: Ingenic GCC 4.7.2
- build timestamp: `Mon Jul 17 11:15:33 CST 2023`
- load address `0x80010000`, entry point `0x803f4180`

`SYSTEM.UBI` is actually raw `mkfs.ubifs` output:

- node magic: `0x06101831`
- LEB size: 126,976 bytes (`0x1f000`)
- minimum I/O size: 2048
- image size: exactly 426 LEBs
- maximum LEB count used by community tooling: 480
- compression: LZO for most compressible file data
- UBIFS format version: 4

The same parameters appear in [snoopy112/FW-tool](https://github.com/snoopy112/FW-tool)
for AP80-family devices:

```sh
mkfs.ubifs -x lzo -m 2048 -e 126976 -c 480 ...
```

A purpose-built parser ([tools/firmware/extract_ubifs_file.py](../tools/firmware/extract_ubifs_file.py))
enumerates the image without proprietary tools:

- 2,080 inodes: 1,591 regular files, 177 directories, 312 symlinks
- no hardlink complexity in the stock image
- file ownership: uid/gid `1009:1009` (not root — repacking must preserve this)

## Runtime layout and startup

Important paths embedded in the firmware:

| path | role |
|---|---|
| `/usr/bin/hiby_player` | main player binary |
| `/usr/bin/hiby_player.sh` | player launcher |
| `/data/usrlocal_media.db` | music library SQLite database |
| `/mnt/sd_0`, `/mnt/sd_1` | first/second SD card |
| `/mnt/udisk_*` | USB storage |

Startup observations:

- `/etc/init.d/S92_03_start_music_player` starts the player.
- The launcher checks `/ui_data/player` before falling back to
  `/usr/bin/hiby_player.sh` — a potential launcher hook, though it is not
  yet known whether/how `/ui_data` is mounted on this model.
- `/data` is a writable UBI/UBIFS volume prepared by `/usr/bin/early_mount`.
- The root filesystem is remounted writable during startup.
- `/etc/inittab` respawns `-/bin/sh` on the console without a login step;
  if the serial console is accessible it may provide a root shell.
- The launcher script **reboots the device when the foreground player
  exits** — critically important when restarting the player manually, see
  [sorting-mod.md](sorting-mod.md#restarting-the-player-safely).

Unusually useful debugging tools shipped in the image: `adbd` and `adb`,
`sshd` and `scp`, `strace`, `sudo`, BusyBox, UBI/MTD utilities,
`nor_ota_update`.

## `hiby_player` binary

- size: 7,121,040 bytes — SHA256 (stock, firmware 2023-07-17):
  `ae41b427118477921b5a2617589aa3cdf6cbbfe25f2a953b3dffbbe07270f4ea`
- MIPS32 little-endian ELF, dynamically linked
- local symbol table stripped; **dynamic symbol table survives** and is useful

Useful exported/dynamic symbols include `media_info_init`, `media_list_init`,
`hls_media_info_action_*`, `hls_media_list_action_*`,
`hls_media_ctrl_action_*`, `_Z9shellsortPhh`, and C++ `std::collate`-related
symbols. [tools/firmware/disassemble_stock.py](../tools/firmware/disassemble_stock.py)
can disassemble these directly; for control-flow work use Ghidra.

The binary embeds SQLite, and many SQL queries are visible as plain strings
— important because behavioural patches can be made without changing the
binary length or control flow.

It also contains this command string:

```sh
cp /data/usrlocal_media.db /mnt/sd_0/
```

suggesting a hidden/debug mechanism for copying the music database to the SD
card. The trigger is not yet identified.

## Sorting internals

There is no single "sorting" implementation. Different screens use different
paths:

1. file explorer ordering;
2. album/disc/track ordering;
3. artist/album/title collation;
4. internal library scan insertion order;
5. playlist ordering;
6. creation/modification time ordering.

Relevant observed SQL behaviour:

- file/path-oriented queries use `ORDER BY name collate pinyin`;
- collation-related SQL uses both `COLLATE pinyin` and `collate pinyin` forms;
- media metadata includes `dis_id` and `ck_id` (disc and track numbering);
- album tables include `album`, `character`, count, creation/modification
  times, MQA flag, and pinyin character data;
- internal tables include `MEDIA_TABLE`, `MEDIA2_TABLE`, `MEDIA3_TABLE`,
  `ALBUM_TABLE`, `ALBUM2_TABLE`, `ARTIST_TABLE`, `GENRE_TABLE`,
  `FORMAT_TABLE`, `PLAYLIST_TABLE`, `BOOKMARK_TABLE`, `MANAGER_TABLE`, and
  `SORT_TABLE` — full schema in [media-database.md](media-database.md);
- there is time-based sorting infrastructure (`ctime`, `mtime`,
  `CTIME_TABLE`, `MTIME_TABLE`, `SORT_TABLE`), but no user-facing sort-mode
  menu was found in the English resources.

Important implication: adding a polished user-selectable sorting menu is
much harder than correcting one ordering rule. Correcting album track order
or changing path/name collation may only require carefully chosen SQL string
patches; a full sort menu requires UI reverse engineering and binary
control-flow modification. The dormant *recently added* songlist entry —
which this project's [sorting mod](sorting-mod.md) exposes — is the proof
that useful behaviour can be unlocked with small, surgical changes.

## Feasibility matrix

| Goal | Feasibility | Risk | Notes |
|---|---|---:|---|
| Zero-pad/rename files from PC | High | Very low | Immediate workaround for lexicographic file ordering |
| Generate correctly ordered playlists | High | Very low | Useful for albums/playlists; no firmware change |
| Fix disc/track tags from PC | High | Very low | Best first step if metadata is inconsistent |
| Export/inspect SQLite database | Medium-high | Low | Easy once root shell works |
| Change SQLite insertion/order externally | Medium | Low-medium | Can be overwritten by library rescans |
| Remove pinyin collation in `hiby_player` | Medium-high | Medium | Small proven-style binary patch; needs testing |
| Patch album ordering SQL | Medium | Medium | Requires identifying exact query used by target screen |
| Natural numeric file sorting | Medium-hard | Medium-high | Probably needs code patching, not just one SQL string |
| User-selectable sort menu | Hard | High | UI and control-flow reverse engineering required |
| Full custom firmware repack | Medium | High | Format known; recovery/update behaviour unverified |
| Rockbox replacement/alternative | Medium-long-term | Medium-high | Active port exists but is incomplete — see [prior-art.md](prior-art.md) |

## Risks and unresolved questions

- Custom firmware can make the device temporarily unbootable.
- The recovery/updater implementation is not present in the rootfs image and
  has not been reverse-engineered yet.
- The package has only visible MD5 checks, but updater enforcement is
  unproven.
- `update.upt` versus `ap80prox.upt` naming: `hiby_player` references
  `/mnt/sd_0/ap80prox.upt` while stock instructions say `update.upt`.
- The rootfs size limit is constrained by the 480-LEB UBIFS maximum.
- Original files are owned by uid/gid 1009; careless repacking changes
  ownership.
- Database manipulation can be undone by a library rescan.
- Binary patches are version-specific and must be re-verified for any other
  firmware build.

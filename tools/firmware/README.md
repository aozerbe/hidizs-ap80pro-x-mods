# firmware tools — static analysis of `update.upt`

Host-side tools for inspecting the stock AP80 Pro-X firmware package
**without flashing anything**. Neither tool modifies the firmware image.

Background on the package format (ISO-9660 + uImage kernel + raw UBIFS
rootfs) is in [docs/firmware-analysis.md](../../docs/firmware-analysis.md).

## extract_ubifs_file.py

Extracts a single file by path from the UBIFS root filesystem inside a
stock `update.upt`.

```sh
python3 extract_ubifs_file.py update.upt /usr/bin/hiby_player.sh out/hiby_player.sh
```

How it works: `7z` streams `SYSTEM.UBI` out of the ISO, then the script
walks raw UBIFS nodes directly (no `ubi_reader` needed) — validating node
layout, replaying the journal by sequence number so the newest version of
each data block wins, and decompressing LZO payloads through the system
`liblzo2` via `ctypes`.

Dependencies:

- `7z` (p7zip package) on PATH
- `liblzo2.so.2` (package `lzo` on Arch/Debian/Ubuntu) — no Python lzo
  binding needed
- Python 3.8+, stdlib only otherwise

Useful paths to extract:

| path | what it is |
|---|---|
| `/usr/bin/hiby_player` | main player binary (patch input for [patches/](../../patches/)) |
| `/usr/bin/hiby_player.sh` | player launcher script |
| `/usr/resource/layout/theme1/hiby_main_songlist.view` | songlist UI layout (resource patch input) |
| `/usr/resource/layout/theme1/listview/vg_listview_history.listview` | history list row layout |
| `/usr/resource/str/english/songlist.ini` | English songlist strings (one per language) |
| `/etc/init.d/S92_03_start_music_player` | player startup script |

## disassemble_stock.py

Disassembles functions from a MIPS ELF binary (the player is MIPS32
little-endian) using capstone, driven by the symbol table. Falls back to
`.dynsym` for stripped binaries such as `hiby_player`, whose useful
exported symbols (`media_info_init`, `media_list_init`,
`hls_media_list_action_*`, `_Z9shellsortPhh`, …) survive stripping.

```sh
python3 disassemble_stock.py hiby_player.stock                    # every symbol
python3 disassemble_stock.py hiby_player.stock media_list_init    # one function
```

Dependencies: `pip install pyelftools capstone`

For serious control-flow work use Ghidra instead — this script is for quick
"what does this function reference" questions and for locating xref targets
before a length-preserving patch.

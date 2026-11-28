# Prior art and related projects

The AP80 Pro-X sits in a long line of HiBy-OS devices, and the modding
community has already solved adjacent problems. This project stands on that
knowledge — and tries to give back the device-specific pieces that were
missing (legacy ADB transport, AP80 Pro-X specifics).

## Directly relevant prior art

### SuperTaiyaki/hiby-firmware-tools

<https://github.com/SuperTaiyaki/hiby-firmware-tools>

Written for the HiBy R3 Pro generation, but the HiBy OS architecture is the
same family. Documents the classic length-preserving collation patch:

```sh
s/COLLATE pinyin/              /g
s/collate pinyin/              /g
```

The replacement strings are spaces of the same length, so binary size is
unchanged; in SQL this effectively drops the custom pinyin collation clause
from affected query strings. The same `COLLATE pinyin` strings exist in the
AP80 Pro-X `hiby_player`, so this patch is a plausible experiment here too
— it is not a complete sorting feature: no natural numeric sorting, no UI
setting, and Chinese ordering changes in ways that need testing. The project
also documents raising the file limit from 20,000 to 65,000 on the R3 Pro;
the exact machine-code bytes must **not** be assumed to apply to the AP80
Pro-X without verification.

### hiby-modding/hiby-mods

<https://github.com/hiby-modding/hiby-mods>

Modern HiBy modding for newer devices (R3 Pro II generation): improved
alphabetical sorting, ignore-leading-articles logic, database manager, PC
database updater, Unicode font work, ADB support. Its issue tracker
discusses album track ordering becoming `1,10,11,2…` when tracks are
inserted in filename order — the same diagnosis that applies here — and the
maintainer fixed the PC Database Updater to sort by album/disc/track
number. The tool itself cannot be assumed compatible with the AP80 Pro-X,
but the database-ordering approach is very relevant.

### snoopy112/FW-tool

<https://github.com/snoopy112/FW-tool>

Explicitly claims support for Hidizs AP80, AP80 Pro and **AP80 Pro X**.
Implements unpack/optimize/repack workflows for this ISO+UBIFS family using
Python, pycdlib, ubi_reader, python-lzo, and mtd-utils. Old and
GUI-oriented, but it confirms that repacking this device family is feasible
and matches the UBIFS parameters documented in
[firmware-analysis.md](firmware-analysis.md).

### hiby-modding/hiby_os_crack

<https://github.com/hiby-modding/hiby_os_crack>

HiBy OS reverse-engineering methodology: QEMU work, boot/update research,
community knowledge. Much of it targets newer X1600E devices, so details
must be ported rather than copied.

### gsurkov/rockbox (ap80prox branch)

<https://github.com/gsurkov/rockbox/tree/ap80prox>

A promising active Rockbox port specifically for the AP80 Pro-X — a hosted
Linux application target using the stock kernel and device nodes rather than
a bare-metal replacement. Already present: target configuration, 360×480
framebuffer, button/scroll-wheel input, ALSA audio control, battery meter
work, display power management, digital filter settings, MIPS/MXU optimized
memory copy. Still incomplete: USB disk detection/mounting largely TODO,
some battery/power values TODO, no finished end-user install flow, overall
stability unknown. Rockbox would solve essentially every sorting complaint
natively — the best long-term alternative-OS direction, but not the fastest
safe fix.

## Other active AP80 community projects

- [skranin/ap80-player](https://github.com/skranin/ap80-player) — minimal
  custom player UI for the AP80 Pro-X
- [tashikomaaa/fonotek](https://github.com/tashikomaaa/fonotek) — desktop
  music library + sync for the AP80 Pro-X
- AP80 Pro **Max** rockbox ports/themes (e.g.
  [AurelioB/rockbox-ap80promax](https://github.com/AurelioB/rockbox-ap80promax)) —
  different device, but overlapping platform knowledge

## What this project adds

- the missing **legacy split-write ADB transport** documented and
  implemented ([tools/legacy-adb](../tools/legacy-adb/README.md)) — the
  reason modern adb never worked on this device family
- a dependency-light **UBIFS extractor** that needs only `7z` + system
  `liblzo2` ([tools/firmware](../tools/firmware/README.md))
- a proven, hash-verified **latest-added mod** for the AP80 Pro-X with exact
  reproducible patch scripts ([sorting-mod.md](sorting-mod.md))
- media database schema documentation focused on sorting internals
  ([media-database.md](media-database.md))

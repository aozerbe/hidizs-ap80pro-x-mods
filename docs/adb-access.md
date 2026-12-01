# Getting root shell access on the AP80 Pro-X

How to obtain a non-destructive root shell over USB — the foundation for
every other modification in this repository. No flashing, no persistent
changes required for the access itself.

## TL;DR

1. Set USB mode to **Dock** in the player settings.
2. Enable the **hidden test mode**: *Settings → About*, tap the About title
   repeatedly.
3. Unplug and replug USB. The real `/sbin/adbd` now runs.
4. Modern `adb` will **not** work — use
   [tools/legacy-adb](../tools/legacy-adb/README.md), which implements the
   legacy split-write USB framing this device expects.
5. You get `uid=0(root)`. Be careful.

## Why modern adb fails

In Dock mode the player enumerates as USB `18d1:0d02` (interface class
`ff/42/01`, serial `Hidizs AP80PRO-X`). A stock `adb` connection never gets
past the first write:

- host `adb` repeatedly reports the device `offline`;
- verbose tracing shows the initial connection write timing out **before
  authentication or version negotiation**;
- the reason: this legacy kernel gadget expects each ADB message **header
  and payload as separate USB bulk writes**, while modern adb coalesces
  them. A probe that splits the writes immediately receives a valid `CNXN`
  response.

Additionally, normal Dock mode initially behaves like a *partial internal
HiBy ADB proxy* (`hiby_player` contains `sa_adb` code and references
`/dev/android_adb`), not the complete shell-capable `adbd` transport. The
proxy leaves half-open stale packets behind, which a client must tolerate
and flush. Only after the hidden test mode is enabled and USB re-enumerates
does the real `/sbin/adbd` run with full shell service access.

`legacy_adb` implements all of this: split writes, stale-packet flushing,
plain unauthenticated `CNXN`. See its
[README](../tools/legacy-adb/README.md) for the batch file format.

## Step by step

### 1. Dock mode + hidden test mode

- In the player UI: *Settings → USB mode → Dock*.
- *Settings → About*: tap the About title repeatedly until the test mode is
  enabled. (The stock USB-mode layout contains an ADB row,
  `settings_usb_mode_vg_adb`, but it was not visible even with test mode
  enabled — selecting it is not necessary once the real daemon attaches.)
- Disconnect and reconnect USB so the gadget re-enumerates. On the device,
  `/sbin/adbserver.sh` and `/sbin/adbd` should now be running; gadget sysfs
  shows `functions=adb`, `state=CONFIGURED`.

### 2. Prepare the host

```sh
adb kill-server          # modern adb grabs the interface otherwise
cd tools/legacy-adb && make
```

Permissions: either run as root or install the udev rule from the
[tools README](../tools/legacy-adb/README.md#permissions).

### 3. First contact

Create a batch file (fields are **tab-separated**):

```text
exec	id.out	id
exec	uname.out	uname -a
exec	mounts.out	mount
```

```sh
./legacy_adb first.batch first.status && cat first.status
```

Expected: `id.out` contains `uid=0(root) gid=0(root)`, `uname.out` something
like `Linux buildroot 3.10.14 #1 PREEMPT Mon Jul 17 11:15:33 CST 2023 mips`.

### 4. Backups before anything else

```text
pull	hiby_player.stock	/usr/bin/hiby_player
pull	usrlocal_media.db	/data/usrlocal_media.db
```

Verify the pulled `hiby_player.stock` SHA256 is
`ae41b427118477921b5a2617589aa3cdf6cbbfe25f2a953b3dffbbe07270f4ea`
(firmware 2023-07-17) before applying any patch from
[patches/](../patches/README.md).

## Binary transfers

`legacy_adb` `push` and `pull` use the device's standard legacy ADB `sync:`
service when it opens. This is binary-safe and avoids pseudo-terminal echo,
newline translation, hex encoding, and shell close/flush races. If the
service cannot be opened, the client falls back to the older shell/`dd`
implementation; a failure after sync has opened is not silently retried.

When installing a live system file, do not push directly over the target:
legacy sync `SEND` unlinks the destination before writing. Push a temporary
file in the same directory, verify its SHA256 on-device, then rename it over
the target only after the hash matches.

## Flash map (for reference backups)

| MTD | Name | Size | Notes |
|---|---|---:|---|
| mtd0 | uboot | 524,288 | |
| mtd1 | logo | 2,621,440 | boot logo |
| mtd2 | kernel | 6,291,456 | |
| mtd3 | recovery | 7,340,032 | recovery updater lives here, not in rootfs |
| mtd4 | rootfs | 67,108,864 | UBIFS `ubi0:rootfs` — ~53,212 KiB in use, ~91% full |
| mtd5 | data | 50,331,648 | live UBIFS `ubi1_0` — hash unstable while mounted |

Total onboard span: 134,217,728 bytes (128 MiB). Reads are logical MTD data
without OOB/spare capture. The static partitions (mtd0–mtd4) hash-verify
exactly; `mtd5` is a live mounted UBI volume — the UBI layer can relocate
flash while it is being read, so no single stable hash exists. The
meaningful userdata content is better represented by a filesystem-level tar
of `/data` plus an exact copy of the database than by the raw mtd5 image.
Restoration of any MTD image is a separate, riskier project — do not treat a
reconnaissance backup as a proven restore path.

Kernel command line includes: `ubi.mtd=4 root=ubi0:rootfs ubi.mtd=5
rootfstype=ubifs ... rw` — the root filesystem is mounted writable.

## Mass-storage mode note

The device's USB mass-storage mode enumerates as `c502:006c`. Hosts without
a `usb-storage` driver binding for it cannot write the SD card that way —
another reason the legacy-ADB path is the practical route for file transfer.

## Safety assessment

Everything on this page is non-destructive: USB mode changes and hidden
test-mode activation are user-initiated UI actions, and the client performs
reads plus whatever file writes you explicitly batch. There are no write,
erase, or update commands anywhere in the access path itself. What you do
with a root shell after that is on you — see the warning in the
[README](../README.md).

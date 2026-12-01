# legacy-adb — ADB client for legacy HiBy/Hidizs USB gadgets

Root shell and file transfer for the Hidizs AP80 Pro-X (and likely other
HiBy-OS players of the same generation) over the stock USB **Dock** mode.

## Why this exists

The device's Android gadget speaks an old ADB protocol flavour: it expects
every message **header and payload as separate USB bulk writes**. Modern
`adb` coalesces them, so the very first connection write times out and the
device is permanently `offline` — before any authentication or version
negotiation even happens.

`legacy_adb` is a small libusb client that implements the legacy split-write
framing, flushes stale packets left behind by the partial internal HiBy ADB
proxy, and speaks plain unauthenticated `CNXN` + `shell:` streams. That is
all the stock `/sbin/adbd` needs once it is really running.

No authentication, no RSA keys, no host adb server — direct USB only.

## Prerequisites on the device

1. USB mode set to **Dock** in the player settings.
2. **Hidden test mode enabled**: in *Settings → About*, tap the About title
   repeatedly until the test menu appears. After a clean USB re-enumeration
   (unplug/replug) the real `/sbin/adbd` runs and shell service access works.
   See [docs/adb-access.md](../../docs/adb-access.md) for the full walkthrough.
3. On the host: kill any modern adb server holding the interface:
   `adb kill-server`.

The shell is **root** (`uid=0`). Every command in a batch runs with full
write access to the device — double-check batch files before running them.

## Build

```sh
make            # needs pkg-config + libusb-1.0 development files
```

Debian/Ubuntu: `sudo apt install libusb-1.0-0-dev pkg-config`
Arch: `sudo pacman -S libusb` (headers included)

## Usage

```sh
./legacy_adb BATCHFILE STATUSLOG
```

The client executes a batch of operations over one USB session and writes a
machine-readable status log. The batch file is tab-separated, one operation
per line; empty lines and lines starting with `#` are ignored:

| operation | format | meaning |
|---|---|---|
| `exec` | `exec␣TAB␣outfile␣TAB␣shell command` | run shell command on device, stream stdout into local `outfile` |
| `pull` | `pull␣TAB␣outfile␣TAB␣remote path` | copy a device file to the host (binary-safe `sync:` service when available) |
| `push` | `push␣TAB␣localfile␣TAB␣remote path` | write a local file to the device (binary-safe `sync:` service when available) |
| `probe` | `probe␣TAB␣-␣TAB␣service` | test whether an adb service name opens (diagnostic) |

Notes:

- Fields are **tab-separated**, not space-separated.
- The batch **aborts on the first failed operation**; the status log tells
  you which line failed and why (`done 0` = everything succeeded).
- `push`/`pull` first use the standard legacy ADB `sync:` service, avoiding
  pseudo-terminal newline/echo corruption entirely. If `sync:` cannot be
  opened, the client falls back to the older shell streaming implementation.
  A failure after sync has opened is not silently retried through the fallback.
- Important installation detail: the legacy sync server unlinks the target of
  `SEND` before writing. For live system files, push to a temporary filename
  in the destination directory, hash-verify it, then rename it into place.
- Shell streams are pseudo-terminals. For binary-safe `exec` output use raw
  mode first, e.g. `stty raw -echo 2>/dev/null; cat /dev/mtd2` — see
  [docs/adb-access.md](../../docs/adb-access.md#binary-transfers).

### Example batch

```text
# backup key files before modding
exec	uname.out	uname -a
pull	hiby_player.stock	/usr/bin/hiby_player
pull	usrlocal_media.db	/data/usrlocal_media.db
exec	mounts.out	mount
```

```sh
./legacy_adb backup.batch backup.status && cat backup.status
```

```
connect	ok
exec	uname.out	0
pull	hiby_player.stock	0
pull	usrlocal_media.db	0
exec	mounts.out	0
done	0
```

## adb_probe

`adb_probe` is the low-level diagnostic that originally established the
split-write requirement: it probes the gadget with different write
arrangements and prints what the device actually answers. You only need it
when bringing up a *new* device model whose behaviour is unknown.

```sh
make adb_probe
sudo ./adb_probe     # or a udev rule for 18d1:0d02
```

## Permissions

The device enumerates as USB `18d1:0d02`. Either run as root or install a
udev rule, e.g. `/etc/udev/rules.d/51-hiby-adb.rules`:

```text
SUBSYSTEM=="usb", ATTR{idVendor}=="18d1", ATTR{idProduct}=="0d02", MODE="0666"
```

## Portability notes

- Protocol constants: ADB version `0x01000000`, max payload 4096 — matching
  the legacy gadget. The client tolerates stale `WRTE`/`CLSE` packets from
  previous half-open sessions, which occur because the internal HiBy proxy
  leaves streams half-open when the real adbd takes over.
- Only interface 0 / first bulk IN+OUT endpoints are used; sufficient for
  this device family.

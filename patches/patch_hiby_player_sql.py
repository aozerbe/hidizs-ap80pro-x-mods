#!/usr/bin/env python3
"""patch_hiby_player_sql.py — binary patch for hiby_player "Latest added".

Applies two length-preserving patches to stock hiby_player (firmware 2023-07-17,
SHA256 ae41b427…):

1. SQL query redirect (dormant recently-added view -> full media library):
     SELECT * FROM RECENT_TABLE ORDER BY ctime desc limit ? offset ?
         -> SELECT * FROM MEDIA_TABLE ORDER BY ctime desc limit ? offset ?
     SELECT COUNT(id) FROM RECENT_TABLE
         -> SELECT COUNT(id) FROM MEDIA_TABLE

2. Scanner per-file timestamp fix (enabled by default; disable with --sql-only):
     0x6ea8ac (file offset 0x2ea8ac):
       move $6, $zero (21 30 00 00) -> lui $6, 0x8000 (00 80 06 3c)

   Stock hiby_player's main library scanner calls FindFirstFile (0x46c340) with
   flags=0 instead of 0x80000000. As a result, FindNextFile (0x46c240) skips
   __xstat64() on individual files, leaving every track in a folder stamped with
   its parent directory's ctime/mtime. Passing 0x80000000 (the same flag stock
   hiby_player already uses in its other FindFirstFile callers) makes every
   library scan record each file's true filesystem ctime and mtime in
   MEDIA_TABLE, CTIME_TABLE, and MTIME_TABLE.

With --cap50 it instead applies the 50-entry cap SQL variant.

This script never contains or distributes any part of the proprietary binary;
it only transforms a copy you dumped from your own device.
"""

import argparse
import hashlib
import sys

STOCK_SHA256 = 'ae41b427118477921b5a2617589aa3cdf6cbbfe25f2a953b3dffbbe07270f4ea'
PROVEN_SQL_ONLY_SHA256 = '2d715019ae29dce09482d89447e0322f37ded1f021bdb961795aaeb3f23bf957'
CAP50_SQL_ONLY_SHA256 = 'd7214a12ba18e01ed025d541207f9200afe755ca059f0a2084be31c6eb0c995c'
FULL_WITH_SCANNER_FIX_SHA256 = 'c69a12838c19a68288289c3532635ab0d795fd8728b6a0d885f27d6b0739d9af'
CAP50_WITH_SCANNER_FIX_SHA256 = 'be7bdda3193442c3649a12baab5869e45be348b8d5dd127ecf3b1ef4b7f9b039'
FULL_SCANFIX_DOOM_SHA256 = '43366fc7695f64eef5786d28ed0099750dfadd5fb4ac5b9c8a245d1c1c0dd7d3'

# Scanner FindFirstFile flags patch:
#   0x6ea8a8: 90 06 a5 27  addiu $5, $sp, 0x690
#   0x6ea8ac: 21 30 00 00  move  $6, $zero      --> 00 80 06 3c  lui $6, 0x8000
#   0x6ea8b0: 02 00 43 a4  sh    $3, 0x2($2)
#   0x6ea8b4: d0 b0 11 0c  jal   0x46c340 (FindFirstFile)
SCANNER_PATCH_OFFSET = 0x2EA8AC
SCANNER_CONTEXT_BEFORE = bytes.fromhex('9006a527')
SCANNER_ORIG = bytes.fromhex('21300000')
SCANNER_REPL = bytes.fromhex('0080063c')
SCANNER_CONTEXT_AFTER = bytes.fromhex('020043a4d0b0110c')

# Dormant launcher_iv_record click handler at va 0x519cc0 (file offset 0x119cc0, 108 bytes).
# Replaced with deadlock-free raw MIPS32 Linux syscalls (no libc/system/atexit locks):
#   open("/tmp/launch_doom", O_CREAT|O_WRONLY (0x101), 0666);
#   exit_group(0);
# Paired with /usr/bin/hiby_player.sh checking /tmp/launch_doom to run /data/doom/run_doom.sh
# with exclusive framebuffer/input ownership and relaunch hiby_player on exit.
DOOM_HOOK_OFFSET = 0x119CC0
DOOM_HOOK_ORIG_PREFIX = bytes.fromhex('d8ffbd272000b1af2400bfaf1c00b0af')
DOOM_HOOK_PAYLOAD = (
    bytes.fromhex(
        '5200043c'  # 519cc0: lui   $4, 0x0052
        'f09c8424'  # 519cc4: addiu $4, $4, -0x6310  -> 0x00519cf0 ("/tmp/launch_doom")
        '01010524'  # 519cc8: addiu $5, $zero, 0x0101 (MIPS O_CREAT|O_WRONLY)
        'b6010624'  # 519ccc: addiu $6, $zero, 0x01b6 (0666)
        'a50f0224'  # 519cd0: addiu $2, $zero, 4005   (__NR_open)
        '0c000000'  # 519cd4: syscall
        '21200000'  # 519cd8: move  $4, $zero
        '96100224'  # 519cdc: addiu $2, $zero, 4246   (__NR_exit_group)
        '0c000000'  # 519ce0: syscall
        '00000000'  # 519ce4: nop
        '00000000'  # 519ce8: nop
        '00000000'  # 519cec: nop
    )
    + b'/tmp/launch_doom\x00'
)

# (original, base replacement, cap50 replacement, documented offset)
PATCHES = [
    (
        b'SELECT * FROM RECENT_TABLE ORDER BY ctime desc limit ? offset ?',
        b'SELECT * FROM MEDIA_TABLE ORDER BY ctime desc limit ? offset ?',
        b'SELECT*FROM MEDIA_TABLE ORDER BY -ctime limit min(50,?)offset?',
        0x59D440,
    ),
    (
        b'SELECT COUNT(id) FROM RECENT_TABLE',
        b'SELECT COUNT(id) FROM MEDIA_TABLE',
        b'SELECT 50',
        0x59D4D4,
    ),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input', help='stock hiby_player binary pulled from your device')
    ap.add_argument('output', help='where to write the patched binary')
    ap.add_argument('--cap50', action='store_true',
                    help='cap the Latest added list at 50 entries instead of full library')
    ap.add_argument('--sql-only', action='store_true',
                    help='skip the 4-byte per-file scanner timestamp fix at 0x6ea8ac')
    ap.add_argument('--doom-launcher', action='store_true',
                    help='hook dormant launcher_iv_record handler (0x519cc0) to launch Doom Classic')
    args = ap.parse_args()

    data = open(args.input, 'rb').read()
    digest = hashlib.sha256(data).hexdigest()
    print(f'input:  {args.input} ({len(data)} bytes)')
    print(f'sha256: {digest}')
    if digest != STOCK_SHA256:
        print('\nERROR: input does not match the stock hiby_player of firmware '
              '2023-07-17.\nThis patch is version-specific. Do not apply it to any '
              'other build.', file=sys.stderr)
        return 1
    print('       matches stock firmware 2023-07-17 — OK')

    buf = bytearray(data)
    sql_variant = 'cap50' if args.cap50 else 'full-library'
    scan_variant = 'sql-only' if args.sql_only else 'with per-file scanner timestamp fix'
    print(f'\napplying {sql_variant} ({scan_variant}) patch:')

    for original, base_repl, cap50_repl, expected_off in PATCHES:
        repl = cap50_repl if args.cap50 else base_repl
        count = data.count(original)
        off = data.find(original)
        if count != 1:
            print(f'ERROR: expected exactly 1 occurrence of {original!r}, found {count}',
                  file=sys.stderr)
            return 1
        if len(repl) > len(original):
            print(f'ERROR: replacement longer than original for {original!r} — '
                  'refusing non-length-preserving patch', file=sys.stderr)
            return 1
        note = '' if off == expected_off else f' (NOTE: documented offset is {expected_off:#x})'
        buf[off:off + len(repl)] = repl
        for pad in range(len(repl), len(original)):
            buf[off + pad] = 0
        print(f'  {off:#x}: {original!r}\n'
              f'       -> {repl!r} (+{len(original) - len(repl)} NUL pad){note}')

    if not args.sql_only:
        off = SCANNER_PATCH_OFFSET
        ctx_before = bytes(buf[off - len(SCANNER_CONTEXT_BEFORE):off])
        orig = bytes(buf[off:off + len(SCANNER_ORIG)])
        ctx_after = bytes(buf[off + len(SCANNER_ORIG):off + len(SCANNER_ORIG) + len(SCANNER_CONTEXT_AFTER)])
        if ctx_before != SCANNER_CONTEXT_BEFORE or orig != SCANNER_ORIG or ctx_after != SCANNER_CONTEXT_AFTER:
            print('ERROR: scanner FindFirstFile call site at 0x2ea8ac does not match expected MIPS bytes',
                  file=sys.stderr)
            return 1
        buf[off:off + len(SCANNER_REPL)] = SCANNER_REPL
        print(f'  {off:#x} (va 0x6ea8ac): {orig.hex()} (move $6, $zero)\n'
              f'       -> {SCANNER_REPL.hex()} (lui $6, 0x8000 — enable per-file stat64)')

    if args.doom_launcher:
        off = DOOM_HOOK_OFFSET
        if bytes(buf[off:off + len(DOOM_HOOK_ORIG_PREFIX)]) != DOOM_HOOK_ORIG_PREFIX:
            print('ERROR: launcher_iv_record handler at 0x119cc0 does not match expected stock MIPS bytes',
                  file=sys.stderr)
            return 1
        buf[off:off + len(DOOM_HOOK_PAYLOAD)] = DOOM_HOOK_PAYLOAD
        print(f'  {off:#x} (va 0x519cc0): patched launcher_iv_record -> raw syscalls open("/tmp/launch_doom") + exit_group(0) ({len(DOOM_HOOK_PAYLOAD)} bytes)')

    out = bytes(buf)
    out_digest = hashlib.sha256(out).hexdigest()
    with open(args.output, 'wb') as f:
        f.write(out)
    print(f'\noutput: {args.output} ({len(out)} bytes)')
    print(f'sha256: {out_digest}')

    known = {
        (False, True, False): (PROVEN_SQL_ONLY_SHA256, 'matches the SQL-only binary proven on device — VERIFIED'),
        (True, True, False): (CAP50_SQL_ONLY_SHA256, 'matches the SQL-only cap-50 binary verified on device — VERIFIED'),
        (False, False, False): (FULL_WITH_SCANNER_FIX_SHA256, 'matches full-library + scanner-timestamp-fix binary — VERIFIED'),
        (True, False, False): (CAP50_WITH_SCANNER_FIX_SHA256, 'matches cap-50 + scanner-timestamp-fix binary — VERIFIED'),
        (False, False, True): (FULL_SCANFIX_DOOM_SHA256, 'matches full-library + scanner-fix + Doom launcher binary — VERIFIED'),
    }
    expected_hash, msg = known.get((args.cap50, args.sql_only, args.doom_launcher), (None, ''))
    if expected_hash is not None:
        if out_digest == expected_hash:
            print(f'       {msg}')
        else:
            print(f'       ERROR: output hash {out_digest} != expected {expected_hash}!', file=sys.stderr)
            return 1
    else:
        print('       NOTE: new variant hash recorded above')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

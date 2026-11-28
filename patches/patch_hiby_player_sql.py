#!/usr/bin/env python3
"""patch_hiby_player_sql.py — length-preserving SQL patch for hiby_player.

Rewrites the two SQL statements behind the dormant "recently added" songlist
entry so they read the full media library instead of the (normally empty)
scan-delta table:

  SELECT * FROM RECENT_TABLE ORDER BY ctime desc limit ? offset ?
      -> SELECT * FROM MEDIA_TABLE  ORDER BY ctime desc limit ? offset ?
  SELECT COUNT(id) FROM RECENT_TABLE
      -> SELECT COUNT(id) FROM MEDIA_TABLE

Both replacements are length-preserving (NUL-padded), so the binary size,
offsets, and control flow are unchanged. The patch is version-specific: it
is verified against the stock hiby_player of firmware 2023-07-17
(SHA256 ae41b427…) and refuses anything else.

With --cap50 it instead applies the EXPERIMENTAL variant that caps the list
at 50 entries (see docs/status.md — boots on device, but the display-limit
behaviour is not fully verified).

This script never contains or distributes any part of the proprietary
binary; it only transforms a copy you dumped from your own device.
"""

import argparse
import hashlib
import sys

STOCK_SHA256 = 'ae41b427118477921b5a2617589aa3cdf6cbbfe25f2a953b3dffbbe07270f4ea'
PROVEN_SHA256 = '2d715019ae29dce09482d89447e0322f37ded1f021bdb961795aaeb3f23bf957'
CAP50_SHA256 = 'd7214a12ba18e01ed025d541207f9200afe755ca059f0a2084be31c6eb0c995c'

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
                    help='EXPERIMENTAL: cap the list at 50 entries instead of full library')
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
    variant = 'cap50 (EXPERIMENTAL)' if args.cap50 else 'base (proven on device)'
    print(f'\napplying {variant} patch:')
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

    out = bytes(buf)
    out_digest = hashlib.sha256(out).hexdigest()
    with open(args.output, 'wb') as f:
        f.write(out)
    print(f'\noutput: {args.output} ({len(out)} bytes)')
    print(f'sha256: {out_digest}')

    if not args.cap50 and out_digest == PROVEN_SHA256:
        print('       matches the binary proven on device — VERIFIED')
    elif args.cap50 and out_digest == CAP50_SHA256:
        print('       matches the experimental cap-50 binary tested on device.\n'
              '       WARNING: cap-50 behaviour is not fully verified — see docs/status.md')
    else:
        print('       WARNING: output hash is not a known-good value!', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""patch_layouts.py — patch stock hiby_screensavers.view for the Unified-inspired arrow.

Follows the upstream Unified Theme concept (persistent swipe-unlock arrow) adapted
to AP80 geometry: the lock icon shifts left and a new always-visible arrow sits
beside it as the unlock affordance. Same contract as patches/patch_resources.py:
stock input is hash-locked to firmware 2023-07-17 and never distributed.
"""

import argparse
import hashlib
import os
import sys

INPUT_SHA256 = 'f850e1bfe581e4ab76f9175408608f5d26f14f4a63e9a831dba1b5e307388633'
# filled in after first proven build; enforced once recorded
OUTPUT_SHA256 = '2419774d03caeb7f7bebc9e4fff09885d56232f554f72cbb4c0073831e9f2ebe'

LOCK_ANCHOR = b'"x":164,\r\n\t\t\t"y":420,\r\n\t\t\t"visible":"hide",'
LOCK_REPLACEMENT = b'"x":142,\r\n\t\t\t"y":416,\r\n\t\t\t"visible":"hide",'

INSERT_ANCHOR = b'\t\t"name":"vg_screensavers_hiby",'
ARROW_BLOCK = (
    b'\t\t"imageview":{\r\n'
    b'\t\t\t"name":"screensavers_iv_arrow",\r\n'
    b'\t\t\t"img_path":"screensavers\\\\arrow.png",\r\n'
    b'\t\t\t"x":187,\r\n'
    b'\t\t\t"y":414,\r\n'
    b'\t\t\t"imageview":true\r\n'
    b'\t\t},\r\n'
)


def fail(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    return 1


def patch(data):
    if data.count(LOCK_ANCHOR) != 1:
        return None, 'lock coordinate anchor not found exactly once'
    data = data.replace(LOCK_ANCHOR, LOCK_REPLACEMENT, 1)
    if data.count(INSERT_ANCHOR) != 1:
        return None, 'viewgroup anchor not found exactly once'
    idx = data.find(INSERT_ANCHOR)
    return data[:idx] + ARROW_BLOCK + data[idx:], None


def main():
    ap = argparse.ArgumentParser(description='Patch stock hiby_screensavers.view with the arrow affordance.')
    ap.add_argument('input', help='stock hiby_screensavers.view extracted from your own device/firmware')
    ap.add_argument('output', help='output path for patched view')
    args = ap.parse_args()

    data = open(args.input, 'rb').read()
    in_hash = hashlib.sha256(data).hexdigest()
    if in_hash != INPUT_SHA256:
        return fail(f'input hash {in_hash[:16]}... does not match stock firmware 2023-07-17; refusing')
    patched, err = patch(data)
    if err:
        return fail(err)
    out_hash = hashlib.sha256(patched).hexdigest()
    if out_hash != OUTPUT_SHA256:
        print(f'warning: output hash {out_hash} — record this as OUTPUT_SHA256 once proven on device')
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, 'wb') as f:
        f.write(patched)
    print(f'patched view written to {args.output} ({len(patched)} bytes, sha256 {out_hash[:16]}...)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

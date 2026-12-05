#!/usr/bin/env python3
"""patch_layouts.py — hash-locked layout & config.ini patcher for AP80 Unified Theme.

1. Patches stock hiby_screensavers.view to add the always-visible Unified
   swipe-unlock arrow centered at x=165, y=414 (paired with transparent lock.png).
2. Optionally patches stock litegui/theme1/config.ini (--config-in / --config-out)
   to update the active lyric highlight color from stock orange (0xff9024) to
   Unified cyan (0x19c9fb), preserving UTF-16LE/BOM/CRLF exactly.

Both inputs are hash-locked to stock firmware 2023-07-17; no proprietary
Hidizs/HiBy files are distributed.
"""

import argparse
import hashlib
import os
import sys

VIEW_INPUT_SHA256 = 'f850e1bfe581e4ab76f9175408608f5d26f14f4a63e9a831dba1b5e307388633'
VIEW_OUTPUT_SHA256 = '1df77136b65b86b98f4637f2b09977cfada1bb99da630ae6b3408b336f8a67ae'

CONFIG_INPUT_SHA256 = 'ed9fe66adb3daed0a38d3c468e1b1a7f1ed524112f71997c98a95596bcbc5b5e'
CONFIG_OUTPUT_SHA256 = '9a0008a3501467dd34240e908fe13021491d957212fc2a88259dcb68c361f5aa'

INSERT_ANCHOR = b'\t\t"name":"vg_screensavers_hiby",'
ARROW_BLOCK = (
    b'\t\t"imageview":{\r\n'
    b'\t\t\t"name":"screensavers_iv_arrow",\r\n'
    b'\t\t\t"img_path":"screensavers\\\\arrow.png",\r\n'
    b'\t\t\t"x":165,\r\n'
    b'\t\t\t"y":414,\r\n'
    b'\t\t\t"imageview":true\r\n'
    b'\t\t},\r\n'
)


def fail(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    return 1


def patch_view(data):
    if data.count(INSERT_ANCHOR) != 1:
        return None, 'viewgroup anchor not found exactly once'
    idx = data.find(INSERT_ANCHOR)
    return data[:idx] + ARROW_BLOCK + data[idx:], None


def patch_config_ini(data):
    old = '<lrc_focus_color>0xff9024</lrc_focus_color>'.encode('utf-16-le')
    new = '<lrc_focus_color>0x19c9fb</lrc_focus_color>'.encode('utf-16-le')
    if data.count(old) != 1:
        return None, 'expected exactly one <lrc_focus_color>0xff9024</lrc_focus_color> entry'
    return data.replace(old, new, 1), None


def main():
    ap = argparse.ArgumentParser(description='Patch stock hiby_screensavers.view (and optionally config.ini).')
    ap.add_argument('input', help='stock hiby_screensavers.view extracted from your own device/firmware')
    ap.add_argument('output', help='output path for patched hiby_screensavers.view')
    ap.add_argument('--config-in', help='optional stock litegui/theme1/config.ini to patch')
    ap.add_argument('--config-out', help='output path for patched config.ini (required with --config-in)')
    args = ap.parse_args()

    data = open(args.input, 'rb').read()
    in_hash = hashlib.sha256(data).hexdigest()
    if in_hash != VIEW_INPUT_SHA256:
        return fail(f'view input hash {in_hash[:16]}... does not match stock firmware 2023-07-17; refusing')
    patched, err = patch_view(data)
    if err:
        return fail(err)
    out_hash = hashlib.sha256(patched).hexdigest()
    if out_hash != VIEW_OUTPUT_SHA256:
        return fail(f'view output hash mismatch: got {out_hash}, expected {VIEW_OUTPUT_SHA256}')
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, 'wb') as f:
        f.write(patched)
    print(f'patched view written to {args.output} ({len(patched)} bytes, sha256 {out_hash[:16]}...)')

    if args.config_in:
        if not args.config_out:
            return fail('--config-out is required when --config-in is specified')
        cdata = open(args.config_in, 'rb').read()
        chash = hashlib.sha256(cdata).hexdigest()
        if chash != CONFIG_INPUT_SHA256:
            return fail(f'config.ini input hash {chash[:16]}... does not match stock firmware 2023-07-17; refusing')
        cpatched, cerr = patch_config_ini(cdata)
        if cerr:
            return fail(cerr)
        cout_hash = hashlib.sha256(cpatched).hexdigest()
        if CONFIG_OUTPUT_SHA256 and cout_hash != CONFIG_OUTPUT_SHA256:
            return fail(f'config.ini output hash mismatch: got {cout_hash}')
        os.makedirs(os.path.dirname(os.path.abspath(args.config_out)), exist_ok=True)
        with open(args.config_out, 'wb') as f:
            f.write(cpatched)
        print(f'patched config.ini written to {args.config_out} ({len(cpatched)} bytes, sha256 {cout_hash})')
    return 0


if __name__ == '__main__':
    sys.exit(main())

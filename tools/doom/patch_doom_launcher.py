#!/usr/bin/env python3
"""patch_doom_launcher.py — add a DOOM tile to the AP80 Pro-X main launcher screen.

Hash-locked to stock firmware 2023-07-17 (no proprietary Hidizs content distributed):
  1. hiby_launcher.view:
     - Moves the existing Step (pedometer) tile from Page 1 top-right to Page 2
       bottom-left (393, 270) so zero stock functionality is lost.
     - Adds a new DOOM tile wired to the dormant `launcher_iv_record` widget ID
       at Page 1 top-right (213, 70) using `launcher\\doom.png` / `doom_s.png`.
  2. <lang>__launcher.ini (all 12 languages):
     - Adds `<doom>DOOM</doom>` preserving UTF-16LE/BOM/CRLF encoding.
"""

import argparse
import hashlib
import os
import sys

VIEW_INPUT_SHA256 = 'ba169be4aef52466c24797977db79f51c1b9bd5699a4b77f97b78ce36e0bb847'

LANG_INPUT_SHA256 = {
    'english':             '1b82f5fdd7e140258a117e8bfc1237442c5f1c66a321c7501494ba86cc8e59d4',
    'french':              '09b502d105bfad7261d123f4191b3ac17768f2b82885449c4c60a40878b29078',
    'german':              '8db656263de623a594eaad140fa4ad6047297e85a71250fc85130f332aa3a62b',
    'italy':               'ab619643216d6355225dd68aaf91c9740eafa2747d7ec5459b6629d33ce0ef60',
    'japanese':            '7f2b4882b3b882ce598dd5d8a33ac19769ac52ceffd0b3c0ed6bf486834bdb2f',
    'korean':              '1b82f5fdd7e140258a117e8bfc1237442c5f1c66a321c7501494ba86cc8e59d4',
    'poland':              '1b82f5fdd7e140258a117e8bfc1237442c5f1c66a321c7501494ba86cc8e59d4',
    'russian':             'dd63774cfeb3a7abae3970d61dadec0dbaf6bc74cfec6dc5f545a2eb0a7114cf',
    'simplified_chinese':  '96c21231f9931ce7b74499cc0895f353c72f3f48d96f4d2df5b71a32b29dee7e',
    'spain':               '6cf8f877329683e9efac9d9f5e1b65070fd081a409d00f9737758bcb048fe9bc',
    'thai':                'd712d84231d1c71c7033ee02776ec3443f581be928c0815fd9028fd41cf428a8',
    'traditional_chinese': 'e2e53ee8abd501788828bdcd973c2c4ba15be293721cbb69503545f572891122',
}

STEP_ORIG = (
    b'\t\t"imageview":{\r\n'
    b'\t\t\t\t"name":"launcher_iv_step",\r\n'
    b'\t\t\t\t"img_path":"launcher\\\\step.png",\r\n'
    b'\t\t\t\t"img_focus_path":"launcher\\\\step_s.png",\r\n'
    b'\t\t\t\t"x":213,\r\n'
    b'\t\t\t\t"y":70,\r\n'
    b'\t\t\t\t"touch_x":180,\r\n'
    b'\t\t\t\t"touch_y":51,\r\n'
    b'\t\t\t\t"touch_w":180,\r\n'
    b'\t\t\t\t"touch_h":200,\r\n'
    b'\t\t\t\t"imageview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"textview":{\r\n'
    b'\t\t\t\t"name":"launcher_tv_step",\r\n'
    b'\t\t\t\t"size":18,\r\n'
    b'\t\t\t\t"color":"0xececec",\r\n'
    b'\t\t\t\t"type":"static|center",\r\n'
    b'\t\t\t\t"ini":"launcher.ini",\r\n'
    b'\t\t\t\t"text":"step",\r\n'
    b'\t\t\t\t"x":190,\r\n'
    b'\t\t\t\t"y":199,\r\n'
    b'\t\t\t\t"w":160,\r\n'
    b'\t\t\t\t"h":30,\r\n'
    b'\t\t\t\t"textview":true\r\n'
    b'\t\t\t},\r\n'
)

DOOM_AND_STEP_REPL = (
    b'\t\t"imageview":{\r\n'
    b'\t\t\t\t"name":"launcher_iv_record",\r\n'
    b'\t\t\t\t"img_path":"launcher\\\\doom.png",\r\n'
    b'\t\t\t\t"img_focus_path":"launcher\\\\doom_s.png",\r\n'
    b'\t\t\t\t"x":213,\r\n'
    b'\t\t\t\t"y":70,\r\n'
    b'\t\t\t\t"touch_x":180,\r\n'
    b'\t\t\t\t"touch_y":51,\r\n'
    b'\t\t\t\t"touch_w":180,\r\n'
    b'\t\t\t\t"touch_h":200,\r\n'
    b'\t\t\t\t"imageview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"textview":{\r\n'
    b'\t\t\t\t"name":"launcher_tv_doom",\r\n'
    b'\t\t\t\t"size":18,\r\n'
    b'\t\t\t\t"color":"0xececec",\r\n'
    b'\t\t\t\t"type":"static|center",\r\n'
    b'\t\t\t\t"ini":"launcher.ini",\r\n'
    b'\t\t\t\t"text":"doom",\r\n'
    b'\t\t\t\t"x":190,\r\n'
    b'\t\t\t\t"y":199,\r\n'
    b'\t\t\t\t"w":160,\r\n'
    b'\t\t\t\t"h":30,\r\n'
    b'\t\t\t\t"textview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"imageview":{\r\n'
    b'\t\t\t\t"name":"launcher_iv_step",\r\n'
    b'\t\t\t\t"img_path":"launcher\\\\step.png",\r\n'
    b'\t\t\t\t"img_focus_path":"launcher\\\\step_s.png",\r\n'
    b'\t\t\t\t"x":393,\r\n'
    b'\t\t\t\t"y":270,\r\n'
    b'\t\t\t\t"touch_x":360,\r\n'
    b'\t\t\t\t"touch_y":250,\r\n'
    b'\t\t\t\t"touch_w":180,\r\n'
    b'\t\t\t\t"touch_h":200,\r\n'
    b'\t\t\t\t"imageview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"textview":{\r\n'
    b'\t\t\t\t"name":"launcher_tv_step",\r\n'
    b'\t\t\t\t"size":18,\r\n'
    b'\t\t\t\t"color":"0xececec",\r\n'
    b'\t\t\t\t"type":"static|center",\r\n'
    b'\t\t\t\t"ini":"launcher.ini",\r\n'
    b'\t\t\t\t"text":"step",\r\n'
    b'\t\t\t\t"x":370,\r\n'
    b'\t\t\t\t"y":399,\r\n'
    b'\t\t\t\t"w":160,\r\n'
    b'\t\t\t\t"h":30,\r\n'
    b'\t\t\t\t"textview":true\r\n'
    b'\t\t\t},\r\n'
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def patch_ini(data):
    text = data.decode('utf-16-le')
    closer = '</resources>'
    if text.count(closer) != 1:
        raise ValueError('expected exactly one </resources>')
    text = text.replace(closer, '  <doom>DOOM</doom>\r\n' + closer, 1)
    return text.encode('utf-16-le')


def main():
    ap = argparse.ArgumentParser(description='Patch hiby_launcher.view and launcher.ini files for DOOM.')
    ap.add_argument('view_in', help='stock hiby_launcher.view')
    ap.add_argument('ini_dir', help='directory containing <lang>__launcher.ini stock files')
    ap.add_argument('out_dir', help='output directory for patched files')
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    vdata = open(args.view_in, 'rb').read()
    if sha256(vdata) != VIEW_INPUT_SHA256:
        print(f'ERROR: hiby_launcher.view hash mismatch ({sha256(vdata)})', file=sys.stderr)
        return 1
    if vdata.count(STEP_ORIG) != 1:
        print('ERROR: expected exact Step block in hiby_launcher.view', file=sys.stderr)
        return 1
    vout = vdata.replace(STEP_ORIG, DOOM_AND_STEP_REPL, 1)
    vpath = os.path.join(args.out_dir, 'hiby_launcher.view')
    open(vpath, 'wb').write(vout)
    print(f'hiby_launcher.view -> {vpath} ({len(vout)} bytes, sha256 {sha256(vout)[:16]}...)')

    for lang, expected_in in sorted(LANG_INPUT_SHA256.items()):
        fn = f'{lang}__launcher.ini'
        p = os.path.join(args.ini_dir, fn)
        if not os.path.exists(p):
            continue
        idata = open(p, 'rb').read()
        if sha256(idata) != expected_in:
            print(f'ERROR: {fn} hash mismatch ({sha256(idata)})', file=sys.stderr)
            return 1
        iout = patch_ini(idata)
        opath = os.path.join(args.out_dir, fn)
        open(opath, 'wb').write(iout)
        print(f'{fn:<36s} OK ({len(iout)} bytes, sha256 {sha256(iout)[:16]}...)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

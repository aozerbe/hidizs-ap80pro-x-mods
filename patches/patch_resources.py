#!/usr/bin/env python3
"""patch_resources.py — apply the AP80 Pro-X songlist UI resource patch.

Transforms stock UI resource files (which you extract from your own device
or firmware image — they are never distributed here) into the modded set
that exposes the dormant fourth songlist entry:

  1. hiby_main_songlist.view      -> adds the recent-added icon + label
  2. hiby_module_label.view         -> adds indexed normal/focus clock icons
                                     for the fourth songlist section
                                     (also emitted as hiby_module_label_c.view)
  3. vg_listview_history.listview -> cloned to vg_listview_recent_add.listview
                                     with renamed widget IDs
  4. <lang>__songlist.ini          -> renames <history> to the 'latest played'
                                     wording and adds a <recent_add> string
                                     (UTF-16LE/CRLF preserved, 12 languages)

Every input and output is SHA256-verified against the values proven on
device with firmware 2023-07-17. If any input hash differs, that file is
refused — applying this patch to any other firmware build is unsupported.

Input directory contract (exact filenames):
  hiby_main_songlist.view            (required)
  hiby_module_label.view             (required)
  vg_listview_history.listview       (required)
  english__songlist.ini              (optional, patched when present)
  french__songlist.ini, german__songlist.ini, italy__songlist.ini,
  japanese__songlist.ini, korean__songlist.ini, poland__songlist.ini,
  russian__songlist.ini, simplified_chinese__songlist.ini,
  spain__songlist.ini, thai__songlist.ini, traditional_chinese__songlist.ini

See docs/sorting-mod.md for how to obtain the stock files.
"""

import argparse
import hashlib
import os
import sys

# ---------------------------------------------------------------------------
# Exact patch content. The inserted view block is original configuration
# authored for this mod (icon coordinates, label placement); translations
# below were written for this project.
# ---------------------------------------------------------------------------

VIEW_ANCHOR = b'\t\t"imageview":{\r\n\t\t\t\t"name":"main_songlist_iv_line",'
VIEW_FIRSTLINE = b'\t\t"imageview":{\r\n'
VIEW_INSERT = (
    b'\t\t\t\t"name":"main_songlist_iv_recent_added",\r\n'
    b'\t\t\t\t"img_path":"category\\\\recent.png",\r\n'
    b'\t\t\t\t"img_focus_path":"category\\\\recent.png",\r\n'
    b'\t\t\t\t"x":234,\r\n'
    b'\t\t\t\t"y":122,\r\n'
    b'\t\t\t\t"imageview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"textview":{\r\n'
    b'\t\t\t\t"name":"main_songlist_tv_recent_added",\r\n'
    b'\t\t\t\t"size":18,\r\n'
    b'\t\t\t\t"color":"0xececec",\r\n'
    b'\t\t\t\t"type":"static|center",\r\n'
    b'\t\t\t\t"ini":"songlist.ini",\r\n'
    b'\t\t\t\t"text":"recent_add",\r\n'
    b'\t\t\t\t"x":190,\r\n'
    b'\t\t\t\t"y":197,\r\n'
    b'\t\t\t\t"w":160,\r\n'
    b'\t\t\t\t"h":30,\r\n'
    b'\t\t\t\t"textview":true\r\n'
    b'\t\t\t},\r\n'
    b'\t\t"imageview":{\r\n'
)

# lang: (stock <history> text, patched <history> text, <recent_add> text)
LANG_PATCHES = {
    'english':             ('Recents',    'Latest played', 'Latest added'),
    'french':              ('Récents',    'Récent',        'Ajouté récemment'),
    'german':              ('Kürzlich',   'Zuletzt',       'Neu hinzugefügt'),
    'italy':               ('Recente',    'Riprodotti',    'Aggiunti'),
    'japanese':            ('最近',        '最近再生',       '最近追加'),
    'korean':              ('최근 재생',   '최근 재생',       '최근 추가'),
    'poland':              ('Ostatnie',   'Ostatnio grane', 'Ostatnio dodane'),
    'russian':             ('Недавнее',   'Сыгранные',     'Добавленные'),
    'simplified_chinese':  ('最近播放',    '最近播放',        '最近添加'),
    'spain':               ('Recientes',  'Recientes',     'Añadidos'),
    'thai':                ('ล่าสุด',      'เล่นล่าสุด',     'เพิ่มล่าสุด'),
    'traditional_chinese': ('最近播放',    '最近播放',        '最近新增'),
}

INPUT_SHA256 = {
    'hiby_main_songlist.view':       '79d0d78ac4286a4b0704dc965890af63c26335df77cc2b9d451bc0282b957725',
    'hiby_module_label.view':        'ba27480fadaea15632722fe2062a9810236285e7794fbc8dfa73592438603e11',
    'vg_listview_history.listview':  '68ce3a0b2f6344cbce56b0ebd45381a81b48c9ce2a49742a3ff9445b0728ad69',
    'english__songlist.ini':             '320a553cd8d1ae9692f856475e78eb2f413b0819c59a6ae8fec6ed9280dd7cd8',
    'french__songlist.ini':              'd6f87a58f5526b3d8dff822c102871cdd52096c2295e5f12969c969730e95093',
    'german__songlist.ini':              '214c0c711cbf2d9fd3883447201dcb610aefddda4522309c82692bdc4c0056c1',
    'italy__songlist.ini':               '56e3fde225a41648b35577f0b60f5625f9369ca558bf0e1404c5ade626c49061',
    'japanese__songlist.ini':            '6ce01eced81ea80ebab1315f64f24a1436d01106d01f121affffcca023c280c9',
    'korean__songlist.ini':              '30a440b708641b122f8a2da31bedf28c4d7ce6d6f570ae6f77f1af3eccfc9794',
    'poland__songlist.ini':              '035a69550144f58fa0c8ec3cc9eccfd310ccd7d8a502e8e30a38edbaf182e25f',
    'russian__songlist.ini':             'ab3f1b3eb0c55796657404c4143289be7e83a92ea38744d11475d603d48b8ec2',
    'simplified_chinese__songlist.ini':  '91e1766ea6772b8d8bd2b1d075d000ca93e3fda0a2a545c5baf9abdd51b40da5',
    'spain__songlist.ini':               '2bf6358579efac788dd6884f0d34e220f14cc27687fa6ba466bb5fa6493e1edb',
    'thai__songlist.ini':                'adc6fc810cc28c9c87c3e681ae45e0ac1f12db783a09d98183fa3afce409c8c0',
    'traditional_chinese__songlist.ini': '8e5cdfafef8c6ffd20964dea9cb8c961e2b92f02d0403b6d80c152ba73ab80b5',
}

OUTPUT_SHA256 = {
    'hiby_main_songlist.view':       '009361fc43a13aed69c7f69659892184aee0ec0318c9e35be1b5027003d5e220',
    'hiby_module_label.view':        '9dd9eda29fde89e61a6f07b74e2b20b20f6a054805fd1c0fb9efc1c0bf14492c',
    'hiby_module_label_c.view':      '9dd9eda29fde89e61a6f07b74e2b20b20f6a054805fd1c0fb9efc1c0bf14492c',
    'vg_listview_recent_add.listview': '3d8c11dc15205d7c44449843d34d3d00b4d19e00c375fdf03335dbcf4de2557e',
    'english__songlist.ini':             '516ff8dd1fe7233dcd49eb5c7644a50a8f83847c385e03890073379d99c19f1a',
    'french__songlist.ini':              '51a338469c8ae4fe72490b0dd1a1430aa25a1abe1d483b1c80beb1d4047bc73c',
    'german__songlist.ini':              'dd3b1e0b3071bfae9a38ce7bc8e05c48702d9a65a22a802ef10b95dd48a92a87',
    'italy__songlist.ini':               'bb009f31533735847edb2de8de5562fac35dff0c78dce2c68f6e5a8dff80e04f',
    'japanese__songlist.ini':            '8fd7b40bd819273f2ea7f4a7c6bff68625e76573a44d8f8153de1b4db4a4cff2',
    'korean__songlist.ini':              '6671b92001ed02282df6029e26c2a5df41247790895c57512cbb4c9426997127',
    'poland__songlist.ini':              'af8d81cc2a4c64d07d0e22ac35ba92118980f04eb3a58528c6d2e05d44d115b6',
    'russian__songlist.ini':             '92e68f029b8da5c6b88cde28744309123d78f5217692a25b769361b618026b95',
    'simplified_chinese__songlist.ini':  'bf0038f5beae7652aa03eac122b67097a8e50358ffe1f489e67a358591b0f553',
    'spain__songlist.ini':               'a77d566cb2db0178c131742c198d10f56a38ffc91fc615099d133af290e02fcd',
    'thai__songlist.ini':                '51f29a9e6011d8b3cb420bfc250419b5f5cad799d73a5b5d46f3f9f388577277',
    'traditional_chinese__songlist.ini': 'b2dd6373b93bb3185f312c764e04b67b135f1c0acfea61693afca5e9aa4ed6cd',
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fail(msg):
    print(f'ERROR: {msg}', file=sys.stderr)
    return 1


def patch_view(data):
    if data.count(VIEW_ANCHOR) != 1:
        return None, 'anchor not found exactly once'
    idx = data.find(VIEW_ANCHOR) + len(VIEW_FIRSTLINE)
    return data[:idx] + VIEW_INSERT + data[idx:], None


def patch_module_label(data):
    normal = b'\t\t\t"img_path_2":"module\\\\playlist.png",\r\n'
    focus = b'\t\t\t"img_focus_path_2":"module\\\\playlist_s.png",\r\n'
    if data.count(normal) != 1 or data.count(focus) != 1:
        return None, 'module songs-list image anchors not found exactly once'
    data = data.replace(normal, normal + b'\t\t\t"img_path_3":"module\\\\recent.png",\r\n', 1)
    data = data.replace(focus, focus + b'\t\t\t"img_focus_path_3":"module\\\\recent_s.png",\r\n', 1)
    return data, None


def patch_listview(data):
    out = data.replace(b'vg_listview_item_history', b'vg_listview_item_recent_add')
    out = out.replace(b'listview_history', b'listview_recent_add')
    return out, None


def patch_ini(data, lang):
    old_history, new_history, recent_add = LANG_PATCHES[lang]
    try:
        text = data.decode('utf-16-le')
    except UnicodeDecodeError as e:
        return None, f'not valid UTF-16LE: {e}'
    old_line = f'  <history>{old_history}</history>'
    new_line = f'  <history>{new_history}</history>'
    if text.count(old_line) != 1:
        return None, f'expected exactly one {old_line!r} line'
    text = text.replace(old_line, new_line)
    add_line = f'  <recent_add>{recent_add}</recent_add>\r\n'
    closer = '</resources>'
    if text.count(closer) != 1:
        return None, 'expected exactly one </resources>'
    text = text.replace(closer, add_line + closer)
    return text.encode('utf-16-le'), None


def main():
    ap = argparse.ArgumentParser(
        description='Apply the songlist UI resource patch to stock files.',
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input_dir', help='directory with stock resource files (see contract above)')
    ap.add_argument('output_dir', help='directory to write patched files into')
    args = ap.parse_args()

    if not os.path.isdir(args.input_dir):
        return fail(f'input directory {args.input_dir!r} does not exist')
    os.makedirs(args.output_dir, exist_ok=True)

    jobs = []  # (input filename, output filename, patcher)
    for layout in ('hiby_main_songlist.view', 'hiby_module_label.view', 'vg_listview_history.listview'):
        if not os.path.exists(os.path.join(args.input_dir, layout)):
            return fail(f'required input {layout!r} missing from input directory')
    jobs.append(('hiby_main_songlist.view', 'hiby_main_songlist.view', patch_view))
    jobs.append(('hiby_module_label.view', 'hiby_module_label.view', patch_module_label))
    jobs.append(('hiby_module_label.view', 'hiby_module_label_c.view', patch_module_label))
    jobs.append(('vg_listview_history.listview', 'vg_listview_recent_add.listview', patch_listview))
    skipped = []
    for lang in sorted(LANG_PATCHES):
        ini = f'{lang}__songlist.ini'
        if os.path.exists(os.path.join(args.input_dir, ini)):
            jobs.append((ini, ini, lambda d, l=lang: patch_ini(d, l)))
        else:
            skipped.append(ini)

    results = []
    bad = 0
    for infile, outfile, patcher in jobs:
        src = os.path.join(args.input_dir, infile)
        data = open(src, 'rb').read()
        in_hash = sha256(data)
        if in_hash != INPUT_SHA256[infile]:
            print(f'ERROR: {infile}: input hash {in_hash[:16]}… does not match stock '
                  'firmware 2023-07-17.\n       This patch is version-specific; refusing.',
                  file=sys.stderr)
            bad += 1
            continue
        patched, err = patcher(data)
        if err:
            print(f'ERROR: {infile}: {err}', file=sys.stderr)
            bad += 1
            continue
        out_hash = sha256(patched)
        ok = out_hash == OUTPUT_SHA256[outfile]
        if not ok:
            print(f'ERROR: {infile}: patched output hash mismatch — internal error, '
                  'not writing', file=sys.stderr)
            bad += 1
            continue
        with open(os.path.join(args.output_dir, outfile), 'wb') as f:
            f.write(patched)
        results.append((infile, outfile, len(patched), out_hash))

    print(f'{"input":<42} {"output":<42} result')
    print('-' * 104)
    for infile, outfile, size, out_hash in results:
        print(f'{infile:<42} {outfile:<42} OK ({size} bytes, verified)')
    for ini in skipped:
        print(f'{ini:<42} {"(not present)":<42} SKIP')

    if bad:
        print(f'\n{bad} file(s) failed — no partial trust: verify inputs and retry.',
              file=sys.stderr)
        return 1
    print(f'\nAll outputs written to {args.output_dir!r} and hash-verified against the '
          'on-device proven values.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

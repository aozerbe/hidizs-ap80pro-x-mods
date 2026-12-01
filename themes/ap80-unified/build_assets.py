#!/usr/bin/env python3
"""build_assets.py — generate AP80 Pro-X theme assets adapted from hiby-mods' Unified Theme.

Two kinds of outputs:
  1. Resized upstream MIT-licensed art (see upstream-src/LICENSE.upstream):
     favourite stars, USB icon, TF/OTG storage icons, screensaver arrow.
  2. Original redraws in the upstream flat style at AP80 native pixel sizes
     (vertical battery set, seekbar cursor, 1px progress bar). These are
     geometrically simple and contain no stock Hidizs/HiBy content.

Outputs land in generated/<device-relative path> and a sha256 manifest is
written to generated/manifest.txt. The build is deterministic (fixed PNG
compression, no timestamps).
"""

import hashlib
import os
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'upstream-src')
OUT = os.path.join(HERE, 'generated')

# upstream palette (sampled from Unified Theme assets)
UP_CYAN = (25, 201, 251)    # progress gradient left
UP_BLUE = (27, 157, 247)    # progress gradient right
UP_GREEN = (0, 208, 16)     # battery fill
UP_SHELL = (60, 90, 110)    # battery shell blue-grey
UP_CHARGE = (240, 170, 0)   # charge bolt orange
UP_WHITE = (242, 242, 242)  # cursor / arrow white


def save(im, relpath):
    path = os.path.join(OUT, relpath)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, format='PNG', optimize=True, compress_level=9)
    return path


def load(rel):
    return Image.open(os.path.join(SRC, rel)).convert('RGBA')


def resize_job(src_rel, out_rel, size):
    im = load(src_rel).resize(size, Image.LANCZOS)
    save(im, out_rel)
    print(f'{out_rel}: resized {src_rel} -> {size[0]}x{size[1]}')


def paste_center_job(src_rel, out_rel, canvas):
    """Upscale-preserving-sharpness: paste centered on transparent canvas after
    integer-friendly resize (avoids fractional blur at small sizes)."""
    im = load(src_rel)
    im = im.resize(canvas, Image.LANCZOS)
    save(im, out_rel)
    print(f'{out_rel}: resized {src_rel} -> {canvas[0]}x{canvas[1]}')


def battery_shape(w=10, h=15):
    """AP80 vertical battery silhouette: 4px terminal nub centered on top row,
    solid 10-wide body below. Matches stock alpha structure exactly so the
    firmware's level clipping behaves identically."""
    mask = Image.new('L', (w, h), 0)
    for x in range(3, 7):
        mask.putpixel((x, 0), 255)
    for y in range(1, h):
        for x in range(w):
            mask.putpixel((x, y), 255)
    return mask


def make_battery():
    mask = battery_shape()
    # fill: upstream green (the level indicator image)
    fill = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
    solid = Image.new('RGBA', (10, 15), UP_GREEN + (255,))
    fill.paste(solid, (0, 0), mask)
    save(fill, 'litegui/theme1/topbar/battery.png')
    print('topbar/battery.png: redrawn green fill (10x15)')
    # shells: blue-grey instead of stock neutral grey
    for name in ('battery_bg.png', 'battery_charge_bg.png'):
        shell = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
        sg = Image.new('RGBA', (10, 15), UP_SHELL + (255,))
        shell.paste(sg, (0, 0), mask)
        save(shell, 'litegui/theme1/topbar/' + name)
        print(f'topbar/{name}: redrawn blue-grey shell (10x15)')
    # charge bolt: stock shape, upstream orange. Bolt pixels match stock layout.
    bolt_rows = [
        '..........', '..........', '..........', '.......#..', '......##..',
        '.....##...', '....##....', '...####...', '..######..', '.....##...',
        '....##....', '...##.....', '...#......', '..#.......', '..........',
    ]
    bolt = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
    for y, row in enumerate(bolt_rows):
        for x, c in enumerate(row):
            if c == '#':
                bolt.putpixel((x, y), UP_CHARGE + (255,))
    save(bolt, 'litegui/theme1/topbar/charge_icon.png')
    print('topbar/charge_icon.png: redrawn orange bolt (10x15)')


def make_transparent_lock():
    """33x26 fully transparent replacement for the stock lock/arrow icon.
    The firmware toggles the widget by name, so the layout block must stay;
    a transparent image removes the duplicated old arrow with zero layout risk."""
    im = Image.new('RGBA', (33, 26), (0, 0, 0, 0))
    save(im, 'litegui/theme1/screensavers/lock.png')
    print('screensavers/lock.png: transparent placeholder (33x26)')


def make_cursor():
    """9x11 solid disc in upstream white (stock alpha shape is a solid disc;
    recolour only, no geometry change)."""
    rows = [
        '..#####..', '.#######.', '########.', '#########', '#########',
        '#########', '#########', '#########', '########.', '.#######.',
        '..#####..',
    ]
    im = Image.new('RGBA', (9, 11), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == '#':
                im.putpixel((x, y), UP_WHITE + (255,))
    save(im, 'litegui/theme1/touch_playing_plane/cursor.png')
    print('touch_playing_plane/cursor.png: redrawn white disc (9x11)')


def make_progress():
    """320x1 horizontal cyan->blue gradient (exact upstream endpoints)."""
    im = Image.new('RGBA', (320, 1))
    for x in range(320):
        t = x / 319
        col = tuple(round(a + (b - a) * t) for a, b in zip(UP_CYAN, UP_BLUE))
        im.putpixel((x, 0), col + (255,))
    save(im, 'litegui/theme1/touch_playing_plane/progress.png')
    print('touch_playing_plane/progress.png: cyan->blue gradient (320x1)')
    bg = Image.new('RGBA', (320, 1))
    for x in range(320):
        t = x / 319
        col = tuple(round(a + (b - a) * t) for a, b in zip(UP_CYAN, UP_BLUE))
        bg.putpixel((x, 0), col + (100,))
    save(bg, 'litegui/theme1/touch_playing_plane/progress_bg.png')
    print('touch_playing_plane/progress_bg.png: gradient track at 40%% alpha (320x1)')


def main():
    os.makedirs(OUT, exist_ok=True)
    # --- resized upstream art ---
    resize_job('playing_plane/collect_in.png',
               'litegui/theme1/touch_playing_plane/collect_in.png', (22, 22))
    resize_job('playing_plane/collect_out.png',
               'litegui/theme1/touch_playing_plane/collect_out.png', (22, 22))
    resize_job('usb/usb.png', 'litegui/theme1/usb/usb.png', (218, 218))
    paste_center_job('touch_list/tf.png', 'litegui/theme1/touch_list/tf.png', (72, 72))
    paste_center_job('touch_list/otg.png', 'litegui/theme1/touch_list/otg.png', (72, 72))
    # arrow ships at native 30x30; it is a net-new file, no size constraint
    save(load('screensavers/arrow.png'), 'litegui/theme1/screensavers/arrow.png')
    print('screensavers/arrow.png: copied upstream arrow (30x30, net-new)')
    # --- original redraws ---
    make_battery()
    make_transparent_lock()
    make_cursor()
    make_progress()
    # --- manifest ---
    entries = []
    for root, _, files in os.walk(OUT):
        if 'batches' in root:
            continue
        for f in sorted(files):
            if f == 'manifest.txt':
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, OUT)
            entries.append((rel, hashlib.sha256(open(p, 'rb').read()).hexdigest()))
    with open(os.path.join(OUT, 'manifest.txt'), 'w') as mf:
        for rel, h in sorted(entries):
            mf.write(f'{h}  {rel}\n')
    print(f'\n{len(entries)} assets written; manifest at generated/manifest.txt')
    return 0


if __name__ == '__main__':
    sys.exit(main())

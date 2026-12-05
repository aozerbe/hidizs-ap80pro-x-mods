#!/usr/bin/env python3
"""build_assets.py — generate the complete AP80 Pro-X Unified Theme asset pack.

Produces a cohesive dark obsidian + cyan-to-blue (#19C9FB -> #1B9DF7) UI theme
adapted to Hidizs AP80 Pro-X native pixel geometry (360x480), combining:
  1. Resized MIT-licensed upstream art from hiby-modding/hiby-mods
     (see upstream-src/LICENSE.upstream): favourite stars, USB icon, TF/OTG
     storage icons, screensaver unlock arrow.
  2. Original vector/procedural redraws rendered at exact AP80 native pixel
     sizes and color modes (RGB/RGBA) across all core daily screens:
       - Global backgrounds & chrome (bg, sub_back, touch_set)
       - Home launcher (all 8 tile icons normal+focus, page dots, 720x480 bg)
       - Now Playing (deck bg, play/pause/prev/next, more, seekbar, cursors,
         default cover, shadows, play-mode icons)
       - Topbar status icons (battery set, play/pause, BT, play modes, outputs)
       - Pull-down & pull-up quick menus (toggles, sliders, mini controls)
       - Library navigation (category, module strip, touch_list, playing eq)
       - Screensaver (clean dark bg, geometric clock digits, AM/PM, shadows)
       - Volume wheel overlay, charging screen, DAC screen, settings widgets

No proprietary Hidizs/HiBy assets are included or derived here.
Outputs land in generated/<device-relative path>; manifest.txt lists only the
generated assets (never backups or runtime logs).
"""

import concurrent.futures
import hashlib
import io
import math
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'upstream-src')
OUT = os.path.join(HERE, 'generated')

# --- Unified Theme Palette ---
CYAN = '#19C9FB'
BLUE = '#1B9DF7'
DEEP_BLUE = '#0E74D8'
CYAN_RGB = (25, 201, 251)
BLUE_RGB = (27, 157, 247)
GREEN_RGB = (0, 208, 16)
SHELL_RGB = (60, 90, 110)
CHARGE_RGB = (240, 170, 0)
WHITE_RGB = (242, 245, 249)

BG_DARK = (11, 14, 20)       # #0B0E14
BG_MID = (16, 22, 32)        # #101620
SURFACE = '#151C28'
SURFACE_HI = '#1D2738'
BORDER = '#273549'
MUTED = '#7E8FA6'
FG = '#F2F5F9'
FONT = 'Adwaita Sans, Noto Sans, DejaVu Sans, sans-serif'

SVG_DEFS = f"""
<defs>
  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{CYAN}"/>
    <stop offset="100%" stop-color="{BLUE}"/>
  </linearGradient>
  <linearGradient id="accentH" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="{CYAN}"/>
    <stop offset="100%" stop-color="{BLUE}"/>
  </linearGradient>
  <linearGradient id="accentV" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="{CYAN}"/>
    <stop offset="100%" stop-color="{BLUE}"/>
  </linearGradient>
  <linearGradient id="tileBg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#1A2333"/>
    <stop offset="100%" stop-color="#111722"/>
  </linearGradient>
  <linearGradient id="tileBgSel" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" stop-color="#1E3249"/>
    <stop offset="100%" stop-color="#122133"/>
  </linearGradient>
</defs>
"""


def save(im, relpath, mode='RGBA'):
    path = os.path.join(OUT, relpath)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if mode == 'RGB' and im.mode != 'RGB':
        bg = Image.new('RGB', im.size, BG_DARK)
        if im.mode == 'RGBA':
            bg.paste(im, (0, 0), im)
        else:
            bg.paste(im)
        im = bg
    elif mode == 'RGBA' and im.mode != 'RGBA':
        im = im.convert('RGBA')
    im.save(path, format='PNG', optimize=True, compress_level=9)
    return relpath


def load_up(rel):
    return Image.open(os.path.join(SRC, rel)).convert('RGBA')


def render_svg(svg_body, w, h, vb_w=None, vb_h=None):
    vb_w = vb_w or w
    vb_h = vb_h or h
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{w}" height="{h}" viewBox="0 0 {vb_w} {vb_h}">'
        f'{SVG_DEFS}{svg_body}</svg>'
    )
    proc = subprocess.run(
        ['rsvg-convert', '-w', str(w), '-h', str(h), '-f', 'png'],
        input=svg.encode('utf-8'),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return Image.open(io.BytesIO(proc.stdout)).convert('RGBA')


def svg_job(relpath, svg_body, w, h, vb_w=None, vb_h=None, mode='RGBA'):
    im = render_svg(svg_body, w, h, vb_w, vb_h)
    return save(im, relpath, mode=mode)


# =========================================================================
# 1. Upstream MIT art + core original redraws
# =========================================================================
def build_upstream_and_core():
    out = []
    for src_rel, out_rel, size in [
        ('playing_plane/collect_in.png', 'litegui/theme1/touch_playing_plane/collect_in.png', (22, 22)),
        ('playing_plane/collect_out.png', 'litegui/theme1/touch_playing_plane/collect_out.png', (22, 22)),
        ('usb/usb.png', 'litegui/theme1/usb/usb.png', (218, 218)),
        ('touch_list/tf.png', 'litegui/theme1/touch_list/tf.png', (72, 72)),
        ('touch_list/otg.png', 'litegui/theme1/touch_list/otg.png', (72, 72)),
    ]:
        out.append(save(load_up(src_rel).resize(size, Image.LANCZOS), out_rel))
    out.append(save(load_up('screensavers/arrow.png'), 'litegui/theme1/screensavers/arrow.png'))

    # Transparent lock placeholder (33x26) to avoid duplicate arrow on screensaver
    out.append(save(Image.new('RGBA', (33, 26), (0, 0, 0, 0)), 'litegui/theme1/screensavers/lock.png'))

    # Topbar 10x15 battery set (matches stock alpha silhouette)
    mask = Image.new('L', (10, 15), 0)
    for x in range(3, 7):
        mask.putpixel((x, 0), 255)
    for y in range(1, 15):
        for x in range(10):
            mask.putpixel((x, y), 255)
    fill = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
    fill.paste(Image.new('RGBA', (10, 15), GREEN_RGB + (255,)), (0, 0), mask)
    out.append(save(fill, 'litegui/theme1/topbar/battery.png'))
    for name in ('battery_bg.png', 'battery_charge_bg.png'):
        sh = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
        sh.paste(Image.new('RGBA', (10, 15), SHELL_RGB + (255,)), (0, 0), mask)
        out.append(save(sh, 'litegui/theme1/topbar/' + name))
    bolt_rows = [
        '..........', '..........', '..........', '.......#..', '......##..',
        '.....##...', '....##....', '...####...', '..######..', '.....##...',
        '....##....', '...##.....', '...#......', '..#.......', '..........',
    ]
    bolt = Image.new('RGBA', (10, 15), (0, 0, 0, 0))
    for y, row in enumerate(bolt_rows):
        for x, c in enumerate(row):
            if c == '#':
                bolt.putpixel((x, y), CHARGE_RGB + (255,))
    out.append(save(bolt, 'litegui/theme1/topbar/charge_icon.png'))

    # Seekbar progress (320x1) & cursors (9x11)
    prog = Image.new('RGBA', (320, 1))
    bg = Image.new('RGBA', (320, 1))
    for x in range(320):
        t = x / 319
        col = tuple(round(a + (b - a) * t) for a, b in zip(CYAN_RGB, BLUE_RGB))
        prog.putpixel((x, 0), col + (255,))
        bg.putpixel((x, 0), col + (90,))
    out.append(save(prog, 'litegui/theme1/touch_playing_plane/progress.png'))
    out.append(save(bg, 'litegui/theme1/touch_playing_plane/progress_bg.png'))

    rows = [
        '..#####..', '.#######.', '########.', '#########', '#########',
        '#########', '#########', '#########', '########.', '.#######.',
        '..#####..',
    ]
    cur = Image.new('RGBA', (9, 11), (0, 0, 0, 0))
    cur_f = Image.new('RGBA', (9, 11), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == '#':
                cur.putpixel((x, y), WHITE_RGB + (255,))
                cur_f.putpixel((x, y), CYAN_RGB + (255,))
    out.append(save(cur, 'litegui/theme1/touch_playing_plane/cursor.png'))
    out.append(save(cur_f, 'litegui/theme1/touch_playing_plane/cursor_focus.png'))
    return out


# =========================================================================
# 2. Global surfaces, backgrounds, gradients, chrome
# =========================================================================
def make_vgrad(w, h, top_rgba, bot_rgba, border_top=None, border_bot=None):
    im = Image.new('RGBA', (w, h))
    pix = im.load()
    for y in range(h):
        t = y / max(1, h - 1)
        col = tuple(round(a + (b - a) * t) for a, b in zip(top_rgba, bot_rgba))
        for x in range(w):
            pix[x, y] = col
    if border_top:
        for x in range(w):
            pix[x, 0] = border_top
    if border_bot:
        for x in range(w):
            pix[x, h - 1] = border_bot
    return im


def build_surfaces():
    out = []
    # Global dark obsidian background (360x480) & 2-page launcher bg (720x480)
    bg_svg = """
    <defs>
      <radialGradient id="g1" cx="50%" cy="22%" r="78%">
        <stop offset="0%" stop-color="#132236"/>
        <stop offset="55%" stop-color="#0D121B"/>
        <stop offset="100%" stop-color="#080B10"/>
      </radialGradient>
    </defs>
    <rect width="360" height="480" fill="url(#g1)"/>
    """
    out.append(svg_job('litegui/theme1/bg/bg.png', bg_svg, 360, 480))
    out.append(svg_job('litegui/theme1/touch_playing_plane/bg.png', bg_svg, 360, 480))

    lbg_svg = """
    <defs>
      <radialGradient id="lg1" cx="25%" cy="20%" r="48%">
        <stop offset="0%" stop-color="#13243B"/>
        <stop offset="65%" stop-color="#0C1119"/>
        <stop offset="100%" stop-color="#080B10"/>
      </radialGradient>
      <radialGradient id="lg2" cx="75%" cy="20%" r="48%">
        <stop offset="0%" stop-color="#13243B" stop-opacity="0.85"/>
        <stop offset="70%" stop-color="#0C1119" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <rect width="720" height="480" fill="url(#lg1)"/>
    <rect width="720" height="480" fill="url(#lg2)"/>
    """
    out.append(svg_job('litegui/theme1/launcher/bg.png', lbg_svg, 720, 480))

    # Screensaver default bg (360x480 RGB) — sleek dark atmospheric glow
    ss_bg_svg = """
    <defs>
      <radialGradient id="ssg" cx="50%" cy="32%" r="72%">
        <stop offset="0%" stop-color="#14324D"/>
        <stop offset="48%" stop-color="#0D1624"/>
        <stop offset="100%" stop-color="#06080D"/>
      </radialGradient>
    </defs>
    <rect width="360" height="480" fill="url(#ssg)"/>
    <circle cx="180" cy="170" r="145" fill="none" stroke="#19C9FB" stroke-opacity="0.09" stroke-width="1.5"/>
    <circle cx="180" cy="170" r="110" fill="none" stroke="#1B9DF7" stroke-opacity="0.06" stroke-width="1"/>
    """
    out.append(svg_job('litegui/theme1/screensavers/bg.png', ss_bg_svg, 360, 480, mode='RGB'))

    # Now Playing bottom control deck (360x120) & shadows
    out.append(save(
        make_vgrad(360, 120, (16, 22, 33, 255), (9, 12, 18, 255), border_top=(32, 46, 66, 255)),
        'litegui/theme1/touch_playing_plane/buttom_bg.png',
    ))
    # Album shadow (360x360): transparent top 60%, smooth dark fade at bottom for white title/artist
    ash = Image.new('RGBA', (360, 360), (0, 0, 0, 0))
    apix = ash.load()
    for y in range(210, 360):
        t = (y - 210) / 149.0
        a = round(220 * (t ** 1.6))
        for x in range(360):
            apix[x, y] = (8, 11, 17, a)
    out.append(save(ash, 'litegui/theme1/touch_playing_plane/album_shadow.png'))
    out.append(save(
        make_vgrad(360, 360, (8, 11, 17, 215), (8, 11, 17, 235)),
        'litegui/theme1/touch_playing_plane/lrc_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 480, (10, 14, 21, 238), (8, 11, 16, 248)),
        'litegui/theme1/touch_playing_plane/menu_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 25, (6, 9, 14, 175), (6, 9, 14, 0)),
        'litegui/theme1/touch_playing_plane/topbar_shadow.png',
    ))

    # Screensaver shadows
    out.append(save(
        make_vgrad(360, 34, (8, 12, 18, 155), (8, 12, 18, 185)),
        'litegui/theme1/screensavers/text_bg.png',
    ))
    out.append(save(
        make_vgrad(450, 25, (6, 9, 14, 150), (6, 9, 14, 0)),
        'litegui/theme1/screensavers/topbar_shadow.png',
    ))

    # Sub-back & header bars
    out.append(save(
        make_vgrad(360, 110, (12, 16, 24, 255), (15, 20, 30, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/sub_back/sub_back.png',
    ))
    out.append(save(
        make_vgrad(360, 56, (12, 16, 24, 255), (15, 20, 30, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/sub_back/sub_back_short.png',
    ))
    out.append(save(
        make_vgrad(360, 85, (12, 16, 24, 255), (15, 20, 30, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/sub_back/set_sub_back.png',
    ))

    # touch_set surfaces
    out.append(save(
        make_vgrad(360, 110, (12, 16, 24, 255), (15, 21, 31, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/touch_set/module_label_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 40, (14, 19, 29, 255), (14, 19, 29, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/touch_set/category_label_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 14, (11, 15, 22, 255), (11, 15, 22, 255)),
        'litegui/theme1/touch_set/topbar_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 960, (10, 14, 20, 255), (8, 11, 16, 255)),
        'litegui/theme1/touch_set/list_content_bg.png',
    ))
    out.append(save(
        make_vgrad(300, 186, (21, 29, 42, 255), (15, 21, 31, 255), border_top=(42, 60, 84, 255), border_bot=(42, 60, 84, 255)),
        'litegui/theme1/touch_set/msg_bg.png', mode='RGB',
    ))
    out.append(save(
        make_vgrad(280, 145, (21, 29, 42, 255), (15, 21, 31, 255)),
        'litegui/theme1/touch_set/icon_bg.png', mode='RGB',
    ))
    out.append(save(
        make_vgrad(220, 450, (14, 19, 28, 255), (10, 14, 20, 255)),
        'litegui/theme1/touch_set/bg.png', mode='RGB',
    ))

    # Pull-down & pull-up menu panels
    out.append(save(
        make_vgrad(360, 110, (18, 25, 37, 252), (12, 17, 25, 252), border_bot=(38, 56, 80, 255)),
        'litegui/theme1/menu/pull_down_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 240, (18, 25, 37, 252), (10, 14, 21, 252), border_top=(38, 56, 80, 255)),
        'litegui/theme1/menu/pull_up_bg.png',
    ))

    # touch_list surfaces & dividers & scrollbars
    out.append(save(
        make_vgrad(360, 76, (21, 31, 45, 255), (18, 26, 39, 255), border_bot=(30, 44, 62, 255)),
        'litegui/theme1/touch_list/all_item_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 760, (11, 15, 22, 255), (9, 12, 18, 255)),
        'litegui/theme1/touch_list/listview_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 370, (11, 15, 22, 255), (9, 12, 18, 255)),
        'litegui/theme1/touch_list/listview_exception_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 320, (18, 25, 37, 248), (12, 17, 25, 252), border_top=(38, 56, 80, 255)),
        'litegui/theme1/touch_list/menu_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 60, (18, 25, 37, 250), (13, 18, 27, 252), border_top=(38, 56, 80, 255)),
        'litegui/theme1/touch_list/mult_menu_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 243, (18, 25, 37, 248), (12, 17, 25, 252), border_top=(38, 56, 80, 255)),
        'litegui/theme1/touch_list/info_bg.png',
    ))
    out.append(save(
        make_vgrad(360, 46, (10, 14, 20, 0), (10, 14, 20, 220)),
        'litegui/theme1/touch_list/list_view_shade.png',
    ))
    # Subtle hairline dividers
    for rel, w in [('litegui/theme1/touch_list/list_line.png', 260), ('litegui/theme1/touch_list/line_300.png', 300)]:
        ln = Image.new('RGBA', (w, 2), (0, 0, 0, 0))
        lp = ln.load()
        for x in range(w):
            lp[x, 0] = (140, 175, 210, 28)
        out.append(save(ln, rel))
    # Scrollbars (4x388)
    sb = Image.new('RGBA', (4, 388), (85, 115, 145, 140))
    sbf = Image.new('RGBA', (4, 388), CYAN_RGB + (235,))
    out.append(save(sb, 'litegui/theme1/touch_list/listview_scrollbar.png'))
    out.append(save(sbf, 'litegui/theme1/touch_list/listview_scrollbar_focus.png'))

    # Settings backgrounds
    out.append(save(
        make_vgrad(360, 79, (18, 25, 37, 255), (15, 21, 31, 255), border_bot=(30, 43, 61, 255)),
        'litegui/theme1/touch_settings/item_vg_bg.png',
    ))
    out.append(save(
        make_vgrad(300, 48, (22, 31, 45, 255), (18, 26, 38, 255), border_bot=(36, 52, 72, 255)),
        'litegui/theme1/touch_settings/dialog_item_bg.png',
    ))
    out.append(save(
        make_vgrad(300, 45, (22, 31, 45, 255), (18, 26, 38, 255), border_bot=(36, 52, 72, 255)),
        'litegui/theme1/touch_settings/dialog_item_bg40.png',
    ))

    # Volume wheel overlay (360x825) — exact alignment with stock (crest y=370, badge center y=430)
    vol_svg = """
    <defs>
      <radialGradient id="vglow" cx="50%" cy="62%" r="60%">
        <stop offset="0%" stop-color="#19C9FB" stop-opacity="0.30"/>
        <stop offset="55%" stop-color="#1B9DF7" stop-opacity="0.08"/>
        <stop offset="100%" stop-color="#0B0E14" stop-opacity="0"/>
      </radialGradient>
      <filter id="blurGlow" x="-20%" y="-20%" width="140%" height="140%">
        <feGaussianBlur stdDeviation="8"/>
      </filter>
    </defs>
    <rect width="360" height="825" fill="#0B0E14"/>
    <ellipse cx="180" cy="590" rx="220" ry="230" fill="url(#vglow)"/>
    <circle cx="180" cy="600" r="230" fill="none" stroke="#19C9FB" stroke-width="10" stroke-opacity="0.45" filter="url(#blurGlow)"/>
    <circle cx="180" cy="600" r="230" fill="#0E1521" stroke="url(#accentH)" stroke-width="3.5"/>
    <circle cx="180" cy="705" r="215" fill="none" stroke="#19C9FB" stroke-opacity="0.34" stroke-width="1.5"/>
    <circle cx="180" cy="765" r="215" fill="none" stroke="#19C9FB" stroke-opacity="0.26" stroke-width="1.4"/>
    <circle cx="180" cy="825" r="215" fill="none" stroke="#19C9FB" stroke-opacity="0.20" stroke-width="1.3"/>
    <circle cx="180" cy="885" r="215" fill="none" stroke="#1B9DF7" stroke-opacity="0.15" stroke-width="1.2"/>
    <circle cx="180" cy="945" r="215" fill="none" stroke="#1B9DF7" stroke-opacity="0.10" stroke-width="1.1"/>
    <!-- Light center badge at (180,430) so stock dark volume digits stay crisp -->
    <circle cx="180" cy="430" r="52" fill="#DCEEFF" stroke="#19C9FB" stroke-width="3"/>
    <circle cx="180" cy="430" r="30" fill="none" stroke="#7FA8C9" stroke-width="2.5"/>
    """
    out.append(svg_job('litegui/theme1/volume/volume.png', vol_svg, 360, 825))
    return out


# =========================================================================
# 3. SVG job definitions (rendered in parallel via rsvg-convert)
# =========================================================================
def launcher_tile(glyph_svg, accent1, accent2, selected=False):
    grad_id = 'tg'
    bg_fill = 'url(#tileBgSel)' if selected else 'url(#tileBg)'
    stroke = CYAN if selected else '#253348'
    sw = '2.5' if selected else '1.6'
    glow = f'<rect x="7" y="7" width="100" height="100" rx="26" fill="{accent1}" fill-opacity="0.14"/>' if selected else ''
    return f"""
    <defs>
      <linearGradient id="{grad_id}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="{accent1}"/>
        <stop offset="100%" stop-color="{accent2}"/>
      </linearGradient>
    </defs>
    <rect x="7" y="7" width="100" height="100" rx="26" fill="{bg_fill}" stroke="{stroke}" stroke-width="{sw}"/>
    {glow}
    <g stroke="url(#{grad_id})" fill="none" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round">
      {glyph_svg}
    </g>
    """


def collect_svg_jobs():
    jobs = []  # (relpath, svg_body, w, h, vb_w, vb_h, mode)

    def add(rel, body, w, h, vb_w=None, vb_h=None, mode='RGBA'):
        jobs.append((rel, body, w, h, vb_w, vb_h, mode))

    # --- Launcher icons (114x114) ---
    launcher_specs = [
        ('player', CYAN, BLUE,
         '<polygon points="44,35 78,57 44,79" fill="url(#tg)" stroke="none"/>'),
        ('bt', '#38BDF8', '#2563EB',
         '<polyline points="42,42 72,72 57,86 57,28 72,42 42,72"/>'),
        ('sysset', '#60A5FA', '#3B82F6',
         '<circle cx="57" cy="57" r="10"/>'
         '<path d="M53,32 h8 l2,6 a18,18 0 0 1 6,2.5 l5.5,-3 l5.6,5.6 l-3,5.5 a18,18 0 0 1 2.5,6 l6,2 v8 l-6,2 a18,18 0 0 1 -2.5,6 l3,5.5 l-5.6,5.6 l-5.5,-3 a18,18 0 0 1 -6,2.5 l-2,6 h-8 l-2,-6 a18,18 0 0 1 -6,-2.5 l-5.5,3 l-5.6,-5.6 l3,-5.5 a18,18 0 0 1 -2.5,-6 l-6,-2 v-8 l6,-2 a18,18 0 0 1 2.5,-6 l-3,-5.5 l5.6,-5.6 l5.5,3 a18,18 0 0 1 6,-2.5 z" stroke-width="3.4"/>'),
        ('book', '#F472B6', '#EC4899',
         '<path d="M31,37 c10,0 20,3 26,9 c6,-6 16,-9 26,-9 v42 c-10,0 -20,3 -26,8 c-6,-5 -16,-8 -26,-8 z"/>'
         '<line x1="57" y1="46" x2="57" y2="87"/>'),
        ('fm', '#FBBF24', '#F59E0B',
         '<rect x="30" y="42" width="54" height="36" rx="8"/>'
         '<line x1="40" y1="42" x2="72" y2="28"/>'
         '<circle cx="46" cy="60" r="8"/>'
         '<line x1="63" y1="54" x2="74" y2="54"/><line x1="63" y1="64" x2="74" y2="64"/>'),
        ('step', '#34D399', '#10B981',
         '<circle cx="62" cy="34" r="6" fill="url(#tg)" stroke="none"/>'
         '<path d="M44,50 l12,-6 l10,8 l10,-4 M56,46 l-4,17 l-12,16 M54,63 l12,6 l6,12"/>'),
        ('theme', '#A78BFA', '#8B5CF6',
         '<rect x="31" y="34" width="52" height="46" rx="8"/>'
         '<circle cx="45" cy="48" r="4.5" fill="url(#tg)" stroke="none"/>'
         '<polyline points="33,72 49,56 61,68 70,59 81,72"/>'),
        ('about', '#94A3B8', '#64748B',
         '<circle cx="57" cy="57" r="25"/>'
         '<circle cx="57" cy="44" r="3" fill="url(#tg)" stroke="none"/>'
         '<line x1="57" y1="53" x2="57" y2="70"/>'),
        ('doom', '#F97316', '#DC2626',
         '<path d="M30,44 c0,-13 12,-20 27,-20 s27,7 27,20 v12 c0,10 -6,18 -14,22 l-4,8 h-18 l-4,-8 c-8,-4 -14,-12 -14,-22 z" stroke-width="3.6"/>'
         '<polygon points="37,48 52,53 49,61 38,57" fill="url(#tg)" stroke="none"/>'
         '<polygon points="77,48 62,53 65,61 76,57" fill="url(#tg)" stroke="none"/>'
         '<path d="M46,72 h22" stroke-width="3.4"/>'),
    ]
    for name, c1, c2, glyph in launcher_specs:
        add(f'litegui/theme1/launcher/{name}.png', launcher_tile(glyph, c1, c2, False), 114, 114)
        add(f'litegui/theme1/launcher/{name}_s.png', launcher_tile(glyph, c1, c2, True), 114, 114)
    add('litegui/theme1/launcher/radio.png', '<circle cx="6" cy="6" r="3.2" fill="#4B5E78"/>', 12, 12)
    add('litegui/theme1/launcher/radio_s.png', f'<circle cx="6" cy="6" r="4.2" fill="{CYAN}"/>', 12, 12)

    # --- Now Playing controls (touch_playing_plane + play_settings) ---
    add('litegui/theme1/touch_playing_plane/btn_play.png',
        '<circle cx="27.5" cy="27.5" r="25" fill="url(#accent)"/>'
        '<polygon points="22.5,17 40,27.5 22.5,38" fill="#0B0E14"/>', 55, 55)
    add('litegui/theme1/touch_playing_plane/btn_play_s.png',
        '<circle cx="27.5" cy="27.5" r="25" fill="#1282D8" stroke="#19C9FB" stroke-width="2"/>'
        '<polygon points="22.5,17 40,27.5 22.5,38" fill="#FFFFFF"/>', 55, 55)
    add('litegui/theme1/touch_playing_plane/btn_pause.png',
        '<circle cx="27.5" cy="27.5" r="25" fill="url(#accent)"/>'
        '<rect x="19.5" y="17" width="5.5" height="21" rx="2" fill="#0B0E14"/>'
        '<rect x="30" y="17" width="5.5" height="21" rx="2" fill="#0B0E14"/>', 55, 55)
    add('litegui/theme1/touch_playing_plane/btn_pause_s.png',
        '<circle cx="27.5" cy="27.5" r="25" fill="#1282D8" stroke="#19C9FB" stroke-width="2"/>'
        '<rect x="19.5" y="17" width="5.5" height="21" rx="2" fill="#FFFFFF"/>'
        '<rect x="30" y="17" width="5.5" height="21" rx="2" fill="#FFFFFF"/>', 55, 55)

    for fn, col in [('btn_prev.png', FG), ('btn_prev_s.png', CYAN)]:
        add(f'litegui/theme1/touch_playing_plane/{fn}',
            f'<rect x="2" y="4" width="3" height="17" rx="1.2" fill="{col}"/>'
            f'<polygon points="17,4 6,12.5 17,21" fill="{col}"/>', 19, 25)
    for fn, col in [('btn_next.png', FG), ('btn_next_s.png', CYAN)]:
        add(f'litegui/theme1/touch_playing_plane/{fn}',
            f'<polygon points="2,4 13,12.5 2,21" fill="{col}"/>'
            f'<rect x="14" y="4" width="3" height="17" rx="1.2" fill="{col}"/>', 19, 25)
    for fn, col in [('ic_more.png', FG), ('ic_more_s.png', CYAN)]:
        add(f'litegui/theme1/touch_playing_plane/{fn}',
            f'<circle cx="20" cy="12" r="2.4" fill="{col}"/>'
            f'<circle cx="20" cy="20" r="2.4" fill="{col}"/>'
            f'<circle cx="20" cy="28" r="2.4" fill="{col}"/>', 40, 40)

    # Default album cover (360x360)
    add('litegui/theme1/touch_playing_plane/default_cover.png', """
        <defs>
          <radialGradient id="dc" cx="50%" cy="46%" r="60%">
            <stop offset="0%" stop-color="#1A2639"/>
            <stop offset="70%" stop-color="#101622"/>
            <stop offset="100%" stop-color="#090C12"/>
          </radialGradient>
        </defs>
        <rect width="360" height="360" fill="url(#dc)"/>
        <circle cx="180" cy="162" r="98" fill="#0D121B" stroke="#243349" stroke-width="2"/>
        <circle cx="180" cy="162" r="76" fill="none" stroke="#1E2C40" stroke-width="1.2"/>
        <circle cx="180" cy="162" r="54" fill="none" stroke="#1E2C40" stroke-width="1.2"/>
        <circle cx="180" cy="162" r="32" fill="#131C2B" stroke="url(#accent)" stroke-width="2.5"/>
        <circle cx="180" cy="162" r="9" fill="#0B0E14" stroke="#19C9FB" stroke-width="2"/>
    """, 360, 360)

    # Play mode icons (play_settings/ 28x22 AND topbar/ 20x18)
    pm_svgs = {
        'loop': (
            '<path d="M5,10 a5,5 0 0 1 5,-5 h10" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="17,2.5 21,5 17,7.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            '<path d="M23,12 a5,5 0 0 1 -5,5 h-10" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="11,14.5 7,17 11,19.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        ),
        'single': (
            '<path d="M5,10 a5,5 0 0 1 5,-5 h10" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="17,2.5 21,5 17,7.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            '<path d="M23,12 a5,5 0 0 1 -5,5 h-10" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="11,14.5 7,17 11,19.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            '<text x="14" y="14.2" text-anchor="middle" font-family="' + FONT + '" font-size="9" font-weight="700" fill="{c}">1</text>'
        ),
        'order': (
            '<line x1="4" y1="6" x2="21" y2="6" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<line x1="4" y1="11" x2="21" y2="11" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<line x1="4" y1="16" x2="21" y2="16" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="18,13 22.5,16 18,19" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        ),
        'random': (
            '<path d="M4,6 h5 c3,0 5,10 9,10 h4" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<path d="M4,16 h5 c3,0 5,-10 9,-10 h4" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
            '<polyline points="19,3.5 23,6 19,8.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            '<polyline points="19,13.5 23,16 19,18.5" fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        ),
    }
    for name, tmpl in pm_svgs.items():
        add(f'litegui/theme1/play_settings/{name}.png', tmpl.format(c=FG), 28, 22, 28, 22)
        add(f'litegui/theme1/topbar/{name}.png', tmpl.format(c='#CBD5E1'), 20, 18, 28, 22)

    # --- Topbar status icons ---
    add('litegui/theme1/topbar/play.png', f'<polygon points="2,1.5 11,6 2,10.5" fill="{CYAN}"/>', 12, 12)
    add('litegui/theme1/topbar/pause.png',
        f'<rect x="2" y="1.5" width="3" height="9" rx="0.8" fill="{FG}"/>'
        f'<rect x="7" y="1.5" width="3" height="9" rx="0.8" fill="{FG}"/>', 12, 12)
    for fn, col in [('bluetooth.png', CYAN), ('bluetooth_unconnect.png', MUTED)]:
        add(f'litegui/theme1/topbar/{fn}',
            f'<polyline points="2.2,4.5 8.8,10.5 5.5,13.5 5.5,1.5 8.8,4.5 2.2,10.5" '
            f'fill="none" stroke="{col}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>', 11, 15)
    add('litegui/theme1/topbar/speaker.png',
        f'<polygon points="1.5,5.5 4.8,5.5 8.2,2.5 8.2,12.5 4.8,9.5 1.5,9.5" fill="{FG}"/>'
        f'<path d="M10.5,5 a3.5,3.5 0 0 1 0,5" fill="none" stroke="{CYAN}" stroke-width="1.4" stroke-linecap="round"/>', 15, 15)
    for name, txt, col in [
        ('po', 'PO', FG), ('lo', 'LO', CYAN), ('balance', 'BAL', CYAN),
        ('usb', 'USB', CYAN), ('adb', 'ADB', '#34D399'), ('a2dp', 'BT', CYAN),
    ]:
        add(f'litegui/theme1/topbar/{name}.png',
            f'<rect x="1.5" y="2" width="36" height="15" rx="4" fill="#162233" stroke="{col}" stroke-width="1.2"/>'
            f'<text x="19.5" y="12.8" text-anchor="middle" font-family="{FONT}" font-size="9.5" font-weight="700" fill="{col}">{txt}</text>',
            39, 19)

    # --- Pull-down & Pull-up quick menus (menu/) ---
    def toggle_pill(label1, label2, active=False):
        if active:
            bg = '<circle cx="25" cy="25" r="23" fill="url(#accent)"/>'
            fg = '#09101A'
        else:
            bg = f'<circle cx="25" cy="25" r="23" fill="{SURFACE_HI}" stroke="{BORDER}" stroke-width="1.5"/>'
            fg = FG
        if label2:
            body = (
                f'<text x="25" y="23" text-anchor="middle" font-family="{FONT}" font-size="11.5" font-weight="700" fill="{fg}">{label1}</text>'
                f'<text x="25" y="35" text-anchor="middle" font-family="{FONT}" font-size="8.5" font-weight="700" fill="{fg}" opacity="0.88">{label2}</text>'
            )
        else:
            body = f'<text x="25" y="29" text-anchor="middle" font-family="{FONT}" font-size="11.5" font-weight="700" fill="{fg}">{label1}</text>'
        return bg + body

    bt_glyph_off = (
        f'<circle cx="25" cy="25" r="23" fill="{SURFACE_HI}" stroke="{BORDER}" stroke-width="1.5"/>'
        f'<polyline points="19.5,16 30.5,27 25,32 25,11 30.5,16 19.5,27" fill="none" stroke="{MUTED}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<text x="25" y="42" text-anchor="middle" font-family="{FONT}" font-size="7.5" font-weight="700" fill="{MUTED}">OFF</text>'
    )
    bt_glyph_on = (
        '<circle cx="25" cy="25" r="23" fill="url(#accent)"/>'
        '<polyline points="19.5,16 30.5,27 25,32 25,11 30.5,16 19.5,27" fill="none" stroke="#09101A" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<text x="25" y="42" text-anchor="middle" font-family="' + FONT + '" font-size="7.5" font-weight="700" fill="#09101A">ON</text>'
    )
    add('litegui/theme1/menu/bt.png', bt_glyph_off, 50, 50)
    add('litegui/theme1/menu/bt_s.png', bt_glyph_on, 50, 50)
    add('litegui/theme1/menu/gain.png', toggle_pill('GAIN', 'LOW', False), 50, 50)
    add('litegui/theme1/menu/gain_s.png', toggle_pill('GAIN', 'HIGH', True), 50, 50)
    add('litegui/theme1/menu/usb.png', toggle_pill('USB', 'DRIVE', False), 50, 50)
    add('litegui/theme1/menu/usb_s.png', toggle_pill('DAC', 'IN', True), 50, 50)
    add('litegui/theme1/menu/dac.png', toggle_pill('USB', 'DAC', True), 50, 50)
    add('litegui/theme1/menu/dock.png', toggle_pill('USB', 'DOCK', True), 50, 50)
    out_off = (
        f'<circle cx="25" cy="25" r="23" fill="{SURFACE_HI}" stroke="{BORDER}" stroke-width="1.5"/>'
        f'<path d="M16,26 v7 a3,3 0 0 0 3,3 h12 a3,3 0 0 0 3,-3 v-7" fill="none" stroke="{FG}" stroke-width="2.2" stroke-linecap="round"/>'
        f'<polyline points="20,19 25,13 30,19" fill="none" stroke="{FG}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<line x1="25" y1="14" x2="25" y2="29" stroke="{FG}" stroke-width="2.2" stroke-linecap="round"/>'
    )
    out_on = (
        '<circle cx="25" cy="25" r="23" fill="url(#accent)"/>'
        '<path d="M16,26 v7 a3,3 0 0 0 3,3 h12 a3,3 0 0 0 3,-3 v-7" fill="none" stroke="#09101A" stroke-width="2.2" stroke-linecap="round"/>'
        '<polyline points="20,19 25,13 30,19" fill="none" stroke="#09101A" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        '<line x1="25" y1="14" x2="25" y2="29" stroke="#09101A" stroke-width="2.2" stroke-linecap="round"/>'
    )
    add('litegui/theme1/menu/output.png', out_off, 50, 50)
    add('litegui/theme1/menu/output_s.png', out_on, 50, 50)

    # Pull-up vertical sliders & card
    add('litegui/theme1/menu/fun_bg.png',
        f'<rect x="1" y="1" width="170" height="112" rx="14" fill="{SURFACE}" stroke="{BORDER}" stroke-width="1.5"/>', 172, 114)
    add('litegui/theme1/menu/vol_bg.png',
        f'<rect x="1" y="1" width="58" height="111" rx="14" fill="{SURFACE}" stroke="{BORDER}" stroke-width="1.5"/>', 60, 113)
    add('litegui/theme1/menu/vol_progress.png',
        '<rect x="2" y="2" width="56" height="109" rx="13" fill="url(#accentV)"/>', 60, 113)
    add('litegui/theme1/menu/cursor.png', '<rect x="14" y="0" width="32" height="1" fill="#FFFFFF" fill-opacity="0.7"/>', 60, 1)
    add('litegui/theme1/menu/brightness.png',
        '<circle cx="30" cy="30" r="17" fill="#0A111B" fill-opacity="0.38"/>'
        f'<circle cx="30" cy="30" r="6" fill="none" stroke="{FG}" stroke-width="2.3"/>'
        f'<g stroke="{FG}" stroke-width="2.1" stroke-linecap="round">'
        '<line x1="30" y1="16" x2="30" y2="20"/><line x1="30" y1="40" x2="30" y2="44"/>'
        '<line x1="16" y1="30" x2="20" y2="30"/><line x1="40" y1="30" x2="44" y2="30"/>'
        '<line x1="20.1" y1="20.1" x2="22.9" y2="22.9"/><line x1="37.1" y1="37.1" x2="39.9" y2="39.9"/>'
        '<line x1="39.9" y1="20.1" x2="37.1" y2="22.9"/><line x1="22.9" y1="37.1" x2="20.1" y2="39.9"/></g>', 60, 60)
    add('litegui/theme1/menu/vol.png',
        '<circle cx="30" cy="30" r="17" fill="#0A111B" fill-opacity="0.38"/>'
        f'<polygon points="18,26 24,26 31,20 31,40 24,34 18,34" fill="{FG}"/>'
        f'<path d="M35,25 a6,6 0 0 1 0,10" fill="none" stroke="{FG}" stroke-width="2.3" stroke-linecap="round"/>'
        f'<path d="M39,21 a11,11 0 0 1 0,18" fill="none" stroke="{FG}" stroke-width="2.1" stroke-linecap="round" opacity="0.8"/>', 60, 60)
    add('litegui/theme1/menu/play.png', f'<polygon points="2,2 17,11 2,20" fill="{CYAN}"/>', 19, 22)
    add('litegui/theme1/menu/pause.png',
        f'<rect x="3" y="2" width="4.2" height="18" rx="1.4" fill="{FG}"/>'
        f'<rect x="11.8" y="2" width="4.2" height="18" rx="1.4" fill="{FG}"/>', 19, 22)
    for fn, col in [('prev.png', FG), ('prev_null.png', '#475569')]:
        add(f'litegui/theme1/menu/{fn}',
            f'<rect x="1" y="3" width="2.6" height="16" rx="1" fill="{col}"/>'
            f'<polygon points="13,3 4.2,11 13,19" fill="{col}"/>', 14, 22)
    for fn, col in [('next.png', FG), ('next_null.png', '#475569')]:
        add(f'litegui/theme1/menu/{fn}',
            f'<polygon points="1,3 9.8,11 1,19" fill="{col}"/>'
            f'<rect x="10.4" y="3" width="2.6" height="16" rx="1" fill="{col}"/>', 14, 22)

    # --- Category (71x71) & Module top-strip (38x38) ---
    cat_glyphs = {
        'all': '<rect x="12" y="12" width="16" height="16" rx="3.5"/><rect x="36" y="12" width="16" height="16" rx="3.5"/>'
               '<rect x="12" y="36" width="16" height="16" rx="3.5"/><rect x="36" y="36" width="16" height="16" rx="3.5"/>',
        'album': '<circle cx="32" cy="32" r="21"/><circle cx="32" cy="32" r="7"/>',
        'artist': '<circle cx="32" cy="22" r="10"/><path d="M13,52 c2,-11 10,-16 19,-16 s17,5 19,16"/>',
        'collect': '<path d="M32,52 C14,40 10,27 17,18 c5,-6 12,-4 15,2 c3,-6 10,-8 15,-2 c7,9 3,22 -15,34 z"/>',
        'explorer': '<path d="M10,20 a4,4 0 0 1 4,-4 h13 l5,6 h18 a4,4 0 0 1 4,4 v22 a4,4 0 0 1 -4,4 h-36 a4,4 0 0 1 -4,-4 z"/>',
        'format': '<path d="M16,10 h22 l12,12 v32 a3,3 0 0 1 -3,3 h-31 a3,3 0 0 1 -3,-3 v-41 a3,3 0 0 1 3,-3 z"/>'
                  '<polyline points="38,10 38,22 50,22"/><line x1="22" y1="35" x2="42" y2="35"/><line x1="22" y1="44" x2="36" y2="44"/>',
        'genre': '<circle cx="28" cy="36" r="16"/><circle cx="28" cy="36" r="5"/><path d="M44,14 l6,4 v14 l-6,4"/>',
        'playlist': '<line x1="12" y1="18" x2="38" y2="18"/><line x1="12" y1="32" x2="34" y2="32"/><line x1="12" y1="46" x2="28" y2="46"/>'
                    '<path d="M44,46 v-20 l10,-3 v6"/><circle cx="40" cy="46" r="4"/>',
        'recent': '<circle cx="32" cy="32" r="21"/><polyline points="32,19 32,33 43,39"/>',
    }
    for name, glyph in cat_glyphs.items():
        # Category 71x71 in a crisp dark badge with cyan->blue vector glyph
        add(f'litegui/theme1/category/{name}.png',
            f'<rect x="2" y="2" width="60" height="60" rx="16" fill="{SURFACE}" stroke="{BORDER}" stroke-width="1.8"/>'
            f'<g fill="none" stroke="url(#accent)" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>',
            71, 71, 64, 64)
        # Module top-strip 38x38: muted unselected, cyan selected
        add(f'litegui/theme1/module/{name}.png',
            f'<g fill="none" stroke="{MUTED}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>',
            38, 38, 64, 64)
        add(f'litegui/theme1/module/{name}_s.png',
            f'<g fill="none" stroke="url(#accent)" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>',
            38, 38, 64, 64)

    # --- touch_set main navigation tabs (38x38 / 36x36) ---
    tab_specs = [
        ('label_local_music', 38, '<path d="M22,42 v-22 l24,-5 v22"/><circle cx="17" cy="43" r="6"/><circle cx="41" cy="38" r="6"/>'),
        ('label_song_list', 38, '<line x1="14" y1="18" x2="50" y2="18"/><line x1="14" y1="32" x2="50" y2="32"/><line x1="14" y1="46" x2="40" y2="46"/>'),
        ('label_search', 36, '<circle cx="28" cy="28" r="15"/><line x1="39" y1="39" x2="52" y2="52"/>'),
        ('label_settings', 38, '<circle cx="32" cy="32" r="10"/><path d="M32,12 v6 M32,46 v6 M12,32 h6 M46,32 h6 M18,18 l4,4 M42,42 l4,4 M46,18 l-4,4 M22,42 l-4,4"/>'),
    ]
    for name, sz, glyph in tab_specs:
        add(f'litegui/theme1/touch_set/{name}.png',
            f'<g fill="none" stroke="{MUTED}" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>',
            sz, sz, 64, 64)
        add(f'litegui/theme1/touch_set/{name}_s.png',
            f'<g fill="none" stroke="url(#accent)" stroke-width="4.4" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>',
            sz, sz, 64, 64)

    # --- sub_back navigation icons ---
    for fn, col in [('btn_back.png', FG), ('btn_back_s.png', CYAN)]:
        add(f'litegui/theme1/sub_back/{fn}',
            f'<polyline points="10,2 2,10.5 10,19" fill="none" stroke="{col}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>', 12, 21)
    add('litegui/theme1/sub_back/btn_back_2.png',
        f'<polyline points="15,4 7,12 15,20" fill="none" stroke="{FG}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>', 24, 24)
    add('litegui/theme1/sub_back/close.png',
        f'<line x1="5" y1="5" x2="19" y2="19" stroke="{FG}" stroke-width="2.2" stroke-linecap="round"/>'
        f'<line x1="19" y1="5" x2="5" y2="19" stroke="{FG}" stroke-width="2.2" stroke-linecap="round"/>', 24, 24)
    for fn, col in [('set.png', FG), ('set_s.png', CYAN)]:
        add(f'litegui/theme1/sub_back/{fn}',
            f'<circle cx="15" cy="15" r="5" fill="none" stroke="{col}" stroke-width="2"/>'
            f'<path d="M15,5 v3 M15,22 v3 M5,15 h3 M22,15 h3 M8,8 l2.2,2.2 M19.8,19.8 l2.2,2.2 M22,8 l-2.2,2.2 M10.2,19.8 l-2.2,2.2" stroke="{col}" stroke-width="2" stroke-linecap="round"/>', 30, 30)
    add('litegui/theme1/sub_back/btn_playlist.png',
        f'<line x1="4" y1="7" x2="20" y2="7" stroke="{FG}" stroke-width="2" stroke-linecap="round"/>'
        f'<line x1="4" y1="12" x2="20" y2="12" stroke="{FG}" stroke-width="2" stroke-linecap="round"/>'
        f'<line x1="4" y1="17" x2="15" y2="17" stroke="{FG}" stroke-width="2" stroke-linecap="round"/>', 24, 24)
    add('litegui/theme1/sub_back/btn_songlist.png',
        f'<circle cx="10" cy="13" r="6" fill="none" stroke="{FG}" stroke-width="1.8"/>'
        f'<circle cx="10" cy="13" r="1.8" fill="{CYAN}"/>'
        f'<line x1="18" y1="8" x2="22" y2="8" stroke="{FG}" stroke-width="1.8" stroke-linecap="round"/>'
        f'<line x1="18" y1="13" x2="22" y2="13" stroke="{FG}" stroke-width="1.8" stroke-linecap="round"/>'
        f'<line x1="18" y1="18" x2="22" y2="18" stroke="{FG}" stroke-width="1.8" stroke-linecap="round"/>', 24, 24)
    add('litegui/theme1/sub_back/ic_folder.png',
        f'<path d="M3,7 a2,2 0 0 1 2,-2 h5 l2,2.5 h7 a2,2 0 0 1 2,2 v8.5 a2,2 0 0 1 -2,2 h-14 a2,2 0 0 1 -2,-2 z" fill="none" stroke="{FG}" stroke-width="1.8"/>', 24, 24)

    # --- touch_list tiles & icons ---
    def list_tile(glyph, rgb_mode=False):
        bg = f'<rect x="0" y="0" width="72" height="72" fill="#131B28"/>' if rgb_mode else ''
        card = f'<rect x="4" y="4" width="64" height="64" rx="14" fill="{SURFACE_HI}" stroke="{BORDER}" stroke-width="1.6"/>'
        return bg + card + f'<g fill="none" stroke="url(#accent)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">{glyph}</g>'

    add('litegui/theme1/touch_list/list_default_cover.png',
        list_tile('<path d="M29,48 v-21 l20,-4 v20"/><circle cx="24" cy="49" r="5"/><circle cx="44" cy="44" r="5"/>', True), 72, 72, mode='RGB')
    add('litegui/theme1/touch_list/list_default_album.png',
        list_tile('<circle cx="36" cy="36" r="18"/><circle cx="36" cy="36" r="6"/>', True), 72, 72, mode='RGB')
    add('litegui/theme1/touch_list/list_default_artist.png',
        list_tile('<circle cx="36" cy="27" r="9"/><path d="M19,53 c2,-9 8,-13 17,-13 s15,4 17,13"/>', True), 72, 72, mode='RGB')
    add('litegui/theme1/touch_list/list_m3u.png',
        list_tile('<line x1="20" y1="26" x2="46" y2="26"/><line x1="20" y1="36" x2="42" y2="36"/><line x1="20" y1="46" x2="36" y2="46"/><circle cx="48" cy="46" r="4"/>', True), 72, 72, mode='RGB')
    add('litegui/theme1/touch_list/list_default_genre.png',
        list_tile('<circle cx="34" cy="40" r="14"/><circle cx="34" cy="40" r="4.5"/><path d="M47,20 l5,3 v12"/>', False), 72, 72)
    add('litegui/theme1/touch_list/list_folder.png',
        list_tile('<path d="M16,25 a3,3 0 0 1 3,-3 h11 l4,5 h19 a3,3 0 0 1 3,3 v19 a3,3 0 0 1 -3,3 h-34 a3,3 0 0 1 -3,-3 z"/>', False), 72, 72)
    add('litegui/theme1/touch_list/playing.png',
        f'<rect x="4" y="4" width="64" height="64" rx="14" fill="#12273A" stroke="{CYAN}" stroke-width="1.8"/>'
        '<polygon points="28,22 50,36 28,50" fill="url(#accent)"/>', 72, 72)
    add('litegui/theme1/touch_list/pause.png',
        f'<rect x="4" y="4" width="64" height="64" rx="14" fill="{SURFACE_HI}" stroke="{BORDER}" stroke-width="1.6"/>'
        '<rect x="24" y="22" width="8" height="28" rx="2.5" fill="url(#accent)"/>'
        '<rect x="40" y="22" width="8" height="28" rx="2.5" fill="url(#accent)"/>', 72, 72)
    add('litegui/theme1/touch_list/add_collect.png',
        list_tile('<path d="M36,52 C21,42 18,31 23,24 c4,-5 10,-3 13,2 c3,-5 9,-7 13,-2 c5,7 2,18 -13,28 z"/>', False), 72, 72)
    add('litegui/theme1/touch_list/add_m3u.png',
        list_tile('<line x1="36" y1="22" x2="36" y2="50"/><line x1="22" y1="36" x2="50" y2="36"/>', False), 72, 72)
    add('litegui/theme1/touch_list/local.png',
        list_tile('<rect x="21" y="18" width="30" height="36" rx="4"/><line x1="28" y1="45" x2="44" y2="45"/>', False), 72, 72)
    add('litegui/theme1/touch_list/tf_update.png',
        list_tile('<path d="M22,36 a14,14 0 0 1 25,-8"/><polyline points="47,20 47,29 38,29"/><path d="M50,36 a14,14 0 0 1 -25,8"/><polyline points="25,52 25,43 34,43"/>', False), 72, 72)
    add('litegui/theme1/touch_list/save_list.png',
        list_tile('<path d="M20,42 v7 a3,3 0 0 0 3,3 h26 a3,3 0 0 0 3,-3 v-7"/><line x1="36" y1="20" x2="36" y2="41"/><polyline points="28,33 36,42 44,33"/>', False), 72, 72)
    add('litegui/theme1/touch_list/load_list.png',
        list_tile('<path d="M20,42 v7 a3,3 0 0 0 3,3 h26 a3,3 0 0 0 3,-3 v-7"/><line x1="36" y1="41" x2="36" y2="20"/><polyline points="28,28 36,19 44,28"/>', False), 72, 72)

    add('litegui/theme1/touch_list/list_select.png',
        f'<rect x="4" y="4" width="20" height="20" rx="5" fill="none" stroke="{MUTED}" stroke-width="2"/>', 28, 28)
    add('litegui/theme1/touch_list/list_select_s.png',
        '<rect x="4" y="4" width="20" height="20" rx="5" fill="url(#accent)"/>'
        '<polyline points="9,14.5 12.8,18.2 19.5,10.5" fill="none" stroke="#09101A" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>', 28, 28)
    add('litegui/theme1/touch_list/mult_select.png',
        f'<rect x="3" y="3" width="18" height="18" rx="4.5" fill="none" stroke="{MUTED}" stroke-width="1.8"/>', 24, 24)
    add('litegui/theme1/touch_list/mult_select_s.png',
        '<rect x="3" y="3" width="18" height="18" rx="4.5" fill="url(#accent)"/>'
        '<polyline points="7.5,12.5 10.8,15.8 16.8,9" fill="none" stroke="#09101A" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>', 24, 24)
    add('litegui/theme1/touch_list/list_enter.png',
        f'<polyline points="9,5 16,12 9,19" fill="none" stroke="{MUTED}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>', 24, 24)
    add('litegui/theme1/touch_list/music_update.png',
        '<rect x="1" y="1" width="198" height="36" rx="18" fill="url(#accent)"/>', 200, 38)

    # --- Playing mini equalizer animation (playing/ 38x38) ---
    eq_frames = [
        ('pause.png', [10, 14, 18, 12], MUTED),
        ('playing0.png', [10, 22, 14, 24], 'url(#accentV)'),
        ('playing1.png', [22, 12, 24, 14], 'url(#accentV)'),
        ('playing2.png', [14, 25, 10, 20], 'url(#accentV)'),
        ('playing3.png', [20, 16, 22, 10], 'url(#accentV)'),
    ]
    for fn, heights, fill in eq_frames:
        bars = []
        for i, h in enumerate(heights):
            x = 7 + i * 7
            y = 31 - h
            bars.append(f'<rect x="{x}" y="{y}" width="4" height="{h}" rx="2" fill="{fill}"/>')
        add(f'litegui/theme1/playing/{fn}', ''.join(bars), 38, 38)

    # --- Screensaver clean geometric clock digits (0-9, colon, am, pm) ---
    for d in range(10):
        w = 28 if d == 1 else 30
        add(f'litegui/theme1/screensavers/{d}.png',
            f'<text x="{w/2}" y="35.5" text-anchor="middle" font-family="{FONT}" font-size="40" font-weight="300" fill="{FG}">{d}</text>', w, 43)
    add('litegui/theme1/screensavers/colon.png',
        f'<circle cx="6.5" cy="14" r="2.6" fill="{CYAN}"/><circle cx="6.5" cy="29" r="2.6" fill="{CYAN}"/>', 13, 43)
    add('litegui/theme1/screensavers/am.png',
        f'<text x="14" y="15" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="600" fill="{CYAN}">AM</text>', 28, 20)
    add('litegui/theme1/screensavers/pm.png',
        f'<text x="13.5" y="15" text-anchor="middle" font-family="{FONT}" font-size="13" font-weight="600" fill="{CYAN}">PM</text>', 27, 20)

    # --- DAC icon (218x218) ---
    add('litegui/theme1/dac/dac.png',
        f'<circle cx="109" cy="109" r="88" fill="{SURFACE}" stroke="url(#accent)" stroke-width="5"/>'
        f'<circle cx="109" cy="109" r="68" fill="none" stroke="{BORDER}" stroke-width="2" stroke-dasharray="6 6"/>'
        f'<text x="109" y="112" text-anchor="middle" font-family="{FONT}" font-size="38" font-weight="700" fill="{FG}">DAC</text>'
        f'<text x="109" y="138" text-anchor="middle" font-family="{FONT}" font-size="14" font-weight="600" fill="{CYAN}">USB AUDIO</text>', 218, 218)

    # --- Charge screen (162x65 battery + 84x35 bolt) ---
    add('litegui/theme1/charge/battery.png',
        '<rect x="3" y="4" width="144" height="57" rx="12" fill="#00D010"/>'
        '<rect x="149" y="20" width="10" height="25" rx="4" fill="#00D010"/>', 162, 65)
    add('litegui/theme1/charge/battery_bg.png',
        f'<rect x="3" y="4" width="144" height="57" rx="12" fill="#1C2A38" stroke="#3C5A6E" stroke-width="3"/>'
        f'<rect x="149" y="20" width="10" height="25" rx="4" fill="#3C5A6E"/>', 162, 65)
    add('litegui/theme1/charge/charge.png',
        '<polygon points="48,2 14,20 38,20 34,33 70,15 46,15" fill="#F0AA00"/>', 84, 35)

    # --- touch_settings sliders & radios ---
    add('litegui/theme1/touch_settings/progress.png',
        '<rect x="0" y="5" width="272" height="6" rx="3" fill="url(#accentH)"/>', 272, 16)
    add('litegui/theme1/touch_settings/progress_bg.png',
        '<rect x="0" y="6" width="272" height="5" rx="2.5" fill="#233144"/>', 272, 17)
    add('litegui/theme1/touch_settings/progress_no_select.png',
        '<rect x="0" y="5" width="272" height="6" rx="3" fill="#475569"/>', 272, 16)
    add('litegui/theme1/touch_settings/cursor.png', f'<circle cx="5" cy="5" r="4.5" fill="{FG}"/>', 10, 10)
    add('litegui/theme1/touch_settings/cursor_focus.png', f'<circle cx="6" cy="6" r="5.5" fill="{CYAN}"/>', 12, 12)
    add('litegui/theme1/touch_settings/ic_radio.png',
        f'<circle cx="6" cy="6" r="4.8" fill="none" stroke="{MUTED}" stroke-width="1.5"/>', 12, 12)
    add('litegui/theme1/touch_settings/ic_radio_s.png',
        f'<circle cx="6" cy="6" r="4.8" fill="none" stroke="{CYAN}" stroke-width="1.5"/>'
        f'<circle cx="6" cy="6" r="2.4" fill="{CYAN}"/>', 12, 12)

    return jobs


def write_manifest():
    entries = []
    for top in ('litegui', 'layout'):
        root_dir = os.path.join(OUT, top)
        if not os.path.isdir(root_dir):
            continue
        for root, _, files in os.walk(root_dir):
            for f in sorted(files):
                p = os.path.join(root, f)
                rel = os.path.relpath(p, OUT)
                entries.append((rel, hashlib.sha256(open(p, 'rb').read()).hexdigest()))
    with open(os.path.join(OUT, 'manifest.txt'), 'w') as mf:
        for rel, h in sorted(entries):
            mf.write(f'{h}  {rel}\n')
    return entries


def main():
    os.makedirs(OUT, exist_ok=True)
    written = []
    written.extend(build_upstream_and_core())
    written.extend(build_surfaces())

    jobs = collect_svg_jobs()
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 4)) as ex:
        futs = [ex.submit(svg_job, *j) for j in jobs]
        for fut in concurrent.futures.as_completed(futs):
            written.append(fut.result())

    entries = write_manifest()
    total_bytes = sum(os.path.getsize(os.path.join(OUT, rel)) for rel, _ in entries)
    print(f'{len(written)} PNG assets built ({len(entries)} total files in manifest, {total_bytes / 1024:.1f} KiB)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

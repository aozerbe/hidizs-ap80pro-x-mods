/*
 * doomgeneric_ap80.c — Hidizs AP80 Pro-X (Ingenic X1000E, 360x480 /dev/fb0,
 * GT9XX capacitive touchscreen + gpio-keys + sa-ring-keys) backend for doomgeneric.
 *
 * Layout (360x480 portrait):
 *   y =   0..249 : Classic DOOM 320x200 scaled cleanly to 360x250
 *   y = 250..479 : Unified-themed multi-touch tactile gamepad HUD:
 *                  - Top bar: ESC, MAP, WEP, RUN, EXIT
 *                  - Left:    Virtual D-Pad (Forward / Back / Turn L / Turn R)
 *                  - Right:   USE, FIRE, STR L, STR R, OK (Enter)
 *
 * Physical hardware controls (active simultaneously with touch):
 *   - Play/Pause button (164/200/201) : FIRE (also ENTER when in menu)
 *   - Next button       (163/106)     : USE / Open door
 *   - Prev button       (165/105)     : Cycle weapon (1..7)
 *   - Volume wheel      (115 / 114)   : Headphone hardware volume (+/-)
 *   - Power / Home      (116 / 172)   : ESC (hold >= 1.5s to exit to HiBy Music)
 */

#include "doomgeneric.h"
#include "doomkeys.h"

extern void I_ShutdownSound(void);
extern void AP80_AudioAdjustVolume(int delta);
extern int AP80_AudioGetVolume(void);

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

/*
 * Exact MIPS32 Linux 3.10 UAPI definitions (avoiding x86_64 ioctl bit-layout
 * differences and musl 1.2's 64-bit time_t struct timeval mismatch).
 */
#define MIPS_IOR(type, nr, sz) ((2u << 29) | (((uint32_t)(sz)) << 16) | (((uint32_t)(type)) << 8) | ((uint32_t)(nr)))

#define FBIOGET_VSCREENINFO 0x4600u
#define FBIOGET_FSCREENINFO 0x4602u
#define FBIOPAN_DISPLAY     0x4606u
/* Ingenic X1000E jz-fb Smart LCD (SLCD) ioctls (verified from hiby_player 0x470888..0x470f90) */
#define JZFB_SET_SLEEP      0x80044620u
#define JZFB_GET_FREE_BUF   0x80044660u
#define JZFB_START_DMA      0x80044661u

struct fb_bitfield {
    uint32_t offset;
    uint32_t length;
    uint32_t msb_right;
};

struct fb_fix_screeninfo {
    char id[16];
    uint32_t smem_start;
    uint32_t smem_len;
    uint32_t type;
    uint32_t type_aux;
    uint32_t visual;
    uint16_t xpanstep;
    uint16_t ypanstep;
    uint16_t ywrapstep;
    uint16_t _pad;
    uint32_t line_length;
    uint32_t mmio_start;
    uint32_t mmio_len;
    uint32_t accel;
    uint16_t capabilities;
    uint16_t reserved[2];
};

struct fb_var_screeninfo {
    uint32_t xres;
    uint32_t yres;
    uint32_t xres_virtual;
    uint32_t yres_virtual;
    uint32_t xoffset;
    uint32_t yoffset;
    uint32_t bits_per_pixel;
    uint32_t grayscale;
    struct fb_bitfield red;
    struct fb_bitfield green;
    struct fb_bitfield blue;
    struct fb_bitfield transp;
    uint32_t nonstd;
    uint32_t activate;
    uint32_t height;
    uint32_t width;
    uint32_t accel_flags;
    uint32_t pixclock;
    uint32_t left_margin;
    uint32_t right_margin;
    uint32_t upper_margin;
    uint32_t lower_margin;
    uint32_t hsync_len;
    uint32_t vsync_len;
    uint32_t sync;
    uint32_t vmode;
    uint32_t rotate;
    uint32_t colorspace;
    uint32_t reserved[4];
};

/* Linux 3.10 32-bit MIPS input_event (exact 16 bytes) */
struct mips32_input_event {
    uint32_t tv_sec;
    uint32_t tv_usec;
    uint16_t type;
    uint16_t code;
    int32_t  value;
};

struct input_absinfo {
    int32_t value;
    int32_t minimum;
    int32_t maximum;
    int32_t fuzz;
    int32_t flat;
    int32_t resolution;
};

#define EV_SYN              0x00
#define EV_KEY              0x01
#define EV_ABS              0x03
#define SYN_REPORT          0
#define SYN_MT_REPORT       2
#define BTN_TOUCH           0x14a
#define ABS_X               0x00
#define ABS_Y               0x01
#define ABS_MT_SLOT         0x2f
#define ABS_MT_POSITION_X   0x35
#define ABS_MT_POSITION_Y   0x36
#define ABS_MT_TRACKING_ID  0x39

#define EVIOCGBIT(ev, len)  MIPS_IOR('E', 0x20 + (ev), (len))
#define EVIOCGABS(abs)      MIPS_IOR('E', 0x40 + (abs), sizeof(struct input_absinfo))

#define SCREEN_W 360
#define SCREEN_H 480
#define GAME_H   250

#define MAX_INPUT_FDS 12
#define MAX_SLOTS     8
#define KEY_QUEUE_LEN 128

/* --- Framebuffer state --- */
static int fb_fd = -1;
static uint8_t *fb_mem = NULL;
static size_t fb_size = 0;
static struct fb_var_screeninfo vinfo;
static struct fb_fix_screeninfo finfo;
static int fb_buffers = 1;
static size_t fb_buf_stride = 0;
static int xmap[SCREEN_W];
static int ymap[GAME_H];

/* --- Key queue for doomgeneric --- */
typedef struct {
    int pressed;
    unsigned char key;
} key_ev_t;

static key_ev_t key_q[KEY_QUEUE_LEN];
static int key_q_head = 0;
static int key_q_tail = 0;

static void push_key(int pressed, unsigned char key) {
    int next = (key_q_tail + 1) % KEY_QUEUE_LEN;
    if (next == key_q_head) return;
    key_q[key_q_tail].pressed = pressed;
    key_q[key_q_tail].key = key;
    key_q_tail = next;
}

/* --- Input device tracking --- */
typedef struct {
    int fd;
    int is_touch;
    int abs_x_min, abs_x_max;
    int abs_y_min, abs_y_max;
    int cur_slot;
    int mt_active[MAX_SLOTS];
    int mt_x[MAX_SLOTS];
    int mt_y[MAX_SLOTS];
    int st_active;
    int st_x, st_y;
    int saw_mt;
    int saw_type_a;
    int had_mt_report;
    int mt_a_count;
    int mt_a_has_xy;
    int mt_a_cur_x, mt_a_cur_y;
    int mt_a_x[MAX_SLOTS];
    int mt_a_y[MAX_SLOTS];
} input_dev_t;

static input_dev_t inputs[MAX_INPUT_FDS];
static int num_inputs = 0;

/* --- On-screen touch controls --- */
enum {
    ACT_UP = 0,
    ACT_DOWN,
    ACT_LEFT,
    ACT_RIGHT,
    ACT_FIRE,
    ACT_USE,
    ACT_STRAFE_L,
    ACT_STRAFE_R,
    ACT_OK,
    ACT_ESC,
    ACT_MAP,
    ACT_WEP,
    ACT_RUN,
    ACT_EXIT,
    ACT_COUNT
};

typedef struct {
    int x, y, w, h;
    const char *label;
    uint32_t bg_idle;
    uint32_t bg_active;
    uint32_t border;
    uint32_t fg;
    int act;
} btn_rect_t;

static const btn_rect_t hud_btns[] = {
    /* Top utility strip (y=256..288) */
    {   8, 256,  64, 32, "ESC",   0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_ESC },
    {  78, 256,  64, 32, "MAP",   0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_MAP },
    { 148, 256,  64, 32, "WEP",   0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_WEP },
    { 218, 256,  64, 32, "RUN",   0x151C28, 0x1B9DF7, 0x273549, 0xF2F5F9, ACT_RUN },
    { 288, 256,  64, 32, "EXIT",  0x2A141A, 0xEF4444, 0x5A232D, 0xFCA5A5, ACT_EXIT },

    /* Left D-Pad visual tiles (center 92, 384) */
    {  64, 298,  56, 56, "UP",    0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_UP },
    {  64, 414,  56, 56, "DN",    0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_DOWN },
    {   8, 356,  56, 56, "LT",    0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_LEFT },
    { 120, 356,  56, 56, "RT",    0x151C28, 0x19C9FB, 0x273549, 0xF2F5F9, ACT_RIGHT },

    /* Right action buttons */
    { 186, 298,  74, 88, "USE",   0x132638, 0x19C9FB, 0x1E4C6A, 0x19C9FB, ACT_USE },
    { 268, 298,  84, 88, "FIRE",  0x32161C, 0xEF4444, 0x7F222C, 0xFCA5A5, ACT_FIRE },
    { 186, 396,  54, 74, "ST L",  0x151C28, 0x1B9DF7, 0x273549, 0xCBD5E1, ACT_STRAFE_L },
    { 246, 396,  54, 74, "ST R",  0x151C28, 0x1B9DF7, 0x273549, 0xCBD5E1, ACT_STRAFE_R },
    { 306, 396,  46, 74, "OK",    0x142A24, 0x10B981, 0x235244, 0x6EE7B7, ACT_OK },
};
#define NUM_HUD_BTNS ((int)(sizeof(hud_btns) / sizeof(hud_btns[0])))

static int touch_state[ACT_COUNT];
static int hud_dirty = 2; /* draw to both front & back buffers initially */
static int run_toggle = 0;
static int cur_weapon = 2; /* start on pistol/shotgun cycle */
static uint32_t power_down_ms = 0;
static int power_held = 0;
static uint32_t exit_confirm_ms = 0;
static volatile int want_exit = 0;

/* --- Minimal 5x7 uppercase bitmap font --- */
typedef struct { char c; uint8_t rows[7]; } glyph_t;
static const glyph_t font5x7[] = {
    {'A', {0x0E,0x11,0x11,0x1F,0x11,0x11,0x11}},
    {'B', {0x1E,0x11,0x11,0x1E,0x11,0x11,0x1E}},
    {'C', {0x0E,0x11,0x10,0x10,0x10,0x11,0x0E}},
    {'D', {0x1E,0x11,0x11,0x11,0x11,0x11,0x1E}},
    {'E', {0x1F,0x10,0x10,0x1E,0x10,0x10,0x1F}},
    {'F', {0x1F,0x10,0x10,0x1E,0x10,0x10,0x10}},
    {'G', {0x0E,0x11,0x10,0x17,0x11,0x11,0x0F}},
    {'H', {0x11,0x11,0x11,0x1F,0x11,0x11,0x11}},
    {'I', {0x0E,0x04,0x04,0x04,0x04,0x04,0x0E}},
    {'K', {0x11,0x12,0x14,0x18,0x14,0x12,0x11}},
    {'L', {0x10,0x10,0x10,0x10,0x10,0x10,0x1F}},
    {'M', {0x11,0x1B,0x15,0x15,0x11,0x11,0x11}},
    {'N', {0x11,0x19,0x15,0x13,0x11,0x11,0x11}},
    {'O', {0x0E,0x11,0x11,0x11,0x11,0x11,0x0E}},
    {'P', {0x1E,0x11,0x11,0x1E,0x10,0x10,0x10}},
    {'R', {0x1E,0x11,0x11,0x1E,0x14,0x12,0x11}},
    {'S', {0x0F,0x10,0x10,0x0E,0x01,0x01,0x1E}},
    {'T', {0x1F,0x04,0x04,0x04,0x04,0x04,0x04}},
    {'U', {0x11,0x11,0x11,0x11,0x11,0x11,0x0E}},
    {'W', {0x11,0x11,0x11,0x15,0x15,0x1B,0x11}},
    {'X', {0x11,0x11,0x0A,0x04,0x0A,0x11,0x11}},
    {' ', {0x00,0x00,0x00,0x00,0x00,0x00,0x00}},
};

static inline uint32_t pack_rgb32(uint32_t rgb) {
    uint32_t r = (rgb >> 16) & 0xFF;
    uint32_t g = (rgb >> 8) & 0xFF;
    uint32_t b = rgb & 0xFF;
    return (r << vinfo.red.offset) | (g << vinfo.green.offset) | (b << vinfo.blue.offset) |
           (vinfo.transp.length ? (0xFFu << vinfo.transp.offset) : 0u);
}

static inline uint16_t pack_rgb16(uint32_t rgb) {
    uint32_t r = (rgb >> 16) & 0xFF;
    uint32_t g = (rgb >> 8) & 0xFF;
    uint32_t b = rgb & 0xFF;
    return (uint16_t)(((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3));
}

/*
 * Hardware framebuffer pixel mapping (verified from hiby_player 0x4709a0..0x4709ec):
 * Even though /dev/fb0 reports xres=360, yres=480, the physical Ingenic SLCD
 * DMA buffer is 480 pixels wide x 360 rows tall (rotated 90 deg CCW):
 *   pixel_index(x, y) = (359 - x) * 480 + y
 */
static inline void fb_put_px(uint8_t *base, int x, int y, uint32_t rgb) {
    if (x < 0 || x >= SCREEN_W || y < 0 || y >= SCREEN_H) return;
    size_t idx = (size_t)(SCREEN_W - 1 - x) * SCREEN_H + (size_t)y;
    if (vinfo.bits_per_pixel == 32) {
        ((uint32_t *)base)[idx] = pack_rgb32(rgb);
    } else if (vinfo.bits_per_pixel == 16) {
        ((uint16_t *)base)[idx] = pack_rgb16(rgb);
    }
}

static void fb_fill_rect(uint8_t *base, int x, int y, int w, int h, uint32_t rgb) {
    int x1 = x + w, y1 = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x1 > SCREEN_W) x1 = SCREEN_W;
    if (y1 > SCREEN_H) y1 = SCREEN_H;
    if (vinfo.bits_per_pixel == 32) {
        uint32_t px = pack_rgb32(rgb);
        uint32_t *fb32 = (uint32_t *)base;
        for (int xx = x; xx < x1; xx++) {
            uint32_t *hw_row = fb32 + (size_t)(SCREEN_W - 1 - xx) * SCREEN_H;
            for (int yy = y; yy < y1; yy++) hw_row[yy] = px;
        }
    } else if (vinfo.bits_per_pixel == 16) {
        uint16_t px = pack_rgb16(rgb);
        uint16_t *fb16 = (uint16_t *)base;
        for (int xx = x; xx < x1; xx++) {
            uint16_t *hw_row = fb16 + (size_t)(SCREEN_W - 1 - xx) * SCREEN_H;
            for (int yy = y; yy < y1; yy++) hw_row[yy] = px;
        }
    }
}

static void fb_draw_rect_border(uint8_t *base, int x, int y, int w, int h, uint32_t fill, uint32_t border) {
    fb_fill_rect(base, x + 1, y + 1, w - 2, h - 2, fill);
    fb_fill_rect(base, x, y, w, 1, border);
    fb_fill_rect(base, x, y + h - 1, w, 1, border);
    fb_fill_rect(base, x, y, 1, h, border);
    fb_fill_rect(base, x + w - 1, y, 1, h, border);
}

static void fb_draw_text_centered(uint8_t *base, int rx, int ry, int rw, int rh,
                                  const char *txt, int scale, uint32_t rgb) {
    int len = (int)strlen(txt);
    int tw = len * (6 * scale) - scale;
    int th = 7 * scale;
    int x0 = rx + (rw - tw) / 2;
    int y0 = ry + (rh - th) / 2;
    for (int i = 0; i < len; i++) {
        const uint8_t *rows = NULL;
        for (size_t g = 0; g < sizeof(font5x7) / sizeof(font5x7[0]); g++) {
            if (font5x7[g].c == txt[i]) { rows = font5x7[g].rows; break; }
        }
        if (rows) {
            for (int r = 0; r < 7; r++) {
                for (int c = 0; c < 5; c++) {
                    if (rows[r] & (1 << (4 - c))) {
                        fb_fill_rect(base, x0 + i * 6 * scale + c * scale, y0 + r * scale, scale, scale, rgb);
                    }
                }
            }
        }
    }
}

static void draw_hud(uint8_t *base) {
    /* Dark obsidian deck below viewport */
    fb_fill_rect(base, 0, GAME_H, SCREEN_W, SCREEN_H - GAME_H, 0x0B0E14);
    /* Unified cyan hardware volume bar along top edge of deck (y=250..252) */
    int vol_w = (AP80_AudioGetVolume() * SCREEN_W) / 100;
    fb_fill_rect(base, 0, GAME_H, SCREEN_W, 3, 0x162030);
    if (vol_w > 0) fb_fill_rect(base, 0, GAME_H, vol_w, 3, 0x19C9FB);
    /* D-Pad center cap */
    fb_draw_rect_border(base, 64, 356, 56, 56, 0x101622, 0x1E2C40);

    for (int i = 0; i < NUM_HUD_BTNS; i++) {
        const btn_rect_t *b = &hud_btns[i];
        int active = touch_state[b->act] || (b->act == ACT_RUN && run_toggle);
        uint32_t bg = active ? b->bg_active : b->bg_idle;
        uint32_t fg = active ? 0x09101A : b->fg;
        uint32_t brd = active ? 0xFFFFFF : b->border;
        fb_draw_rect_border(base, b->x, b->y, b->w, b->h, bg, brd);
        int sc = (b->h >= 50 && strlen(b->label) <= 4) ? 2 : 1;
        if (b->w < 56 && strlen(b->label) > 2) sc = 1;
        fb_draw_text_centered(base, b->x, b->y, b->w, b->h, b->label, sc, fg);
    }
}

static void cleanup_and_exit(int code) {
    I_ShutdownSound();
    if (fb_mem && fb_mem != MAP_FAILED) {
        memset(fb_mem, 0, fb_size);
        munmap(fb_mem, fb_size);
        fb_mem = NULL;
    }
    if (fb_fd >= 0) {
        close(fb_fd);
        fb_fd = -1;
    }
    for (int i = 0; i < num_inputs; i++) {
        if (inputs[i].fd >= 0) close(inputs[i].fd);
    }
    _exit(code);
}

static void on_signal(int sig) {
    (void)sig;
    want_exit = 1;
}

static void open_inputs(void) {
    char path[64];
    for (int i = 0; i < MAX_INPUT_FDS; i++) {
        snprintf(path, sizeof(path), "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK);
        if (fd < 0) continue;

        input_dev_t *d = &inputs[num_inputs++];
        memset(d, 0, sizeof(*d));
        d->fd = fd;
        d->abs_x_min = 0; d->abs_x_max = SCREEN_W - 1;
        d->abs_y_min = 0; d->abs_y_max = SCREEN_H - 1;

        unsigned long evbits[2] = {0, 0};
        if (ioctl(fd, EVIOCGBIT(0, sizeof(evbits)), evbits) >= 0) {
            if (evbits[0] & (1UL << EV_ABS)) {
                struct input_absinfo ai;
                if (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &ai) >= 0 && ai.maximum > ai.minimum) {
                    d->is_touch = 1;
                    d->abs_x_min = ai.minimum;
                    d->abs_x_max = ai.maximum;
                    if (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &ai) >= 0 && ai.maximum > ai.minimum) {
                        d->abs_y_min = ai.minimum;
                        d->abs_y_max = ai.maximum;
                    }
                } else if (ioctl(fd, EVIOCGABS(ABS_X), &ai) >= 0 && ai.maximum > ai.minimum) {
                    d->is_touch = 1;
                    d->abs_x_min = ai.minimum;
                    d->abs_x_max = ai.maximum;
                    if (ioctl(fd, EVIOCGABS(ABS_Y), &ai) >= 0 && ai.maximum > ai.minimum) {
                        d->abs_y_min = ai.minimum;
                        d->abs_y_max = ai.maximum;
                    }
                }
            }
        }
    }
}

static void cycle_weapon(int dir) {
    cur_weapon += dir;
    if (cur_weapon > 7) cur_weapon = 1;
    if (cur_weapon < 1) cur_weapon = 7;
    unsigned char k = (unsigned char)('0' + cur_weapon);
    push_key(1, k);
    push_key(0, k);
}

static void apply_touch_actions(void) {
    int next[ACT_COUNT];
    memset(next, 0, sizeof(next));

    for (int i = 0; i < num_inputs; i++) {
        input_dev_t *d = &inputs[i];
        if (!d->is_touch) continue;

        int pts_x[MAX_SLOTS], pts_y[MAX_SLOTS], npts = 0;
        if (d->saw_mt) {
            for (int s = 0; s < MAX_SLOTS; s++) {
                if (d->mt_active[s]) {
                    pts_x[npts] = d->mt_x[s];
                    pts_y[npts] = d->mt_y[s];
                    npts++;
                }
            }
        } else if (d->st_active) {
            pts_x[0] = d->st_x;
            pts_y[0] = d->st_y;
            npts = 1;
        }

        for (int p = 0; p < npts; p++) {
            int sx = (pts_x[p] - d->abs_x_min) * SCREEN_W / (d->abs_x_max - d->abs_x_min + 1);
            int sy = (pts_y[p] - d->abs_y_min) * SCREEN_H / (d->abs_y_max - d->abs_y_min + 1);
            if (sx < 0) sx = 0;
            if (sx >= SCREEN_W) sx = SCREEN_W - 1;
            if (sy < 0) sy = 0;
            if (sy >= SCREEN_H) sy = SCREEN_H - 1;

            /* Smooth virtual D-pad zone (x=4..180, y=294..474, center 92,384) */
            if (sx >= 4 && sx <= 180 && sy >= 294 && sy <= 474) {
                int dx = sx - 92;
                int dy = sy - 384;
                if (dy < -20) next[ACT_UP] = 1;
                if (dy >  20) next[ACT_DOWN] = 1;
                if (dx < -20) next[ACT_LEFT] = 1;
                if (dx >  20) next[ACT_RIGHT] = 1;
                continue;
            }

            /* Check remaining HUD buttons */
            for (int b = 0; b < NUM_HUD_BTNS; b++) {
                const btn_rect_t *r = &hud_btns[b];
                if (r->act <= ACT_RIGHT) continue;
                if (sx >= r->x && sx < r->x + r->w && sy >= r->y && sy < r->y + r->h) {
                    next[r->act] = 1;
                    break;
                }
            }

            /* Tapping directly on the Doom viewport triggers OK/ENTER (handy on title screen!) */
            if (sy < GAME_H) {
                next[ACT_OK] = 1;
            }
        }
    }

    static const unsigned char act_key[ACT_COUNT] = {
        KEY_UPARROW, KEY_DOWNARROW, KEY_LEFTARROW, KEY_RIGHTARROW,
        KEY_FIRE, KEY_USE, KEY_STRAFE_L, KEY_STRAFE_R,
        KEY_ENTER, KEY_ESCAPE, KEY_TAB, 0, 0, 0
    };

    for (int a = 0; a < ACT_COUNT; a++) {
        if (next[a] == touch_state[a]) continue;
        touch_state[a] = next[a];
        hud_dirty = 2;

        if (a == ACT_WEP) {
            if (next[a]) cycle_weapon(1);
        } else if (a == ACT_RUN) {
            if (next[a]) {
                run_toggle = !run_toggle;
                push_key(run_toggle, KEY_RSHIFT);
            }
        } else if (a == ACT_EXIT) {
            if (next[a]) {
                uint32_t now = DG_GetTicksMs();
                if (exit_confirm_ms && (now - exit_confirm_ms) < 2000) {
                    want_exit = 1;
                } else {
                    exit_confirm_ms = now;
                    /* Also cleanly trigger exit immediately on single tap for responsiveness */
                    want_exit = 1;
                }
            }
        } else if (act_key[a]) {
            push_key(next[a], act_key[a]);
        }
    }
}

static void poll_inputs(void) {
    struct mips32_input_event ev;
    int touch_changed = 0;
    int vol_delta = 0;

    for (int i = 0; i < num_inputs; i++) {
        input_dev_t *d = &inputs[i];
        while (read(d->fd, &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
            if (d->is_touch) {
                if (ev.type == EV_ABS) {
                    switch (ev.code) {
                        case ABS_MT_SLOT:
                            if (ev.value >= 0 && ev.value < MAX_SLOTS) d->cur_slot = ev.value;
                            d->saw_mt = 1;
                            break;
                        case ABS_MT_TRACKING_ID:
                            d->saw_mt = 1;
                            d->mt_active[d->cur_slot] = (ev.value >= 0);
                            touch_changed = 1;
                            break;
                        case ABS_MT_POSITION_X:
                            d->saw_mt = 1;
                            d->mt_a_cur_x = ev.value;
                            d->mt_a_has_xy = 1;
                            if (!d->saw_type_a) {
                                d->mt_active[d->cur_slot] = 1;
                                d->mt_x[d->cur_slot] = ev.value;
                            }
                            touch_changed = 1;
                            break;
                        case ABS_MT_POSITION_Y:
                            d->saw_mt = 1;
                            d->mt_a_cur_y = ev.value;
                            d->mt_a_has_xy = 1;
                            if (!d->saw_type_a) {
                                d->mt_active[d->cur_slot] = 1;
                                d->mt_y[d->cur_slot] = ev.value;
                            }
                            touch_changed = 1;
                            break;
                        case ABS_X:
                            d->st_x = ev.value;
                            touch_changed = 1;
                            break;
                        case ABS_Y:
                            d->st_y = ev.value;
                            touch_changed = 1;
                            break;
                    }
                } else if (ev.type == EV_KEY && ev.code == BTN_TOUCH) {
                    d->st_active = (ev.value != 0);
                    if (!d->st_active) {
                        for (int s = 0; s < MAX_SLOTS; s++) d->mt_active[s] = 0;
                        d->mt_a_count = 0;
                        d->mt_a_has_xy = 0;
                    }
                    touch_changed = 1;
                } else if (ev.type == EV_SYN && ev.code == SYN_MT_REPORT) {
                    d->saw_mt = 1;
                    d->saw_type_a = 1;
                    d->had_mt_report = 1;
                    if (d->mt_a_has_xy && d->mt_a_count < MAX_SLOTS) {
                        d->mt_a_x[d->mt_a_count] = d->mt_a_cur_x;
                        d->mt_a_y[d->mt_a_count] = d->mt_a_cur_y;
                        d->mt_a_count++;
                    }
                    d->mt_a_has_xy = 0;
                    touch_changed = 1;
                } else if (ev.type == EV_SYN && ev.code == SYN_REPORT) {
                    if (d->saw_type_a && d->had_mt_report) {
                        for (int s = 0; s < MAX_SLOTS; s++) {
                            if (s < d->mt_a_count) {
                                d->mt_active[s] = 1;
                                d->mt_x[s] = d->mt_a_x[s];
                                d->mt_y[s] = d->mt_a_y[s];
                            } else {
                                d->mt_active[s] = 0;
                            }
                        }
                        d->mt_a_count = 0;
                        d->mt_a_has_xy = 0;
                        d->had_mt_report = 0;
                    }
                    if (touch_changed) {
                        apply_touch_actions();
                        touch_changed = 0;
                    }
                }
            } else if (ev.type == EV_KEY) {
                int down = (ev.value != 0);
                if (ev.value == 2) continue; /* ignore key auto-repeat */
                switch (ev.code) {
                    case 164: /* KEY_PLAYPAUSE */
                    case 200: /* KEY_PLAYCD */
                    case 201: /* KEY_PAUSECD */
                        push_key(down, KEY_FIRE);
                        break;
                    case 163: /* KEY_NEXTSONG */
                    case 106: /* KEY_RIGHT */
                        push_key(down, KEY_USE);
                        break;
                    case 165: /* KEY_PREVIOUSSONG */
                    case 105: /* KEY_LEFT */
                        if (down) cycle_weapon(1);
                        break;
                    case 115: /* KEY_VOLUMEUP (wheel CW) */
                        if (down) vol_delta += 4;
                        break;
                    case 114: /* KEY_VOLUMEDOWN (wheel CCW) */
                        if (down) vol_delta -= 4;
                        break;
                    case 116: /* KEY_POWER */
                    case 172: /* KEY_HOMEPAGE */
                        if (down) {
                            power_held = 1;
                            power_down_ms = DG_GetTicksMs();
                            push_key(1, KEY_ESCAPE);
                        } else {
                            power_held = 0;
                            push_key(0, KEY_ESCAPE);
                        }
                        break;
                    default:
                        break;
                }
            }
        }
    }

    if (touch_changed) {
        apply_touch_actions();
    }
    if (vol_delta != 0) {
        AP80_AudioAdjustVolume(vol_delta);
    }
    if (power_held && (DG_GetTicksMs() - power_down_ms) >= 1500) {
        want_exit = 1;
    }
    if (want_exit) {
        cleanup_and_exit(0);
    }
}

void DG_Init(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    setvbuf(stderr, NULL, _IONBF, 0);
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    fb_fd = open("/dev/fb0", O_RDWR);
    if (fb_fd < 0) {
        perror("open /dev/fb0");
        _exit(1);
    }
    if (ioctl(fb_fd, FBIOGET_FSCREENINFO, &finfo) < 0 ||
        ioctl(fb_fd, FBIOGET_VSCREENINFO, &vinfo) < 0) {
        perror("fb ioctl");
        _exit(1);
    }

    fb_size = finfo.smem_len;
    fb_mem = mmap(NULL, fb_size, PROT_READ | PROT_WRITE, MAP_SHARED, fb_fd, 0);
    if (fb_mem == MAP_FAILED) {
        perror("mmap /dev/fb0");
        _exit(1);
    }

    /* Match hiby_player's exact jz-fb buffer layout (0x470d28..0x470abc) */
    size_t frame_bytes = (size_t)finfo.line_length * (size_t)vinfo.yres;
    fb_buffers = (frame_bytes > 0 && fb_size >= frame_bytes) ? (int)(fb_size / frame_bytes) : 1;
    if (fb_buffers < 1) fb_buffers = 1;
    fb_buf_stride = (fb_size / (size_t)fb_buffers) & ~3u;

    for (int x = 0; x < SCREEN_W; x++) xmap[x] = (x * DOOMGENERIC_RESX) / SCREEN_W;
    for (int y = 0; y < GAME_H; y++)   ymap[y] = (y * DOOMGENERIC_RESY) / GAME_H;

    int wake = 0;
    ioctl(fb_fd, JZFB_SET_SLEEP, &wake);

    memset(fb_mem, 0, fb_size);
    for (int b = 0; b < fb_buffers; b++) {
        draw_hud(fb_mem + (size_t)b * fb_buf_stride);
    }
    ioctl(fb_fd, JZFB_START_DMA, 0);
    hud_dirty = 0;

    open_inputs();
    printf("AP80_DOOM: fb=%ux%u bpp=%u stride=%u rgb=%u/%u/%u bufs=%d buf_stride=%u inputs=%d\n",
           vinfo.xres, vinfo.yres, vinfo.bits_per_pixel, finfo.line_length,
           vinfo.red.offset, vinfo.green.offset, vinfo.blue.offset,
           fb_buffers, (unsigned)fb_buf_stride, num_inputs);
}

void DG_DrawFrame(void) {
    poll_inputs();
    if (!fb_mem || !DG_ScreenBuffer) return;

    int buf_idx = 0;
    if (fb_buffers > 1) {
        if (ioctl(fb_fd, JZFB_GET_FREE_BUF, &buf_idx) < 0 || buf_idx < 0 || buf_idx >= fb_buffers) {
            buf_idx = 0;
        }
    }
    uint8_t *base = fb_mem + (size_t)buf_idx * fb_buf_stride;

    /* Scale 320x200 DG_ScreenBuffer -> 360x250 top viewport in 480x360 HW layout:
     * hw_row = (359 - x), column = y -> sequential writes along y = 0..GAME_H-1! */
    if (vinfo.bits_per_pixel == 32) {
        int fast_bgra = (vinfo.red.offset == 16 && vinfo.green.offset == 8 && vinfo.blue.offset == 0);
        const uint32_t *src = (const uint32_t *)DG_ScreenBuffer;
        uint32_t *fb32 = (uint32_t *)base;
        if (fast_bgra) {
            for (int x = 0; x < SCREEN_W; x++) {
                uint32_t *dst = fb32 + (size_t)(SCREEN_W - 1 - x) * SCREEN_H;
                int sx = xmap[x];
                for (int y = 0; y < GAME_H; y++) {
                    dst[y] = src[ymap[y] * DOOMGENERIC_RESX + sx] | 0xFF000000u;
                }
            }
        } else {
            for (int x = 0; x < SCREEN_W; x++) {
                uint32_t *dst = fb32 + (size_t)(SCREEN_W - 1 - x) * SCREEN_H;
                int sx = xmap[x];
                for (int y = 0; y < GAME_H; y++) {
                    dst[y] = pack_rgb32(src[ymap[y] * DOOMGENERIC_RESX + sx]);
                }
            }
        }
    } else if (vinfo.bits_per_pixel == 16) {
        const uint32_t *src = (const uint32_t *)DG_ScreenBuffer;
        uint16_t *fb16 = (uint16_t *)base;
        for (int x = 0; x < SCREEN_W; x++) {
            uint16_t *dst = fb16 + (size_t)(SCREEN_W - 1 - x) * SCREEN_H;
            int sx = xmap[x];
            for (int y = 0; y < GAME_H; y++) {
                dst[y] = pack_rgb16(src[ymap[y] * DOOMGENERIC_RESX + sx]);
            }
        }
    }

    /* Always keep HUD fresh on the active SLCD buffer */
    draw_hud(base);

    /* Trigger Ingenic SLCD DMA refresh to push buffer to physical display */
    if (ioctl(fb_fd, JZFB_START_DMA, 0) < 0) {
        ioctl(fb_fd, FBIOPAN_DISPLAY, &vinfo);
    }
}

void DG_SleepMs(uint32_t ms) {
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (long)(ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

uint32_t DG_GetTicksMs(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)((uint64_t)ts.tv_sec * 1000ULL + (uint64_t)ts.tv_nsec / 1000000ULL);
}

int DG_GetKey(int *pressed, unsigned char *key) {
    poll_inputs();
    if (key_q_head == key_q_tail) return 0;
    *pressed = key_q[key_q_head].pressed;
    *key = key_q[key_q_head].key;
    key_q_head = (key_q_head + 1) % KEY_QUEUE_LEN;
    return 1;
}

void DG_SetWindowTitle(const char *title) {
    (void)title;
}

int main(int argc, char **argv) {
    doomgeneric_Create(argc, argv);
    while (!want_exit) {
        doomgeneric_Tick();
    }
    cleanup_and_exit(0);
    return 0;
}

/* Minimal 64-bit integer division helpers for standalone static MIPS32 musl link */
uint64_t __udivmoddi4(uint64_t n, uint64_t d, uint64_t *rem) {
    uint64_t q = 0, r = 0;
    for (int i = 63; i >= 0; i--) {
        r = (r << 1) | ((n >> i) & 1ULL);
        if (r >= d) {
            r -= d;
            q |= (1ULL << i);
        }
    }
    if (rem) *rem = r;
    return q;
}

uint64_t __udivdi3(uint64_t n, uint64_t d) { return __udivmoddi4(n, d, NULL); }
uint64_t __umoddi3(uint64_t n, uint64_t d) { uint64_t r = 0; __udivmoddi4(n, d, &r); return r; }

int64_t __divdi3(int64_t n, int64_t d) {
    int neg = ((n < 0) ^ (d < 0));
    uint64_t un = (n < 0) ? (uint64_t)(-(n + 1)) + 1ULL : (uint64_t)n;
    uint64_t ud = (d < 0) ? (uint64_t)(-(d + 1)) + 1ULL : (uint64_t)d;
    uint64_t q = __udivmoddi4(un, ud, NULL);
    return neg ? -(int64_t)q : (int64_t)q;
}

int64_t __moddi3(int64_t n, int64_t d) {
    int neg = (n < 0);
    uint64_t un = (n < 0) ? (uint64_t)(-(n + 1)) + 1ULL : (uint64_t)n;
    uint64_t ud = (d < 0) ? (uint64_t)(-(d + 1)) + 1ULL : (uint64_t)d;
    uint64_t r = 0;
    __udivmoddi4(un, ud, &r);
    return neg ? -(int64_t)r : (int64_t)r;
}

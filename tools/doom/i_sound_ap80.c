/*
 * i_sound_ap80.c — Native Hidizs AP80 Pro-X audio backend for doomgeneric.
 *
 * Drives the dual-ESS ES9219C headphone DAC (ALSA card 0, hw:0,0, S16_LE
 * stereo 44100 Hz) using stock /usr/bin/amixer + /usr/bin/aplay with:
 *   - Automatic 3.5mm headset / 2.5mm balanced jack routing (Output Port Switch)
 *   - Hardware ES9219C volume control mapped to the AP80 physical volume wheel
 *     using the stock ot_devices.json MDB attenuation curve
 *   - 16-channel stereo DMX sound-effects mixer (11025/22050 -> 44100 Hz linear)
 *   - Built-in 16-voice polyphonic DMX MUS synthesizer (FM/subtractive guitars,
 *     bass, pads, brass + channel 15 drums) for classic DOOM music straight
 *     out of DOOM1.WAD / DOOM.WAD / DOOM2.WAD
 */

#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#include "config.h"
#include "doomfeatures.h"
#include "doomtype.h"
#include "i_sound.h"
#include "m_argv.h"
#include "m_config.h"
#include "w_wad.h"
#include "z_zone.h"

#define AP80_SAMPLE_RATE  44100
#define AP80_MIX_FRAMES   512       /* ~11.6 ms per write */
#define AP80_SFX_CHANS    16
#define AP80_MUS_VOICES   16
#define AP80_MUS_TICK_HZ  140
#define AP80_SAMPLES_PER_TICK (AP80_SAMPLE_RATE / AP80_MUS_TICK_HZ) /* exact: 315 */

/* --- Globals expected by doomgeneric (m_config.c / s_sound.c / d_main.c) --- */
int snd_samplerate = AP80_SAMPLE_RATE;
int snd_cachesize = 64 * 1024 * 1024;
int snd_maxslicetime_ms = 28;
char *snd_musiccmd = "";
int snd_musicdevice = SNDDEVICE_SB;
int snd_sfxdevice = SNDDEVICE_SB;

static int snd_sbport = 0;
static int snd_sbirq = 0;
static int snd_sbdma = 0;
static int snd_mport = 0;
static boolean g_use_sfx_prefix = true;

/* Stock /usr/resource/ot_devices.json MDB hardware attenuation table (0=mute..100=max) */
static const uint8_t es9218_mdb_table[101] = {
    255,
    188, 178, 168, 158, 154, 150, 146, 142, 138, 136,
    134, 132, 130, 128, 126, 124, 122, 120, 118, 116,
    114, 112, 110, 108, 106, 104, 102, 100,  98,  96,
     94,  92,  90,  88,  86,  84,  82,  80,  78,  76,
     74,  72,  70,  68,  67,  66,  65,  64,  63,  62,
     61,  60,  59,  58,  57,  56,  55,  54,  53,  52,
     51,  50,  49,  48,  47,  46,  45,  44,  43,  42,
     41,  40,  39,  38,  37,  36,  35,  34,  33,  32,
     31,  30,  29,  28,  27,  26,  25,  24,  23,  22,
     21,  20,  19,  18,  17,  16,  15,  14,  13,  12
};

/* 256-entry signed 15-bit sine table (-32767..32767) */
static const int16_t sin_tab[256] = {
        0,   804,  1608,  2410,  3212,  4011,  4808,  5602,
     6393,  7179,  7962,  8739,  9512, 10278, 11039, 11793,
    12539, 13279, 14010, 14732, 15446, 16151, 16846, 17530,
    18204, 18868, 19519, 20159, 20787, 21403, 22005, 22594,
    23170, 23731, 24279, 24811, 25329, 25832, 26319, 26790,
    27245, 27683, 28105, 28510, 28898, 29268, 29621, 29956,
    30273, 30571, 30852, 31113, 31356, 31580, 31785, 31971,
    32137, 32285, 32412, 32521, 32609, 32678, 32728, 32757,
    32767, 32757, 32728, 32678, 32609, 32521, 32412, 32285,
    32137, 31971, 31785, 31580, 31356, 31113, 30852, 30571,
    30273, 29956, 29621, 29268, 28898, 28510, 28105, 27683,
    27245, 26790, 26319, 25832, 25329, 24811, 24279, 23731,
    23170, 22594, 22005, 21403, 20787, 20159, 19519, 18868,
    18204, 17530, 16846, 16151, 15446, 14732, 14010, 13279,
    12539, 11793, 11039, 10278,  9512,  8739,  7962,  7179,
     6393,  5602,  4808,  4011,  3212,  2410,  1608,   804,
        0,  -804, -1608, -2410, -3212, -4011, -4808, -5602,
    -6393, -7179, -7962, -8739, -9512,-10278,-11039,-11793,
   -12539,-13279,-14010,-14732,-15446,-16151,-16846,-17530,
   -18204,-18868,-19519,-20159,-20787,-21403,-22005,-22594,
   -23170,-23731,-24279,-24811,-25329,-25832,-26319,-26790,
   -27245,-27683,-28105,-28510,-28898,-29268,-29621,-29956,
   -30273,-30571,-30852,-31113,-31356,-31580,-31785,-31971,
   -32137,-32285,-32412,-32521,-32609,-32678,-32728,-32757,
   -32767,-32757,-32728,-32678,-32609,-32521,-32412,-32285,
   -32137,-31971,-31785,-31580,-31356,-31113,-30852,-30571,
   -30273,-29956,-29621,-29268,-28898,-28510,-28105,-27683,
   -27245,-26790,-26319,-25832,-25329,-24811,-24279,-23731,
   -23170,-22594,-22005,-21403,-20787,-20159,-19519,-18868,
   -18204,-17530,-16846,-16151,-15446,-14732,-14010,-13279,
   -12539,-11793,-11039,-10278, -9512, -8739, -7962, -7179,
    -6393, -5602, -4808, -4011, -3212, -2410, -1608,  -804
};

/*
 * Phase increment per sample at 44100 Hz for MIDI notes 0..127
 * in 8.24 fixed-point (256-entry wavetable -> 2^32 == 1 full cycle):
 *   step(n) = round(440 * 2^((n - 69) / 12) * 2^32 / 44100)
 */
static const uint32_t midi_phase_step[128] = {
       796265,    843613,    893776,    946922,   1003229,   1062883,   1126085,   1193045,
      1263986,   1339146,   1418775,   1503139,   1592530,   1687226,   1787553,   1893845,
      2006458,   2125767,   2252170,   2386090,   2527973,   2678292,   2837550,   3006278,
      3185060,   3374452,   3575105,   3787690,   4012915,   4251533,   4504340,   4772180,
      5055946,   5356585,   5675101,   6012556,   6370120,   6748904,   7150211,   7575380,
      8025831,   8503067,   9008680,   9544359,  10111891,  10713169,  11350202,  12025113,
     12740240,  13497808,  14300422,  15150760,  16051662,  17006133,  18017360,  19088719,
     20223783,  21426339,  22700404,  24050226,  25480481,  26995615,  28600844,  30301520,
     32103324,  34012266,  36034720,  38177438,  40447566,  42852677,  45400807,  48100451,
     50960962,  53991231,  57201687,  60603040,  64206648,  68024533,  72069440,  76354875,
     80895131,  85705355,  90801615,  96200902, 101921923, 107982461, 114403375, 121206081,
    128413296, 136049066, 144138881, 152709750, 161790262, 171410709, 181603229, 192401805,
    203843846, 215964923, 228806749, 242412161, 256826593, 272098132, 288277761, 305419501,
    323580525, 342821419, 363206459, 384803610, 407687693, 431929845, 457613499, 484824323,
    513653185, 544196264, 576555523, 610839001, 647161050, 685642837, 726412918, 769607219,
    815375386, 863859691, 915226997, 969648646,1027306370,1088392528,1153111045,1221678002
};

/* --- Hardware ALSA mixer state --- */
static int g_hw_vol_pct = 38; /* safe, clear starting headphone volume (0..100) */
static int g_hw_inited = 0;

static void run_amixer_cset(const char *ctrl_spec, const char *val) {
    pid_t pid = fork();
    if (pid == 0) {
        int devnull = open("/dev/null", O_WRONLY);
        if (devnull >= 0) {
            dup2(devnull, STDOUT_FILENO);
            dup2(devnull, STDERR_FILENO);
            close(devnull);
        }
        char *const argv[] = {
            "/usr/bin/amixer", "-c", "0", "-q", "cset",
            (char *)ctrl_spec, (char *)val, NULL
        };
        execv("/usr/bin/amixer", argv);
        _exit(127);
    } else if (pid > 0) {
        int st = 0;
        waitpid(pid, &st, 0);
    }
}

static int read_sysfs_int(const char *path) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return 0;
    char buf[16];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) return 0;
    buf[n] = '\0';
    return atoi(buf);
}

static void apply_hw_volume(int pct) {
    if (pct < 0) pct = 0;
    if (pct > 100) pct = 100;
    g_hw_vol_pct = pct;
    char vbuf[16];
    snprintf(vbuf, sizeof(vbuf), "%u", (unsigned)es9218_mdb_table[pct]);
    run_amixer_cset("name='Left Playback Volume'", vbuf);
    run_amixer_cset("name='Right Playback Volume'", vbuf);
}

static void ap80_audio_hw_init(void) {
    if (g_hw_inited) return;
    /* Route to 2.5mm balanced if detected, otherwise 3.5mm main headphone jack */
    int bal = read_sysfs_int("/sys/class/switch/balance/state");
    run_amixer_cset("name='isDSD'", "0");
    run_amixer_cset("name='DOP_EN'", "0");
    run_amixer_cset("name='Output Port Switch'", bal > 0 ? "3" : "2");
    apply_hw_volume(g_hw_vol_pct);
    run_amixer_cset("name='Hardware Mute'", "0");
    g_hw_inited = 1;
}

static void ap80_audio_hw_shutdown(void) {
    if (!g_hw_inited) return;
    run_amixer_cset("name='Hardware Mute'", "1");
    g_hw_inited = 0;
}

void AP80_AudioAdjustVolume(int delta) {
    int next = g_hw_vol_pct + delta;
    if (next < 0) next = 0;
    if (next > 100) next = 100;
    if (next == g_hw_vol_pct) return;
    apply_hw_volume(next);
}

int AP80_AudioGetVolume(void) {
    return g_hw_vol_pct;
}

/* --- SFX channels --- */
typedef struct {
    int active;
    const uint8_t *samples;
    uint32_t length;
    uint32_t pos_fp;      /* 16.16 fixed point */
    uint32_t step_fp;     /* 16.16 fixed point */
    int left_vol;         /* 0..256 */
    int right_vol;        /* 0..256 */
} sfx_chan_t;

static sfx_chan_t g_sfx[AP80_SFX_CHANS];

/* --- MUS synthesizer state --- */
typedef struct {
    uint8_t *data;
    int len;
    int score_start;
    int score_end;
} mus_song_t;

typedef struct {
    uint8_t program;
    uint8_t volume;
    uint8_t pan;
    uint8_t last_note_vol;
    int16_t pitch_bend;   /* -128..127 (0 = center) */
} mus_chan_t;

enum {
    VOICE_OFF = 0,
    VOICE_ATTACK,
    VOICE_DECAY,
    VOICE_RELEASE
};

typedef struct {
    int state;
    int mus_ch;
    int note;
    int is_drum;
    uint8_t program;
    uint32_t phase;
    uint32_t phase2;
    uint32_t base_step;
    uint32_t step;
    int32_t env;          /* 0..32767 */
    int32_t sustain;      /* 0..32767 */
    int32_t attack_rate;
    int32_t decay_rate;
    int32_t release_rate;
    int32_t vel;          /* 0..127 */
    uint32_t age;
    uint32_t drum_cnt;
    uint32_t lfsr;
} mus_voice_t;

static mus_song_t *g_cur_song = NULL;
static int g_mus_playing = 0;
static int g_mus_paused = 0;
static int g_mus_looping = 0;
static int g_mus_pos = 0;
static int g_mus_delay_ticks = 0;
static int g_mus_sample_accum = 0;
static int g_mus_master_vol = 64; /* 0..127 */
static uint32_t g_voice_age_seq = 1;
static mus_chan_t g_mus_ch[16];
static mus_voice_t g_voices[AP80_MUS_VOICES];

/* --- Audio thread & aplay child process --- */
static pthread_mutex_t g_audio_mtx = PTHREAD_MUTEX_INITIALIZER;
static pthread_t g_audio_thr;
static int g_audio_running = 0;
static int g_aplay_fd = -1;
static pid_t g_aplay_pid = -1;

static void reset_mus_state(void) {
    memset(g_voices, 0, sizeof(g_voices));
    for (int i = 0; i < 16; i++) {
        g_mus_ch[i].program = 0;
        g_mus_ch[i].volume = 100;
        g_mus_ch[i].pan = 64;
        g_mus_ch[i].last_note_vol = 100;
        g_mus_ch[i].pitch_bend = 0;
    }
    g_mus_delay_ticks = 0;
    g_mus_sample_accum = 0;
}

static inline uint32_t apply_pitch_bend(uint32_t base, int16_t bend) {
    if (bend == 0) return base;
    /* +/- 2 semitones ~= +/- 12.2% -> scale by (1024 + bend) / 1024 */
    int64_t scaled = ((int64_t)base * (1024 + bend)) >> 10;
    return scaled > 0 ? (uint32_t)scaled : base;
}

static void mus_note_off(int ch, int note) {
    for (int i = 0; i < AP80_MUS_VOICES; i++) {
        if (g_voices[i].state != VOICE_OFF && !g_voices[i].is_drum &&
            g_voices[i].mus_ch == ch && g_voices[i].note == note) {
            g_voices[i].state = VOICE_RELEASE;
        }
    }
}

static void mus_note_on(int ch, int note, int vel) {
    if (note < 0 || note > 127) return;
    /* Pick a free voice, or steal releasing / oldest voice */
    int pick = -1;
    uint32_t best_age = 0xFFFFFFFFu;
    for (int i = 0; i < AP80_MUS_VOICES; i++) {
        if (g_voices[i].state == VOICE_OFF) { pick = i; break; }
    }
    if (pick < 0) {
        for (int i = 0; i < AP80_MUS_VOICES; i++) {
            if (g_voices[i].state == VOICE_RELEASE && g_voices[i].age < best_age) {
                best_age = g_voices[i].age;
                pick = i;
            }
        }
    }
    if (pick < 0) {
        for (int i = 0; i < AP80_MUS_VOICES; i++) {
            if (g_voices[i].age < best_age) {
                best_age = g_voices[i].age;
                pick = i;
            }
        }
    }

    mus_voice_t *v = &g_voices[pick];
    memset(v, 0, sizeof(*v));
    v->mus_ch = ch;
    v->note = note;
    v->vel = vel;
    v->age = g_voice_age_seq++;
    v->lfsr = 0xACE1u ^ (uint32_t)(note * 2654435761u + v->age);

    if (ch == 15) {
        v->is_drum = 1;
        v->state = VOICE_DECAY;
        v->env = 32767;
        v->drum_cnt = 0;
        if (note == 35 || note == 36) {
            /* Kick drum */
            v->base_step = midi_phase_step[52];
            v->decay_rate = 10;
        } else if (note == 38 || note == 40) {
            /* Snare */
            v->base_step = midi_phase_step[55];
            v->decay_rate = 8;
        } else if (note == 42 || note == 44) {
            /* Closed hi-hat */
            v->decay_rate = 24;
        } else if (note == 46 || note == 49 || note == 51 || note == 52 || note == 55 || note == 57) {
            /* Open hi-hat / crash / ride */
            v->decay_rate = (note == 46) ? 7 : 3;
        } else {
            /* Toms / percussion */
            int tom_n = 42 + ((note - 41) & 15);
            if (tom_n > 65) tom_n = 54;
            v->base_step = midi_phase_step[tom_n];
            v->decay_rate = 9;
        }
        v->step = v->base_step;
        return;
    }

    v->is_drum = 0;
    v->program = g_mus_ch[ch].program;
    v->base_step = midi_phase_step[note];
    v->step = apply_pitch_bend(v->base_step, g_mus_ch[ch].pitch_bend);
    v->state = VOICE_ATTACK;
    v->env = 0;

    /* Shape envelope by General MIDI family */
    if (v->program >= 24 && v->program <= 31) {
        /* Electric / distorted guitar (E1M1 riffs!) */
        v->attack_rate = 220;
        v->decay_rate = 3;
        v->sustain = 22000;
        v->release_rate = 18;
    } else if (v->program >= 32 && v->program <= 39) {
        /* Bass guitar */
        v->attack_rate = 260;
        v->decay_rate = 4;
        v->sustain = 20000;
        v->release_rate = 22;
    } else if ((v->program >= 40 && v->program <= 55) || (v->program >= 88 && v->program <= 103)) {
        /* Strings / Choir / Pads */
        v->attack_rate = 24;
        v->decay_rate = 1;
        v->sustain = 25000;
        v->release_rate = 6;
    } else if (v->program >= 56 && v->program <= 87) {
        /* Brass / Synth Lead */
        v->attack_rate = 160;
        v->decay_rate = 2;
        v->sustain = 24000;
        v->release_rate = 14;
    } else {
        /* Piano / Organ / Misc */
        v->attack_rate = 280;
        v->decay_rate = 5;
        v->sustain = 14000;
        v->release_rate = 16;
    }
}

static void mus_process_tick(void) {
    if (!g_cur_song || !g_mus_playing || g_mus_paused) return;
    if (g_mus_delay_ticks > 0) {
        g_mus_delay_ticks--;
        return;
    }

    int guard = 0;
    while (g_mus_playing && g_mus_pos < g_cur_song->score_end && guard++ < 256) {
        uint8_t ev = g_cur_song->data[g_mus_pos++];
        int last = (ev & 0x80) != 0;
        int type = (ev >> 4) & 0x07;
        int ch = ev & 0x0F;

        switch (type) {
            case 0: /* Release note */
                if (g_mus_pos < g_cur_song->score_end) {
                    int note = g_cur_song->data[g_mus_pos++] & 0x7F;
                    mus_note_off(ch, note);
                }
                break;
            case 1: /* Play note */
                if (g_mus_pos < g_cur_song->score_end) {
                    uint8_t d1 = g_cur_song->data[g_mus_pos++];
                    int note = d1 & 0x7F;
                    if (d1 & 0x80) {
                        if (g_mus_pos < g_cur_song->score_end) {
                            g_mus_ch[ch].last_note_vol = g_cur_song->data[g_mus_pos++] & 0x7F;
                        }
                    }
                    mus_note_on(ch, note, g_mus_ch[ch].last_note_vol);
                }
                break;
            case 2: /* Pitch wheel */
                if (g_mus_pos < g_cur_song->score_end) {
                    int16_t bend = (int16_t)g_cur_song->data[g_mus_pos++] - 128;
                    g_mus_ch[ch].pitch_bend = bend;
                    for (int i = 0; i < AP80_MUS_VOICES; i++) {
                        if (g_voices[i].state != VOICE_OFF && !g_voices[i].is_drum &&
                            g_voices[i].mus_ch == ch) {
                            g_voices[i].step = apply_pitch_bend(g_voices[i].base_step, bend);
                        }
                    }
                }
                break;
            case 3: /* System event */
                if (g_mus_pos < g_cur_song->score_end) {
                    uint8_t sys = g_cur_song->data[g_mus_pos++];
                    if (sys == 10 || sys == 11) {
                        for (int i = 0; i < AP80_MUS_VOICES; i++) {
                            if (g_voices[i].mus_ch == ch) {
                                g_voices[i].state = (sys == 10) ? VOICE_OFF : VOICE_RELEASE;
                            }
                        }
                    } else if (sys == 14) {
                        g_mus_ch[ch].volume = 100;
                        g_mus_ch[ch].pan = 64;
                        g_mus_ch[ch].pitch_bend = 0;
                    }
                }
                break;
            case 4: /* Controller change */
                if (g_mus_pos + 1 < g_cur_song->score_end) {
                    uint8_t ctrl = g_cur_song->data[g_mus_pos++];
                    uint8_t val = g_cur_song->data[g_mus_pos++];
                    if (ctrl == 0) g_mus_ch[ch].program = val & 0x7F;
                    else if (ctrl == 3) g_mus_ch[ch].volume = val & 0x7F;
                    else if (ctrl == 4) g_mus_ch[ch].pan = val & 0x7F;
                }
                break;
            case 6: /* End of score */
                if (g_mus_looping) {
                    g_mus_pos = g_cur_song->score_start;
                    g_mus_delay_ticks = 0;
                } else {
                    g_mus_playing = 0;
                }
                return;
            default:
                break;
        }

        if (last) {
            int ticks = 0;
            uint8_t b;
            do {
                if (g_mus_pos >= g_cur_song->score_end) {
                    if (g_mus_looping) g_mus_pos = g_cur_song->score_start;
                    else g_mus_playing = 0;
                    return;
                }
                b = g_cur_song->data[g_mus_pos++];
                ticks = (ticks << 7) | (b & 0x7F);
            } while (b & 0x80);
            g_mus_delay_ticks = (ticks > 0) ? (ticks - 1) : 0;
            return;
        }
    }

    if (g_mus_pos >= g_cur_song->score_end) {
        if (g_mus_looping) g_mus_pos = g_cur_song->score_start;
        else g_mus_playing = 0;
    }
}

static inline int32_t soft_clip(int32_t x) {
    if (x > 32767) return 32767;
    if (x < -32768) return -32768;
    return x;
}

static inline int32_t render_voice_sample(mus_voice_t *v) {
    if (v->is_drum) {
        v->env -= v->decay_rate;
        if (v->env <= 0) {
            v->state = VOICE_OFF;
            return 0;
        }
        v->drum_cnt++;
        /* Galois LFSR white noise */
        uint32_t lsb = v->lfsr & 1u;
        v->lfsr >>= 1;
        if (lsb) v->lfsr ^= 0xB400u;
        int32_t noise = (int32_t)(v->lfsr & 0xFFFFu) - 32768;

        int32_t sig = 0;
        if (v->note == 35 || v->note == 36) {
            /* Punchy pitch-swept kick */
            if (v->step > (v->base_step >> 2)) v->step -= (v->step >> 9);
            v->phase += v->step;
            sig = sin_tab[v->phase >> 24];
            if (v->drum_cnt < 180) sig += (noise >> 3);
        } else if (v->note == 38 || v->note == 40) {
            /* Snare: pitched body + bright noise */
            v->phase += v->step;
            sig = (sin_tab[v->phase >> 24] >> 1) + ((noise * 3) >> 2);
        } else if (v->note == 42 || v->note == 44 || v->note == 46 ||
                   v->note == 49 || v->note == 51 || v->note == 52 ||
                   v->note == 55 || v->note == 57) {
            /* Hi-hat / cymbals (high-passed noise) */
            int32_t prev = (int32_t)v->phase2;
            v->phase2 = (uint32_t)noise;
            sig = (noise - prev) >> 2;
        } else {
            /* Toms */
            if (v->step > (v->base_step >> 1)) v->step -= (v->step >> 10);
            v->phase += v->step;
            sig = sin_tab[v->phase >> 24];
        }
        return (sig * v->env) >> 15;
    }

    /* Melodic envelope */
    switch (v->state) {
        case VOICE_ATTACK:
            v->env += v->attack_rate;
            if (v->env >= 32767) {
                v->env = 32767;
                v->state = VOICE_DECAY;
            }
            break;
        case VOICE_DECAY:
            if (v->env > v->sustain) {
                v->env -= v->decay_rate;
                if (v->env < v->sustain) v->env = v->sustain;
            }
            break;
        case VOICE_RELEASE:
            v->env -= v->release_rate;
            if (v->env <= 0) {
                v->state = VOICE_OFF;
                return 0;
            }
            break;
        default:
            return 0;
    }

    v->phase += v->step;
    int32_t sig = 0;

    if (v->program >= 24 && v->program <= 31) {
        /* Overdriven FM guitar: carrier + 2x modulator + gentle saturation */
        v->phase2 += (v->step << 1);
        int32_t mod = sin_tab[v->phase2 >> 24] >> 2;
        uint8_t idx = (uint8_t)((v->phase >> 24) + (mod >> 7));
        sig = sin_tab[idx];
        /* Add odd harmonic grit */
        int32_t saw = (int32_t)(int16_t)(v->phase >> 16);
        sig = (sig + (saw >> 1));
        if (sig > 24000) sig = 24000 + ((sig - 24000) >> 2);
        else if (sig < -24000) sig = -24000 + ((sig + 24000) >> 2);
    } else if (v->program >= 32 && v->program <= 39) {
        /* Warm fat bass: fundamental + slight 2nd harmonic */
        v->phase2 += (v->step >> 1);
        int32_t s1 = sin_tab[v->phase >> 24];
        int32_t s2 = sin_tab[(v->phase >> 23) & 0xFF];
        sig = ((s1 * 3) + s2) >> 2;
    } else if (v->program >= 56 && v->program <= 87) {
        /* Brass / Synth lead: warm saw + sine blend */
        int32_t saw = (int32_t)(int16_t)(v->phase >> 16);
        int32_t s1 = sin_tab[v->phase >> 24];
        sig = (s1 + saw) >> 1;
    } else {
        /* Smooth FM bell / strings / piano */
        v->phase2 += v->step + (v->step >> 1);
        int32_t mod = (sin_tab[v->phase2 >> 24] * (v->env >> 8)) >> 14;
        uint8_t idx = (uint8_t)((v->phase >> 24) + mod);
        sig = sin_tab[idx];
    }

    return (sig * v->env) >> 15;
}

static void mix_block(int16_t *out, int frames) {
    pthread_mutex_lock(&g_audio_mtx);

    for (int f = 0; f < frames; f++) {
        int32_t l_sum = 0;
        int32_t r_sum = 0;

        /* 1. Mix 16 DMX SFX channels with linear interpolation */
        for (int c = 0; c < AP80_SFX_CHANS; c++) {
            sfx_chan_t *sc = &g_sfx[c];
            if (!sc->active) continue;
            uint32_t idx = sc->pos_fp >> 16;
            if (idx >= sc->length) {
                sc->active = 0;
                continue;
            }
            int32_t s0 = ((int32_t)sc->samples[idx] - 128) << 8;
            int32_t s1 = (idx + 1 < sc->length) ? (((int32_t)sc->samples[idx + 1] - 128) << 8) : s0;
            uint32_t frac = sc->pos_fp & 0xFFFFu;
            int32_t sample = s0 + (int32_t)(((int64_t)(s1 - s0) * frac) >> 16);
            l_sum += (sample * sc->left_vol) >> 8;
            r_sum += (sample * sc->right_vol) >> 8;
            sc->pos_fp += sc->step_fp;
        }

        /* 2. Step MUS sequencer at exact 140 Hz (315 samples/tick at 44100 Hz) */
        if (g_mus_playing && !g_mus_paused && g_mus_master_vol > 0) {
            if (g_mus_sample_accum <= 0) {
                mus_process_tick();
                g_mus_sample_accum = AP80_SAMPLES_PER_TICK;
            }
            g_mus_sample_accum--;

            int32_t ml = 0, mr = 0;
            for (int v = 0; v < AP80_MUS_VOICES; v++) {
                if (g_voices[v].state == VOICE_OFF) continue;
                int32_t s = render_voice_sample(&g_voices[v]);
                int ch = g_voices[v].mus_ch;
                int32_t gain = (g_voices[v].vel * g_mus_ch[ch].volume) >> 7; /* 0..127 */
                int32_t sg = (s * gain) >> 9; /* headroom for polyphony */
                int pan = g_mus_ch[ch].pan;   /* 0..127 */
                ml += (sg * (127 - pan)) >> 6;
                mr += (sg * pan) >> 6;
            }
            /* Scale music by master music volume, balanced under SFX */
            l_sum += (ml * g_mus_master_vol) >> 8;
            r_sum += (mr * g_mus_master_vol) >> 8;
        }

        out[f * 2 + 0] = (int16_t)soft_clip(l_sum);
        out[f * 2 + 1] = (int16_t)soft_clip(r_sum);
    }

    pthread_mutex_unlock(&g_audio_mtx);
}

static int spawn_aplay(void) {
    int pfd[2];
    if (pipe(pfd) < 0) return -1;

    pid_t pid = fork();
    if (pid == 0) {
        dup2(pfd[0], STDIN_FILENO);
        close(pfd[0]);
        close(pfd[1]);
        int devnull = open("/dev/null", O_WRONLY);
        if (devnull >= 0) {
            dup2(devnull, STDOUT_FILENO);
            dup2(devnull, STDERR_FILENO);
            close(devnull);
        }
        char *const argv[] = {
            "/usr/bin/aplay",
            "-D", "hw:0,0",
            "-f", "S16_LE",
            "-c", "2",
            "-r", "44100",
            "-B", "60000",
            "-F", "15000",
            "-t", "raw",
            "-q",
            NULL
        };
        execv("/usr/bin/aplay", argv);
        _exit(127);
    }
    if (pid < 0) {
        close(pfd[0]);
        close(pfd[1]);
        return -1;
    }

    close(pfd[0]);
    g_aplay_pid = pid;
    g_aplay_fd = pfd[1];
    return 0;
}

static void *audio_thread_main(void *arg) {
    (void)arg;
    int16_t buf[AP80_MIX_FRAMES * 2];

    while (g_audio_running) {
        mix_block(buf, AP80_MIX_FRAMES);
        if (g_aplay_fd >= 0) {
            const uint8_t *p = (const uint8_t *)buf;
            size_t rem = sizeof(buf);
            while (rem > 0 && g_audio_running) {
                ssize_t w = write(g_aplay_fd, p, rem);
                if (w > 0) {
                    p += w;
                    rem -= (size_t)w;
                } else if (w < 0 && errno == EINTR) {
                    continue;
                } else {
                    /* Pipe closed — stop writing rather than spinning */
                    close(g_aplay_fd);
                    g_aplay_fd = -1;
                    break;
                }
            }
        } else {
            usleep(12000);
        }
    }
    return NULL;
}

/* --- Public doomgeneric sound interface --- */

void I_InitSound(boolean use_sfx_prefix) {
    g_use_sfx_prefix = use_sfx_prefix;
    if (M_CheckParm("-nosound") > 0) return;

    signal(SIGPIPE, SIG_IGN);
    memset(g_sfx, 0, sizeof(g_sfx));
    reset_mus_state();

    ap80_audio_hw_init();
    if (spawn_aplay() == 0) {
        g_audio_running = 1;
        if (pthread_create(&g_audio_thr, NULL, audio_thread_main, NULL) != 0) {
            g_audio_running = 0;
            close(g_aplay_fd);
            g_aplay_fd = -1;
        }
    }
}

void I_ShutdownSound(void) {
    if (g_audio_running) {
        g_audio_running = 0;
        if (g_aplay_fd >= 0) {
            close(g_aplay_fd);
            g_aplay_fd = -1;
        }
        pthread_join(g_audio_thr, NULL);
    }
    if (g_aplay_pid > 0) {
        int st = 0;
        waitpid(g_aplay_pid, &st, 0);
        g_aplay_pid = -1;
    }
    ap80_audio_hw_shutdown();
}

int I_GetSfxLumpNum(sfxinfo_t *sfxinfo) {
    char namebuf[16];
    if (!sfxinfo) return -1;
    if (sfxinfo->link) sfxinfo = sfxinfo->link;
    if (g_use_sfx_prefix) {
        snprintf(namebuf, sizeof(namebuf), "ds%s", sfxinfo->name);
    } else {
        snprintf(namebuf, sizeof(namebuf), "%s", sfxinfo->name);
    }
    int lump = W_CheckNumForName(namebuf);
    if (lump < 0) lump = W_CheckNumForName("dspistol");
    return lump;
}

void I_UpdateSound(void) {
    /* Mixing runs continuously on the dedicated audio pthread */
}

static void calc_pan_gains(int vol, int sep, int *l_out, int *r_out) {
    if (vol < 0) vol = 0;
    if (vol > 127) vol = 127;
    if (sep < 0) sep = 0;
    if (sep > 254) sep = 254;
    /* Classic Doom stereo separation curve */
    int s = sep + 1; /* 1..255 */
    int l = vol - ((vol * s * s) >> 16);
    int r_sep = 256 - s;
    int r = vol - ((vol * r_sep * r_sep) >> 16);
    *l_out = (l * 2); /* 0..254 */
    *r_out = (r * 2); /* 0..254 */
}

void I_UpdateSoundParams(int channel, int vol, int sep) {
    if (channel < 0 || channel >= AP80_SFX_CHANS) return;
    int lv, rv;
    calc_pan_gains(vol, sep, &lv, &rv);
    pthread_mutex_lock(&g_audio_mtx);
    g_sfx[channel].left_vol = lv;
    g_sfx[channel].right_vol = rv;
    pthread_mutex_unlock(&g_audio_mtx);
}

int I_StartSound(sfxinfo_t *sfxinfo, int channel, int vol, int sep) {
    if (!g_audio_running || !sfxinfo) return -1;
    if (channel < 0 || channel >= AP80_SFX_CHANS) return -1;
    if (sfxinfo->link) sfxinfo = sfxinfo->link;

    int lumpnum = sfxinfo->lumpnum;
    if (lumpnum <= 0) {
        lumpnum = I_GetSfxLumpNum(sfxinfo);
        if (lumpnum < 0) return -1;
        sfxinfo->lumpnum = lumpnum;
    }

    int lump_len = W_LumpLength((unsigned int)lumpnum);
    if (lump_len < 12) return -1;

    const uint8_t *raw = (const uint8_t *)W_CacheLumpNum(lumpnum, PU_STATIC);
    if (!raw) return -1;

    uint16_t fmt  = (uint16_t)raw[0] | ((uint16_t)raw[1] << 8);
    uint16_t rate = (uint16_t)raw[2] | ((uint16_t)raw[3] << 8);
    uint32_t slen = (uint32_t)raw[4] | ((uint32_t)raw[5] << 8) |
                    ((uint32_t)raw[6] << 16) | ((uint32_t)raw[7] << 24);

    if (fmt != 3 || rate < 4000 || rate > 48000 || slen == 0) return -1;
    if (slen > (uint32_t)(lump_len - 8)) slen = (uint32_t)(lump_len - 8);

    const uint8_t *pcm = raw + 8;
    /* DMX pads 16 silent/fade bytes at start and end of samples */
    if (slen > 32) {
        pcm += 16;
        slen -= 32;
    }

    int lv, rv;
    calc_pan_gains(vol, sep, &lv, &rv);
    uint32_t step_fp = (uint32_t)(((uint64_t)rate << 16) / AP80_SAMPLE_RATE);

    pthread_mutex_lock(&g_audio_mtx);
    g_sfx[channel].samples = pcm;
    g_sfx[channel].length = slen;
    g_sfx[channel].pos_fp = 0;
    g_sfx[channel].step_fp = step_fp;
    g_sfx[channel].left_vol = lv;
    g_sfx[channel].right_vol = rv;
    g_sfx[channel].active = 1;
    pthread_mutex_unlock(&g_audio_mtx);

    return channel;
}

void I_StopSound(int channel) {
    if (channel < 0 || channel >= AP80_SFX_CHANS) return;
    pthread_mutex_lock(&g_audio_mtx);
    g_sfx[channel].active = 0;
    pthread_mutex_unlock(&g_audio_mtx);
}

boolean I_SoundIsPlaying(int channel) {
    if (channel < 0 || channel >= AP80_SFX_CHANS) return false;
    return g_sfx[channel].active ? true : false;
}

void I_PrecacheSounds(sfxinfo_t *sounds, int num_sounds) {
    (void)sounds;
    (void)num_sounds;
}

/* --- Public doomgeneric music interface --- */

void I_InitMusic(void) {
    /* Handled by the shared AP80 audio thread */
}

void I_ShutdownMusic(void) {
    I_StopSong();
}

void I_SetMusicVolume(int volume) {
    if (volume < 0) volume = 0;
    if (volume > 127) volume = 127;
    g_mus_master_vol = volume;
}

void I_PauseSong(void) {
    pthread_mutex_lock(&g_audio_mtx);
    g_mus_paused = 1;
    pthread_mutex_unlock(&g_audio_mtx);
}

void I_ResumeSong(void) {
    pthread_mutex_lock(&g_audio_mtx);
    g_mus_paused = 0;
    pthread_mutex_unlock(&g_audio_mtx);
}

void *I_RegisterSong(void *data, int len) {
    if (!data || len < 16) return NULL;
    const uint8_t *b = (const uint8_t *)data;
    if (b[0] != 'M' || b[1] != 'U' || b[2] != 'S' || b[3] != 0x1A) return NULL;

    uint16_t score_len   = (uint16_t)b[4] | ((uint16_t)b[5] << 8);
    uint16_t score_start = (uint16_t)b[6] | ((uint16_t)b[7] << 8);
    if ((int)score_start >= len) return NULL;
    int score_end = (int)score_start + (int)score_len;
    if (score_end > len) score_end = len;

    mus_song_t *s = (mus_song_t *)malloc(sizeof(*s));
    if (!s) return NULL;
    s->data = (uint8_t *)malloc((size_t)len);
    if (!s->data) {
        free(s);
        return NULL;
    }
    memcpy(s->data, data, (size_t)len);
    s->len = len;
    s->score_start = score_start;
    s->score_end = score_end;
    return s;
}

void I_UnRegisterSong(void *handle) {
    if (!handle) return;
    mus_song_t *s = (mus_song_t *)handle;
    pthread_mutex_lock(&g_audio_mtx);
    if (g_cur_song == s) {
        g_cur_song = NULL;
        g_mus_playing = 0;
        reset_mus_state();
    }
    pthread_mutex_unlock(&g_audio_mtx);
    free(s->data);
    free(s);
}

void I_PlaySong(void *handle, boolean looping) {
    if (!handle) return;
    mus_song_t *s = (mus_song_t *)handle;
    pthread_mutex_lock(&g_audio_mtx);
    reset_mus_state();
    g_cur_song = s;
    g_mus_pos = s->score_start;
    g_mus_looping = looping ? 1 : 0;
    g_mus_paused = 0;
    g_mus_playing = 1;
    pthread_mutex_unlock(&g_audio_mtx);
}

void I_StopSong(void) {
    pthread_mutex_lock(&g_audio_mtx);
    g_mus_playing = 0;
    g_cur_song = NULL;
    reset_mus_state();
    pthread_mutex_unlock(&g_audio_mtx);
}

boolean I_MusicIsPlaying(void) {
    return g_mus_playing ? true : false;
}

void I_BindSoundVariables(void) {
    M_BindVariable("snd_musicdevice",    &snd_musicdevice);
    M_BindVariable("snd_sfxdevice",      &snd_sfxdevice);
    M_BindVariable("snd_sbport",         &snd_sbport);
    M_BindVariable("snd_sbirq",          &snd_sbirq);
    M_BindVariable("snd_sbdma",          &snd_sbdma);
    M_BindVariable("snd_mport",          &snd_mport);
    M_BindVariable("snd_maxslicetime_ms",&snd_maxslicetime_ms);
    M_BindVariable("snd_musiccmd",       &snd_musiccmd);
    M_BindVariable("snd_samplerate",     &snd_samplerate);
    M_BindVariable("snd_cachesize",      &snd_cachesize);
}

#!/usr/bin/env bash
set -euo pipefail

# Build static MIPS32LE ap80_doom for Hidizs AP80 Pro-X using clang + lld + musl sysroot.
# Usage:
#   ./tools/doom/build_ap80_doom.sh <doomgeneric_dir> <musl_sysroot> <output_binary>

DG_DIR="${1:-/tmp/ap80_doom_build/doomgeneric-master/doomgeneric}"
SYSROOT="${2:-/tmp/ap80_doom_build/sysroot}"
OUT_BIN="${3:-/tmp/ap80_doom_build/ap80_doom}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OBJDIR="/tmp/ap80_doom_build/obj"

mkdir -p "$OBJDIR"

CFLAGS=(
  --target=mipsel-linux-musl
  -march=mips32 -mabi=32 -mhard-float -mnan=legacy
  -nostdinc -isystem "$SYSROOT/include"
  -O2 -fno-strict-aliasing -ffunction-sections -fdata-sections
  -DNORMALUNIX -DLINUX -DSNDSERV -D_DEFAULT_SOURCE
  -DDOOMGENERIC_RESX=320 -DDOOMGENERIC_RESY=200
  -I"$DG_DIR"
  -w
)

SRCS=(
  dummy.c am_map.c doomdef.c doomstat.c dstrings.c d_event.c d_items.c
  d_iwad.c d_loop.c d_main.c d_mode.c d_net.c f_finale.c f_wipe.c g_game.c
  hu_lib.c hu_stuff.c info.c i_cdmus.c i_endoom.c i_joystick.c i_scale.c
  i_system.c i_timer.c memio.c m_argv.c m_bbox.c m_cheat.c
  m_config.c m_controls.c m_fixed.c m_menu.c m_misc.c m_random.c p_ceilng.c
  p_doors.c p_enemy.c p_floor.c p_inter.c p_lights.c p_map.c p_maputl.c
  p_mobj.c p_plats.c p_pspr.c p_saveg.c p_setup.c p_sight.c p_spec.c
  p_switch.c p_telept.c p_tick.c p_user.c r_bsp.c r_data.c r_draw.c r_main.c
  r_plane.c r_segs.c r_sky.c r_things.c sha1.c sounds.c statdump.c st_lib.c
  st_stuff.c s_sound.c tables.c v_video.c wi_stuff.c w_checksum.c w_file.c
  w_main.c w_wad.c z_zone.c w_file_stdc.c i_input.c i_video.c doomgeneric.c
)

echo "Compiling ${#SRCS[@]} doomgeneric sources + doomgeneric_ap80.c + i_sound_ap80.c for MIPS32LE..."
OBJS=()
for src in "${SRCS[@]}"; do
  obj="$OBJDIR/${src%.c}.o"
  OBJS+=("$obj")
  clang "${CFLAGS[@]}" -c "$DG_DIR/$src" -o "$obj" &
  if [ "$(jobs -r | wc -l)" -ge "$(nproc)" ]; then
    wait -n
  fi
done
clang "${CFLAGS[@]}" -c "$HERE/doomgeneric_ap80.c" -o "$OBJDIR/doomgeneric_ap80.o" &
OBJS+=("$OBJDIR/doomgeneric_ap80.o")
clang "${CFLAGS[@]}" -c "$HERE/i_sound_ap80.c" -o "$OBJDIR/i_sound_ap80.o" &
OBJS+=("$OBJDIR/i_sound_ap80.o")
wait

echo "Linking static MIPS32LE binary -> $OUT_BIN..."
ld.lld -static --image-base=0x400000 --gc-sections -s \
  "$SYSROOT/lib/crt1.o" "$SYSROOT/lib/crti.o" \
  "${OBJS[@]}" \
  "$SYSROOT/lib/libc.a" \
  "$SYSROOT/lib/crtn.o" \
  -o "$OUT_BIN"

ls -lh "$OUT_BIN"
file "$OUT_BIN"
readelf -h -l "$OUT_BIN" | grep -E 'Class|Data|Machine|Flags|Entry|LOAD'

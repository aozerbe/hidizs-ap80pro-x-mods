#!/bin/sh
cd /data/doom
WAD=""
for p in \
  /mnt/sd_0/doom/doom.wad /mnt/sd_0/doom/DOOM.WAD \
  /mnt/sd_0/doom/doom2.wad /mnt/sd_0/doom/DOOM2.WAD \
  /mnt/sd_0/doom/doom1.wad /mnt/sd_0/doom/DOOM1.WAD \
  /data/doom/DOOM1.WAD /data/doom/doom1.wad; do
  if [ -f "$p" ]; then
    WAD="$p"
    break
  fi
done
if [ -n "$WAD" ]; then
  /data/doom/ap80_doom -iwad "$WAD" >/tmp/doom.log 2>&1
fi

#!/bin/sh

killall    hiby_player    &>/dev/null
killall -9 hiby_player    &>/dev/null

if [ -f "/usr/bin/batd" ]; then
killall    batd    &>/dev/null
killall -9 batd    &>/dev/null
/usr/bin/batd -v -s -t5 -o /mnt/sd_0/batlog.txt &
fi

while true; do
  /usr/bin/hiby_player
  if [ -f /tmp/launch_doom ]; then
    rm -f /tmp/launch_doom
    if [ -x /data/doom/run_doom.sh ]; then
      /data/doom/run_doom.sh
    fi
    continue
  fi
  break
done

sleep 1
reboot

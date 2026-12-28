#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq xserver-xorg-core xserver-xorg-video-dummy >/tmp/apt.log
cat >/tmp/xorg.conf <<'EOF'
Section "Device"
    Identifier "dummy"
    Driver "dummy"
    VideoRam 256000
EndSection
Section "Monitor"
    Identifier "monitor"
    HorizSync 28.0-80.0
    VertRefresh 48.0-75.0
    Modeline "1024x768" 63.50 1024 1072 1176 1328 768 771 775 798 -hsync +vsync
EndSection
Section "Screen"
    Identifier "screen"
    Device "dummy"
    Monitor "monitor"
    DefaultDepth 24
    SubSection "Display"
        Depth 24
        Modes "1024x768"
    EndSubSection
EndSection
EOF
Xorg :99 -config /tmp/xorg.conf -noreset -nolisten tcp >/tmp/xorg.log 2>&1 &
sleep 1
if ! xdpyinfo -display :99 >/dev/null 2>&1; then
    echo "Xorg did not start"
    cat /tmp/xorg.log
    exit 1
fi
setxkbmap -display :99 -rules evdev -model pc105 -layout us,ru -option grp:alt_shift_toggle
echo QUERY
setxkbmap -display :99 -query
echo PROP
xprop -display :99 -root _XKB_RULES_NAMES

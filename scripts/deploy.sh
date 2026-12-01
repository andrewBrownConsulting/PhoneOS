#!/bin/sh
set -e
cd "$(dirname "$0")/.."
SSH=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
SUDO='echo 147147 | sudo -S -p ""'
tar -c apps/camera.py session | "$SSH" "rm -rf /tmp/v2 && mkdir /tmp/v2 && tar -x -C /tmp/v2 && $SUDO sh -c '
apk add -q cage libcamera-ipa py3-libcamera py3-numpy py3-gobject3 gtk4.0 gst-plugins-base gst-plugins-good gst-plugins-bad gst-plugins-ugly gst-plugins-rs-gtk4 &&
install -Dm644 /tmp/v2/apps/camera.py /usr/local/share/phoneos-v2/camera.py &&
install -Dm755 /tmp/v2/session/phoneos-v2-session /usr/local/bin/phoneos-v2-session &&
install -Dm755 /tmp/v2/session/phoneos-v2.initd /etc/init.d/phoneos-v2 &&
if rc-service phoneos status >/dev/null 2>&1; then rc-service phoneos stop; fi; rc-update del phoneos default 2>/dev/null; rc-update add phoneos-v2 default &&
rc-service phoneos-v2 restart'"

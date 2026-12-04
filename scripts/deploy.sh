#!/bin/sh
set -e
cd "$(dirname "$0")/.."
SSH=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
FULL=$(test "$1" = full && echo 1 || true)
SUDO='echo 147147 | sudo -S -p ""'
tar -c apps/*.py apps/*.tools.json apps/*.txt apps/icons session | "$SSH" "rm -rf /tmp/v2 && mkdir /tmp/v2 && tar -x -C /tmp/v2 && $SUDO sh -c '
apk add -q sway grim adwaita-icon-theme gtk4-layer-shell networkmanager libcamera-ipa py3-libcamera py3-numpy py3-gobject3 gtk4.0 gst-plugins-base gst-plugins-good gst-plugins-bad gst-plugins-ugly gst-plugins-rs-gtk4 gst-libav libglycin squeekboard py3-cairo pipewire-filter-graph pipewire-filter-graph-builtin py3-rapidfuzz py3-evdev llama.cpp llama-server whisper.cpp whisper-server py3-onnxruntime espeak-ng conduit mautrix-whatsapp &&
mkdir -p /home/user/.cache/phoneos/gallery && chown -R user /home/user/.cache/phoneos &&
rm -rf /usr/local/share/phoneos-v2 && install -Dm644 -t /usr/local/share/phoneos-v2 /tmp/v2/apps/*.py /tmp/v2/apps/*.tools.json /tmp/v2/apps/*.txt /tmp/v2/session/sway.config /tmp/v2/session/keyboard.css && install -Dm644 -t /usr/local/share/phoneos-v2/icons /tmp/v2/apps/icons/*.svg &&
rm -f /etc/pipewire/pipewire.conf.d/speaker-eq.conf && install -Dm755 /tmp/v2/session/phoneos-v2-session /tmp/v2/session/phoneos-v2-reload -t /usr/local/bin &&
install -Dm755 /tmp/v2/session/phoneos-v2.initd /etc/init.d/phoneos-v2 &&
install -Dm755 /tmp/v2/session/texts-setup -t /usr/local/sbin && { /usr/local/sbin/texts-setup || echo texts-setup failed >&2; } &&
rm -f /etc/sudoers.d/phoneos-reboot && install -Dm644 /tmp/v2/session/90-phoneos-flash.rules /etc/udev/rules.d/90-phoneos-flash.rules && { chmod 666 /sys/class/leds/*:flash/brightness /sys/class/backlight/*/brightness 2>/dev/null || true; } &&
if rc-service phoneos status >/dev/null 2>&1; then rc-service phoneos stop; fi; rc-update del phoneos default 2>/dev/null; rc-update add phoneos-v2 default &&
if [ \"$FULL\" ] || ! rc-service phoneos-v2 status >/dev/null 2>&1; then rc-service phoneos-v2 restart; fi' && [ -z \"$FULL\" ] && phoneos-v2-reload; XDG_RUNTIME_DIR=/run/user/10000 python3 /usr/local/share/phoneos-v2/sound.py --restart || true"

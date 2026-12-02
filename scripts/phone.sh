#!/bin/sh
set -e
HERE=$(dirname "$0")
SSH=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
PASSWORD=${PHONEOS_PASSWORD:-147147}

case "$1" in
screenshot)
	out=${2:-$HERE/../out/screen.png}
	mkdir -p "$(dirname "$out")"
	"$SSH" 'XDG_RUNTIME_DIR=/run/user/10000 WAYLAND_DISPLAY=wayland-1 grim -' >"$out"
	echo "$out"
	;;
pad | key | touch | wait | tap | doubletap | swipe | drag | hold | holdslide | trace | circle)
	"$SSH" "cat >/tmp/phone_input.py && echo $PASSWORD | sudo -S -p '' python3 /tmp/phone_input.py $*" <"$HERE/phone_input.py"
	;;
*)
	cat >&2 <<'EOF'
usage: phone.sh screenshot [file]                  grim on the phone, saved on the Mac (default out/screen.png)
       phone.sh [touch|pad|key] COMMAND ... [pad|touch|key COMMAND ...]   one sequence, one device each
touch (screen pixels, 1080x2280): tap X Y | doubletap X Y | swipe X1 Y1 X2 Y2 [MS] | drag X1 Y1 X2 Y2 MS
       | hold X Y MS | holdslide X Y HOLDMS X2 Y2 MOVEMS | trace MS X1 Y1 X2 Y2 ... | circle CX CY R TURNS MS [ccw]
pad:   tap | hold [MS] | confirm [MS] | back | home | down | left | right | tap-left | tap-right | tap-up | tap-down
       | navigate [STEP,STEP,...] (up/down/left/right) | slide FRACTION [slow] | wheel TURNS [ccw] [SECONDS]
       | tapslide FRACTION | pan DX DY [SECONDS]
key:   power|volup|voldown [MS] | power double
any:   wait SECONDS
e.g.   phone.sh pad tap wait 0.5 wheel 2 key power double
EOF
	exit 1
	;;
esac

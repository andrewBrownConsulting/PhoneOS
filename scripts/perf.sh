#!/bin/sh
set -e
cd "$(dirname "$0")/.."
SSH=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
DIR=/tmp/phoneos-v2-perf
ARGS=
while [ "$1" ]; do
	case "$1" in
	--seconds | --battery) ARGS="$ARGS $1 ${2:?$1 needs a number}" && shift 2 ;;
	--launch) ARGS="$ARGS $1" && shift ;;
	*) echo "usage: scripts/perf.sh [--seconds N] [--launch] [--battery MINUTES]" >&2 && exit 2 ;;
	esac
done
mkdir -p out
OUT=out/perf-$(date +%Y%m%d-%H%M%S).json
"$SSH" "mkdir -p $DIR && rm -f $DIR/result.json $DIR/progress.txt && cat > $DIR/perf_phone.py" <scripts/perf_phone.py
PID=$("$SSH" "echo 147147 | sudo -S -p '' sh -c 'setsid nohup python3 $DIR/perf_phone.py $ARGS --out $DIR/result.json >$DIR/progress.txt 2>&1 </dev/null & echo \$!'")
SEEN=
while :; do
	STATE=$("$SSH" "if test -s $DIR/result.json; then echo done; elif test -d /proc/$PID; then tail -1 $DIR/progress.txt; else echo failed; cat $DIR/progress.txt; fi" 2>/dev/null || echo "(phone unreachable, waiting)")
	case "$STATE" in
	done) break ;;
	failed*) echo "$STATE" >&2 && exit 1 ;;
	"$SEEN") ;;
	*) echo "$STATE" && SEEN=$STATE ;;
	esac
	sleep 5
done
"$SSH" "cat $DIR/result.json" >"$OUT"
python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["summary"])' "$OUT"
echo "$OUT"

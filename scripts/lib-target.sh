#!/bin/sh
# Sourced by ssh.sh, deploy.sh and perf.sh. PHONEOS_TARGET picks the device: unset or "phone" is the
# real phone over USB (PHONEOS_HOST/PHONEOS_PORT still override), "vphone-<name>" is a virtual
# phone from scripts/vphone.sh, reached on 127.0.0.1 at the SSH port that instance was given.
TARGET_REPO=${TARGET_REPO:-$(cd "$(dirname "$0")/.." && pwd)}
VPHONE_HOME=${VPHONE_HOME:-$(dirname "$(git -C "$TARGET_REPO" rev-parse --path-format=absolute --git-common-dir)")/out/vphone}
case "${PHONEOS_TARGET:-phone}" in
phone) ;;
vphone-*)
	vphone_dir="$VPHONE_HOME/${PHONEOS_TARGET#vphone-}"
	if [ ! -f "$vphone_dir/port" ]; then
		echo "no virtual phone ${PHONEOS_TARGET#vphone-} (scripts/vphone.sh list)" >&2
		exit 2
	fi
	PHONEOS_HOST=127.0.0.1
	PHONEOS_PORT=$(cat "$vphone_dir/port")
	;;
*)
	echo "PHONEOS_TARGET must be phone or vphone-<name>, not $PHONEOS_TARGET" >&2
	exit 2
	;;
esac
PHONEOS_HOST=${PHONEOS_HOST:-172.16.42.1}
PHONEOS_PORT=${PHONEOS_PORT:-22}
is_vphone() { case "${PHONEOS_TARGET:-phone}" in vphone-*) return 0 ;; esac; return 1; }

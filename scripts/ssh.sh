#!/bin/sh
# SSH into the phone over USB networking, or into a virtual phone with PHONEOS_TARGET=vphone-<name>.
. "$(dirname "$0")/lib-target.sh"
exec ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
	-o ConnectTimeout=5 -p "$PHONEOS_PORT" "${PHONEOS_USER:-user}@$PHONEOS_HOST" "$@"

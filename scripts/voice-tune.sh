#!/bin/sh
set -e
PHONE=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
SERVER="ssh ${HOME_SERVER:-andrew@192.168.1.158}"
TUNE=$HOME/LocalStorage/HomeOS/voice-tune
V='~/voice-tune/voice'
$SERVER "mkdir -p $V/heard $V/exam $V/out"
"$PHONE" 'cd ~/Voice && mkdir -p heard && rm -rf sending && mv heard sending && mkdir heard && tar -c -C sending .' | $SERVER "tar -x -C $V/heard"
"$PHONE" 'rm -rf ~/Voice/sending'
"$PHONE" 'cd ~/Voice && tar -c [0-9]*.wav [0-9]*.txt' | $SERVER "tar -x -C $V/exam"
"$PHONE" 'cat ~/.cache/phoneos/context/*.txt' | $SERVER "cat > $V/context.txt"
tar -c -C "$TUNE" Dockerfile learn.py | $SERVER 'tar -x -C ~/voice-tune'
$SERVER "cd ~/voice-tune && docker build -q -t voice-tune . >/dev/null && docker run --rm -v $V:/voice -v ~/voice-tune/cache:/root/.cache voice-tune"
for model in $($SERVER "cd $V/out && ls *.bin 2>/dev/null" || true); do
	$SERVER "cat $V/out/$model" | "$PHONE" "cat > ~/.local/share/alfred/models/$model"
	$SERVER "rm $V/out/$model"
	"$PHONE" 'pkill -x whisper-server || true'
done
$SERVER "cat $V/learned.json" | "$PHONE" 'cat > ~/Voice/learned.json'

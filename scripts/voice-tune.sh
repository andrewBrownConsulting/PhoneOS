#!/bin/sh
set -e
SSH=${SSH:-$HOME/LocalStorage/PhoneOS/scripts/ssh.sh}
HOME_SERVER=${HOME_SERVER:-andrew@192.168.1.158}
TUNE=$HOME/LocalStorage/HomeOS/voice-tune
"$SSH" 'cd ~/Voice && tar -c [0-9]*.wav [0-9]*.txt' | ssh "$HOME_SERVER" 'rm -rf ~/voice-tune/data ~/voice-tune/out && mkdir -p ~/voice-tune/data ~/voice-tune/out && tar -x -C ~/voice-tune/data'
scp -q "$TUNE/Dockerfile" "$TUNE/train.py" "$HOME_SERVER:voice-tune/"
ssh "$HOME_SERVER" 'cd ~/voice-tune && docker build -q -t voice-tune . && docker run --rm -v ~/voice-tune/data:/data:ro -v ~/voice-tune/out:/out -v ~/voice-tune/cache:/root/.cache voice-tune'
for model in $(ssh "$HOME_SERVER" 'cd ~/voice-tune/out && ls ggml-*-andy.bin 2>/dev/null'); do
	ssh "$HOME_SERVER" "cat ~/voice-tune/out/$model" | "$SSH" "cat > ~/.local/share/alfred/models/$model"
done
"$SSH" 'pkill -x whisper-server || true'

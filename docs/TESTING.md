## Test mode and log helpers (scripts/testmode.sh)

Runs from the Mac over scripts/ssh.sh; the phone side is scripts/testmode_phone.py, piped to `python3 -` each time.

- `test on` snapshots what a test may change into /tmp/phoneos-test.state: Wi-Fi radio and connection, Bluetooth power and
  connected devices, every sink's volume and mute, the default sink, the focused workspace and app, screen power and touch,
  Music's play state (through its now_playing tool) and ~/.config/phoneos/eq.json, then logs "test on". An existing
  snapshot is never overwritten, so a crashed run can still be put back.
- `test off` restores all of it (eq.json is applied live through sound.py), logs "test off" and lists anything it could not restore.
  `test status` shows the snapshot.
- `open APP` focuses or launches an app and prints how long until it logged "shown".
- `tool APP NAME [JSON]` calls an app's Alfred tool and prints the answer (launches the app if it is not running).
- `mark` prints the log's line count; `log [MARK] [PATTERN]` prints lines after it (default: the last 40), `wait MARK PATTERN [SECONDS]`
  blocks until a matching line appears (exit 1 after SECONDS, default 10).
- `state` prints Wi-Fi, Bluetooth, volume, default sink, focused app, screen and battery.

Lines written to the log go through `swaymsg exec echo`, because sway holds the log open without O_APPEND and a direct
append would be overwritten by the next app line.

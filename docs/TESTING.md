# Testing

scripts/phone.sh is the single entry point for driving and checking the phone from the Mac.

## Input and screenshots

- `scripts/phone.sh screenshot [file]` runs grim on the phone and saves the PNG on the Mac (default out/screen.png), printing the path.
- Everything else is one input sequence: phone.sh copies scripts/phone_input.py to /tmp on the phone and runs it as root.
  It makes a real-looking touchscreen (`phoneos-test-input`) and keyboard (`phoneos-test-keys`) with py3-evdev UInput,
  each once per run (about 1.2 s while Sway picks it up), so put several gestures in one call:
  `scripts/phone.sh pad tap wait 0.5 wheel 2 key power double`.
  The words `touch`, `pad` and `key` switch what the following commands mean; a sequence starts in `touch`.
  Commands are 0.3 s apart (longer than the Pad's 250 ms double-tap wait); add `wait SECONDS` for more.
- touch, in screen pixels (1080x2280): `tap X Y`, `doubletap X Y`, `swipe X1 Y1 X2 Y2 [MS]` (300 ms),
  `drag X1 Y1 X2 Y2 MS` (stays still 150 ms before lifting, so no fling), `hold X Y MS`,
  `holdslide X Y HOLDMS X2 Y2 MOVEMS`, `trace MS X1 Y1 X2 Y2 ...`, `circle CX CY R TURNS MS [ccw]`.
- pad: real touches on the Pad (y 1520..2280) timed against apps/pad.py's constants:
  `tap`, `hold [MS]` (700), `confirm [MS]` (1600, past the 1 s ring), `back` / `down` / `left` / `right` (300 px in 100 ms),
  `home` (from the bottom edge), `tap-left` / `tap-right` / `tap-up` / `tap-down` (edge taps; the Pad names them),
  `navigate down,down,right` (hold, then one NOTCH per step, with a sharp hook at each corner so turns never start the wheel;
  at most 4 net steps up or down and 7 left or right stay on the Pad), `slide FRACTION [slow]` (of the Pad's width, negative is left;
  slow stays under FAST), `wheel TURNS [ccw] [SECONDS]` (radius 200 px, 1 s a turn; the first 150° only starts the wheel),
  `tapslide FRACTION` (zoom: a tap, then a slide of FRACTION of the Pad's height, up is positive; needs the app's `zoom` state),
  `pan DX DY [SECONDS]` (slow drag in screen pixels; the app gets half that in pan:dx:dy, which is in GTK pixels).
- key: `power|volup|voldown [MS]` (80 ms; `key power 1500` summons Alfred) and `power double`.
- Each command prints `<monotonic> phone_input.py <mode> <command> <args>`, the same clock and shape as
  ~/.local/state/phoneos-v2.log, so the two sort together.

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

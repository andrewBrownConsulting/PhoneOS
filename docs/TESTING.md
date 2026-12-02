# Testing

## Performance report (scripts/perf.sh)

`scripts/perf.sh [--seconds N] [--launch] [--battery MINUTES]` copies scripts/perf_phone.py to
/tmp/phoneos-v2-perf on the phone, runs it there as root in the background (so the USB cable can be pulled
during a drain run) and polls until it finishes. It prints a one-line summary and saves the full report to
out/perf-<timestamp>.json.

- Memory: RSS, PSS and swap per process (our apps by script name, llama-server and whisper-server by port,
  sway, squeekboard, pipewire, pipewire-pulse, wireplumber) and total/available memory and swap.
- CPU: per-process CPU % of one core over `--seconds` (default 10, leave the phone alone), busy % of all
  cores, load average, and mean/max frequency per cluster.
- Battery: capacity, status, plugged, current, voltage and draw in W (positive = taken from the battery).
  `--battery MINUTES` samples every 10 s and reports mean draw, %/h, mAh used and hours to empty; unplug
  the phone first (the report counts plugged samples). Reach it over Wi-Fi with
  `PHONEOS_HOST=192.168.1.112 scripts/perf.sh --battery 30`, or pull the cable after it starts and plug it
  back in to collect the result.
- `--launch`: for Camera, Gallery, Notes, Wifi, Headphones, Music, Alfred and Settings, focuses Home, then
  times a cold start (`swaymsg "workspace <app>; exec ..."`, only if the app is not running) and a warm
  focus (`swaymsg [app_id=...] focus`) to the app's next `shown` log line. It opens apps and leaves them
  running; it never kills anything.

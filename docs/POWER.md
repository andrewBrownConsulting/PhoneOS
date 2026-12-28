# Power: measured causes and fixes

Measured over SSH on the phone, 28 Dec 2026, read-only, battery at 1% so discharge numbers are not usable. Screen on, idle, 20 apps resident.

| # | Cost | Evidence | Fix | Est. saving |
|---|------|----------|-----|-------------|
| 1 | The screen never turns off on its own, and nothing ever suspends | No idle timeout in sway.config or buttons.py; `/sys/power/mem_sleep` is only s2idle; the panel is at 512/1023 | swayidle turns the output off after 60 s (done on this branch; Videos, Maps and Camera inhibit it). Next: s2idle on screen off with an RTC wake from `~/.cache/phoneos/clock-next` (WISHLIST clock note) | Largest: the display is most of an idle phone's draw |
| 2 | Gallery spends ~12% of a core while idle in the background | 117 ticks per 10 s on its main thread, 46 context switches/s, steady over two samples | After a reload and redeploy it measured 0 ticks per 10 s, so it was transient (probably a thumbnail rebuild after launch); recheck after long use | Transient |
| 3 | NetworkManager ~8% of a core while Wi-Fi is disconnected | 170 ticks per 20 s | Likely the scan loop for saved networks: lengthen the scan interval or turn Wi-Fi off when unused | ~5-8% of a core |
| 4 | 2800 timer interrupts/s over 8 cores (~350/s per core) | `arch_timer` delta over 20 s | Check kernel HZ and NO_HZ_IDLE in the pmOS sdm845 config; find what keeps cores out of deep idle | Unknown until measured |
| 5 | All 20 apps stay resident with live GTK main loops | 5 GB of 5.6 GB used, llama-server holds 2.4 GB | Exit apps unfocused for N minutes, or load llama-server only on summon | Memory pressure, a few wakeups |
| 6 | Polling timers: statusbar every 2 s, clock and home 1 s, music, podcasts and videos 250 ms, always | VM, idle in the background, wakeups/s before and after: music 4.0 to 0, podcasts 4.0 to 0, videos 4.1 to 0, clock 1.0 to 0.07, home 1.0 to 0.13 | Done on this branch, not yet on the phone: the players tick only while playing or for 30 s after a touch, gesture, tool or focus change (App.tick_ms); Clock sleeps until the next alarm, 15 s at most, and ticks each second only while ringing, focused or with a timer running; Home and the status bar wake on the minute, 15 s at most; bar marks through Gio.FileMonitor | ~1% |
| 7 | CPU governor and idle | schedutil on all cores; little cores read 1.77 GHz at 97% idle | Check whether cur_freq is stale or pinned; cpuidle shows only WFI and one sleep state per cluster | Unknown |
| 8 | Modem, Bluetooth and NFC are all powered | ModemManager `power state: off`, rfkill shows hci0 and nfc0 unblocked | Soft-block NFC and Bluetooth until used | Small |

cloudflared is a deliberate SSH tunnel (phone.andrewb.site) and was crashing only because there is no network; leave it.

## Suspend experiment on the phone (28 Dec 2026)

`rtcwake -m freeze -s 25` entered s2idle and left it after about 0.5 s every time, with Wi-Fi on or off, while the phone was on USB power and SSH. Findings:

- `ath10k_snoc` logs "could not suspend target (-108)" every ~30 s with Wi-Fi on.
- The RTC (pm8xxx) cannot be set (`hwclock --systohc` fails with "No such device") and reads 1970; `rtcwake` still works because it schedules against the RTC's own clock, so a Clock wake needs the offset between RTC time and system time.
- Wakeup sources show only the charger (`pmi8998-charger`) and the hall sensor; the immediate wake is unexplained and probably the USB cable. Retest on battery with the cable out (the SSH link drops, so run it from a script that logs to a file).

## Crash during the suspend experiment (28 Dec 2026)

The phone ended in "Qualcomm crash dump mode" after the Wi-Fi off/on toggle and `rtcwake -m freeze` tests, and SSH timed out first. Cause not proven: after the forced reboot, `/sys/fs/pstore`, `dmesg` and `/var/log/dmesg` are root-only and `sudo` needs a password, so no panic log was read. The prime suspects are `rtcwake` s2idle with ath10k ("could not suspend target (-108)") and toggling `wlan0` while it was connecting. Rules until proven safe: suspend and Wi-Fi power-save stay off by default, nothing in the repo triggers them, test only with the phone plugged in, and never toggle `wlan0` blindly.

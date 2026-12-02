# Testing

## Alfred evaluation

`scripts/alfred_eval.py` (on the Mac) sends each request in `tests/alfred_cases.json` to Alfred's `ask` action
over D-Bus, the same path a summon takes after transcription, so no speech is needed. It reads Alfred's lines in
~/.local/state/phoneos-v2.log until `summon reply` (60 s at most) and scores the first `tool <name> <args> on <App>`
against the case: the tool name (null: no tool may be called) and each expected argument as a case-insensitive
substring. It prints a table (ok, BAD: right tool wrong args, FAIL), the pass rate and latency (ask to reply), notes
which brain answered (phone or home), and writes out/alfred-eval-<timestamp>.json.

    scripts/alfred_eval.py                  # every case except the dry ones
    scripts/alfred_eval.py --only music     # cases whose text contains "music"
    scripts/alfred_eval.py --all --min 0.9  # dry cases too; exit 1 below 90 %

Alfred must be running with the `ask` action deployed. The tools really run (music plays, volume changes, apps
open) and Alfred speaks each reply. Cases marked `"dry": true` (take_photo, new_note, wifi_off, join_wifi,
disconnect_wifi, disconnect_headphones, set_volume 0 or 100) are only sent with --all.

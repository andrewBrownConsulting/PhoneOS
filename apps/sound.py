import json
import subprocess
import sys
from pathlib import Path

SAVED = Path.home() / ".config/phoneos/eq.json"
CONF = Path.home() / ".config/pipewire/pipewire.conf.d/phoneos-eq.conf"
BANDS = [("bass", "Bass", "bq_lowshelf", 100), ("lowmid", "Low mid", "bq_peaking", 400), ("mid", "Mid", "bq_peaking", 1200),
         ("presence", "Presence", "bq_peaking", 3500), ("treble", "Treble", "bq_highshelf", 9000)]
OUTPUTS = [("speaker", "Speaker", 'node.name = "alsa_output.platform-sound.HiFi__Speaker__sink"'),
           ("wired", "Wired headphones", 'node.name = "alsa_output.platform-sound.HiFi__Headphones__sink"'),
           ("bluetooth", "Bluetooth headphones", 'device.api = "bluez5" media.class = "Audio/Sink"')]
TUNING = {"speaker": [("rumble", "bq_highpass", 200, 0, 0.707), ("body", "bq_peaking", 500, 3, 1.0), ("harsh", "bq_peaking", 6200, -11, 1.4), ("hiss", "bq_peaking", 9000, -6, 1.2)]}
LIMIT = 12


def load():
    saved = json.loads(SAVED.read_text()) if SAVED.exists() else {}
    return {key: {band: saved.get(key, {}).get(band, 0) for band, *_ in BANDS} for key, *_ in OUTPUTS}


def save(gains):
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    SAVED.write_text(json.dumps(gains))
    write_conf(gains)


def conf(gains):
    chains = []
    for key, name, target in OUTPUTS:
        nodes = [(n, label, freq, gain, q) for n, label, freq, gain, q in TUNING.get(key, [])] + [(band, label, freq, gains[key][band], 0.9) for band, _, label, freq in BANDS]
        graph = "\n".join(f'{{ type = builtin name = {n} label = {label} control = {{ "Freq" = {freq}.0 "Q" = {q} "Gain" = {float(gain)} }} }}' for n, label, freq, gain, q in nodes)
        links = "\n".join(f'{{ output = "{a[0]}:Out" input = "{b[0]}:In" }}' for a, b in zip(nodes, nodes[1:]))
        chains.append(f"""{{ name = libpipewire-module-filter-chain args = {{
node.description = "{name} EQ" media.name = "{name} EQ"
filter.graph = {{ nodes = [ {graph} ] links = [ {links} ] }}
audio.channels = 2 audio.position = [ FL FR ]
capture.props = {{ node.name = "effect_input.eq_{key}" media.class = Audio/Sink filter.smart = true filter.smart.name = "eq-{key}" filter.smart.target = {{ {target} }} }}
playback.props = {{ node.name = "effect_output.eq_{key}" node.passive = true }}
}} }}""")
    return "context.modules = [\n" + "\n".join(chains) + "\n]\n"


def write_conf(gains):
    text = conf(gains)
    if CONF.exists() and CONF.read_text() == text:
        return False
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(text)
    return True


def apply(key, band, gain):
    subprocess.Popen(["pw-cli", "set-param", f"effect_input.eq_{key}", "Props", f'{{ params = [ "{band}:Gain" {float(gain)} ] }}'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def current():
    sink = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True).stdout
    return "bluetooth" if sink.startswith("bluez") else "wired" if "Headphones" in sink else "speaker"


if __name__ == "__main__" and write_conf(load()) and "--restart" in sys.argv:
    for service in ("pipewire", "wireplumber", "pipewire-pulse"):
        subprocess.run(["rc-service", "--user", "-q", service, "restart"])

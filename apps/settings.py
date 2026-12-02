import json
import sys
from pathlib import Path

import gi

gi.require_version("Gst", "1.0")
from phoneos import HERE, U, App, log, open_app
from gi.repository import GLib, Gst, Gtk

VOICE = Path.home() / "Voice"
LINES = [line.strip() for line in Path(HERE, "voice-lines.txt").read_text().splitlines() if line.strip()]
RECORD = "pulsesrc ! audioconvert ! audioresample ! audio/x-raw,rate=16000,channels=1,format=S16LE ! wavenc ! filesink location={}"
MIN_BYTES = 16000 * 2 * 0.8
CSS = f"""
.heading {{ font-size: {32 * U}px; font-weight: 700; margin: {16 * U}px {24 * U}px 0; }}
.count {{ color: #9a9aa8; font-size: {14 * U}px; margin: {4 * U}px {24 * U}px; }}
.line {{ font-size: {28 * U}px; font-weight: 700; margin: {48 * U}px {24 * U}px {24 * U}px; }}
.line.done {{ color: #4ade80; }}
.status {{ color: #9a9aa8; font-size: {16 * U}px; margin: 0 {24 * U}px; }}
"""


class Settings(App):
    name = "Settings"
    css = CSS

    def build(self):
        Gst.init(None)
        VOICE.mkdir(exist_ok=True)
        self.recorder, self.listening = None, False
        self.count = Gtk.Label(xalign=0, css_classes=["count"])
        self.learned = Gtk.Label(xalign=0, wrap=True, css_classes=["count"])
        self.line = Gtk.Label(xalign=0, wrap=True, css_classes=["line"])
        self.status = Gtk.Label(xalign=0, wrap=True, css_classes=["status"])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (Gtk.Label(label="Train my voice", xalign=0, css_classes=["heading"]), self.count, self.learned, self.line, self.status):
            box.append(widget)
        self.at = next((i for i in range(len(LINES)) if not self.clip(i).exists()), 0)
        self.show_line("Hold the Pad and read this aloud")
        return box

    def clip(self, at):
        return VOICE / f"{at + 1:03}.wav"

    def show_line(self, status):
        done = sum(self.clip(i).exists() for i in range(len(LINES)))
        self.count.set_label(f"Line {self.at + 1} of {len(LINES)}  ·  {done} read")
        self.line.set_label(LINES[self.at])
        (self.line.add_css_class if self.clip(self.at).exists() else self.line.remove_css_class)("done")
        self.status.set_label(status)
        learned = json.loads((VOICE / "learned.json").read_text()) if (VOICE / "learned.json").exists() else None
        self.learned.set_label(f"Heard you right {learned['right']:.0%} of the time  ·  learned from {learned['clips']} clips  ·  {learned['when']}" if learned and learned['right'] is not None else "Alfred keeps what he hears and learns your voice each night")
        if self.listening:
            return self.hint(label="Listening", **{"class": "listen", "edges": "0"})
        self.hint(hold="audio-input-microphone-symbolic", left="go-previous-symbolic" if self.at else "", right="go-next-symbolic" if self.at < len(LINES) - 1 else "")

    def gesture(self, gesture):
        if gesture == "back" and not self.recorder:
            open_app("org.phoneos.Home")
        elif gesture == "hold" and not self.recorder:
            self.record()
        elif gesture in ("hold-end", "hold-cancel") and self.recorder:
            self.finish(gesture == "hold-end")
        elif gesture in ("left", "right") and not self.recorder:
            self.at = min(max(self.at + (1 if gesture == "right" else -1), 0), len(LINES) - 1)
            self.show_line("Read it again to replace it" if self.clip(self.at).exists() else "Hold the Pad and read this aloud")

    def record(self):
        self.taking = VOICE / "taking.wav"
        self.recorder = Gst.parse_launch(RECORD.format(self.taking))
        self.recorder.set_state(Gst.State.PLAYING)
        self.listening = True
        self.show_line("Listening… let go when you've finished")

    def finish(self, keep):
        recorder, self.recorder, self.listening = self.recorder, None, False
        recorder.send_event(Gst.Event.new_eos())
        recorder.get_bus().timed_pop_filtered(2 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        recorder.set_state(Gst.State.NULL)
        if not keep or self.taking.stat().st_size < MIN_BYTES:
            self.taking.unlink(missing_ok=True)
            return self.show_line("Cancelled" if not keep else "Too short, hold the Pad and read it again")
        self.taking.replace(self.clip(self.at))
        self.clip(self.at).with_suffix(".txt").write_text(LINES[self.at] + "\n")
        log(f"voice line {self.at + 1} saved")
        following = next((i for i in range(self.at + 1, len(LINES)) if not self.clip(i).exists()), None)
        if following is None:
            return self.show_line("All read. Alfred learns from everything he hears from now on")
        self.at = following
        self.show_line("Saved. Next one")

    def shown(self, active):
        if not active and self.recorder:
            self.finish(False)


Settings().run(sys.argv)

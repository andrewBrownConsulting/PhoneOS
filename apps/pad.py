import json
import math
import subprocess
import time

from phoneos import SCREEN, U, band, log, open_app, style
from gi.repository import Gio, GLib, Gtk

HOLD_MS, STILL, MOVE, EDGE, NOTCH, FAST = 400, 3 * U, 12 * U, 52 * U, 26 * U, 0.3 * U
DEFAULT = {"up": "Back", "down": "Home"}
HINTS = {"up": "ˆ {}", "down": "ˇ {}", "left": "‹ {}", "right": "{} ›", "tap": "{}", "hold": "Hold: {}"}
CSS = f"""
.pad {{ background: #16161e; border: 1px solid #23232e; border-radius: {32 * U}px; margin: {8 * U}px; }}
.pad.rec {{ background: #2a1216; border-color: #ef4444; }}
.hint {{ color: #5a5a70; font-size: {12 * U}px; margin: {10 * U}px {16 * U}px; }}
.ring {{ border: {U}px solid #23232e; border-radius: 999px; padding: {12 * U}px; margin: {4 * U}px; }}
.dot {{ background: #34344a; border-radius: 999px; min-width: {10 * U}px; min-height: {10 * U}px; }}
.rec .dot {{ background: #ef4444; min-width: {16 * U}px; min-height: {16 * U}px; }}
.rec .ring {{ border-color: transparent; }}
.label {{ font-size: {28 * U}px; font-weight: 700; font-feature-settings: "tnum"; }}
"""


class Pad:
    def __init__(self):
        style(CSS)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.hints = {key: Gtk.Label(css_classes=["hint"]) for key in HINTS}
        self.label = Gtk.Label(css_classes=["label"])
        ring = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["ring"])
        ring.append(Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["dot"]))
        middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (ring, self.label, self.hints["tap"], self.hints["hold"]):
            middle.append(widget)
        row = Gtk.CenterBox(start_widget=self.hints["left"], center_widget=middle, end_widget=self.hints["right"])
        self.pad = Gtk.CenterBox(orientation=Gtk.Orientation.VERTICAL, css_classes=["pad"])
        self.pad.set_start_widget(self.hints["up"])
        self.pad.set_center_widget(row)
        self.pad.set_end_widget(self.hints["down"])
        self.win = band(self.pad, "bottom", SCREEN.height // 3)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        drag.connect("drag-end", self.end)
        self.win.add_controller(drag)
        self.group, self.timer = None, 0
        self.show({})
        events = Gio.Subprocess.new(["swaymsg", "-m", "-t", "subscribe", '["window"]'], Gio.SubprocessFlags.STDOUT_PIPE)
        self.events = Gio.DataInputStream.new(events.get_stdout_pipe())
        self.read()
        self.follow(focused())

    def read(self):
        self.events.read_line_async(GLib.PRIORITY_DEFAULT, None, self.event)

    def event(self, stream, result):
        line, _ = stream.read_line_finish_utf8(result)
        if line is None:
            return
        event = json.loads(line)
        if event["change"] == "focus":
            self.follow(event["container"].get("app_id"))
        self.read()

    def follow(self, app_id):
        log(f"focus {app_id}")
        self.group = app_id and Gio.DBusActionGroup.get(self.bus, app_id, "/" + app_id.replace(".", "/"))
        self.show({})
        if self.group:
            self.group.connect("action-added", lambda group, name: self.changed(group, name))
            self.group.connect("action-state-changed", lambda group, name, _: self.changed(group, name))
            self.group.list_actions()
        return self.group

    def changed(self, group, name):
        if group is self.group and name == "pad-state":
            self.show(group.get_action_state(name).unpack())

    def show(self, state):
        self.state = {**DEFAULT, **state}
        for key, text in HINTS.items():
            value = self.state.get(key, "")
            self.hints[key].set_label(text.format(value))
            self.hints[key].set_opacity(1 if value else 0)
        self.label.set_label(self.state.get("label", ""))
        self.label.set_visible(bool(self.label.get_label()))
        self.pad.set_css_classes(["pad", *self.state.get("class", "").split()])

    def send(self, gesture):
        log(f"send {gesture}")
        if gesture == "home":
            open_app("org.phoneos.Home")
        elif self.group or self.follow(focused()):
            self.group.activate_action("pad", GLib.Variant("s", gesture))

    def begin(self, gesture, x, y):
        self.x, self.y, self.rest, self.mode = x, y, None, None
        self.timer = GLib.timeout_add(HOLD_MS, self.held)

    def held(self):
        self.timer, self.mode, self.inside = 0, "hold", True
        self.send("hold")
        return False

    def stop_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def update(self, gesture, dx, dy):
        if self.mode == "hold":
            x, y = self.x + dx, self.y + dy
            inside = 0 <= x < self.win.get_width() and 0 <= y < self.win.get_height()
            if inside != self.inside:
                self.inside = inside
                self.send("hold-in" if inside else "hold-out")
        elif self.mode == "drag":
            for axis, back, forth in ((0, "left", "right"), (1, "up", "down")):
                steps = int(((dx, dy)[axis] - self.origin[axis]) / NOTCH)
                self.origin[axis] += steps * NOTCH
                for _ in range(abs(steps)):
                    self.send(f"drag-{back if steps < 0 else forth}")
        elif (moved := math.hypot(dx, dy)) > MOVE:
            self.stop_timer()
            fast = not self.rest or moved - self.rest[1] > FAST * (time.monotonic() - self.rest[0]) * 1000
            self.mode, self.origin = "swipe" if fast else "drag", [dx, dy]
        elif moved < STILL or not self.rest:
            self.rest = time.monotonic(), moved

    def end(self, gesture, dx, dy):
        self.stop_timer()
        if self.mode == "hold":
            self.send("hold-end" if self.inside else "hold-cancel")
        elif self.mode == "drag":
            self.send("drag-end")
        elif self.mode == "swipe":
            self.send(direction(dx, dy))
        else:
            self.send(self.edge())

    def edge(self):
        w, h = self.win.get_width(), self.win.get_height()
        near = min((self.x, "left"), (w - self.x, "right"), (self.y, "back"), (h - self.y, "home"))
        return near[1] if self.state.get("edges") != "0" and near[0] < EDGE else "tap"


def focused(node=None):
    node = node or json.loads(subprocess.run(["swaymsg", "-r", "-t", "get_tree"], capture_output=True).stdout)
    if node.get("focused"):
        return node.get("app_id")
    return next(filter(None, map(focused, node["nodes"] + node["floating_nodes"])), None)


def direction(dx, dy):
    if abs(dx) > abs(dy):
        return "left" if dx < 0 else "right"
    return "back" if dy < 0 else "home"


Pad()
GLib.MainLoop().run()

import json
import math
from pathlib import Path
import subprocess
import time

from phoneos import SCREEN, U, band, log, open_app, style

from gi.repository import Gio, GLib, Gtk, Pango

STILL, MOVE, EDGE, NOTCH = 3 * U, 12 * U, 52 * U, 26 * U
TUNING = Path.home() / ".config/phoneos/gestures.json"
REPORT = Path.home() / ".cache/phoneos/last-gesture"
TUNE = {"swipe_speed": 0.35, "decide": 30, "wheel_arm_ms": 250, "hold_ms": 400, "wheel_step": 30, "deadzone": 20}
DECAY, STOP_SPEED, TRAIL = 0.998, 0.05 * U, 0.1
BAR = int(36 * U)
CARET = 8 * U
CONFIRM_S = 1.0
SPIN_S, TAIL, SEGMENTS = 1.2, 0.35, 24
TAP_WAIT_MS = 250
WHEEL_FAST, SEGMENT = math.radians(360), 6 * U
WHEEL_PAUSE, WHEEL_RAMP_S, WHEEL_MOST, WHEEL_DRAGS, SHARP, SMOOTH = 0.35, 5, 250, 6, math.radians(90), 0.35
DEFAULT = {}
HINTS = ("up", "down", "left", "right", "tap", "hold")
CSS = f"""
.pad {{ background: #16161e; border: 1px solid #23232e; border-radius: {32 * U}px; margin: {8 * U}px; }}
.side {{ margin: {8 * U}px; }}
.key {{ background: #20202c; border: 1px solid #2a2a38; border-radius: {24 * U}px; min-width: {70 * U}px; padding: 0; -gtk-icon-size: {24 * U}px; color: #8a8aa0; box-shadow: none; }}
.key:active {{ background: #2a2a38; }}
.pad.joined {{ border-top-left-radius: 0; border-top-right-radius: 0; border-top-color: #2a2a38; }}
.sheet {{ background: #1c1c28; border: 1px solid #2a2a38; border-bottom: none; border-radius: {32 * U}px {32 * U}px 0 0; padding: {8 * U}px {24 * U}px {14 * U}px; }}
.grip {{ margin-bottom: {12 * U}px; }}
.head {{ margin-bottom: {10 * U}px; }}
.voice {{ color: #3b82f6; -gtk-icon-size: {16 * U}px; }}
.who {{ color: #b4b4c4; font-weight: 700; letter-spacing: 0.06em; font-size: {12 * U}px; }}
.asked {{ color: #9a9aa8; font-size: {12 * U}px; }}
.sheet scrolledwindow {{ background: none; }}
.reply {{ color: #e8e8ee; font-size: {17 * U}px; line-height: 1.4; }}
window.floating {{ background: none; }}
.pad.glide {{ border-color: #34344a; }}
.pad.rec {{ background: #2a1216; border-color: #ef4444; }}
.pad.listen {{ background: #2a2010; border-color: #f59e0b; }}
.pad.loading {{ background: #0f2418; border-color: #14532d; }}
.loading .dot {{ background: #22c55e; }}
.loading .ring {{ border-color: #14532d; }}
.listen .dot {{ background: #f59e0b; min-width: {16 * U}px; min-height: {16 * U}px; }}
.listen .ring {{ border-color: transparent; }}
.hint {{ color: #5a5a70; -gtk-icon-size: {20 * U}px; margin: {12 * U}px {18 * U}px; }}
.ring {{ border: {U}px solid #23232e; border-radius: 999px; padding: {12 * U}px; margin: {4 * U}px; }}
.ring .hint {{ color: #8a8aa0; -gtk-icon-size: {22 * U}px; margin: 0; }}
.held {{ border: {U}px dashed #34344a; border-radius: 999px; padding: {7 * U}px; margin-top: {10 * U}px; }}
.held .hint {{ -gtk-icon-size: {16 * U}px; margin: 0; }}
.dot {{ background: #34344a; border-radius: 999px; min-width: {10 * U}px; min-height: {10 * U}px; }}
.rec .dot {{ background: #ef4444; min-width: {16 * U}px; min-height: {16 * U}px; }}
.rec .ring {{ border-color: transparent; }}

.keybar {{ background: #16161e; }}
.handle {{ background: #3a3a48; border-radius: 999px; min-width: {36 * U}px; min-height: {4 * U}px; }}
.text {{ color: #e8e8ee; font-size: {16 * U}px; margin: {8 * U}px {24 * U}px 0; }}
.label {{ font-size: {28 * U}px; font-weight: 700; font-feature-settings: "tnum"; }}
"""


class Pad:
    def __init__(self):
        style(CSS)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.summon, self.app_state = {}, {}
        self.hints = {key: Gtk.Image(css_classes=["hint"]) for key in HINTS}
        self.label = Gtk.Label(css_classes=["label"])
        self.text = Gtk.Label(css_classes=["text"], wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=30, lines=4, ellipsize=Pango.EllipsizeMode.END)
        ring = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["ring"])
        self.centre = ring
        self.dot = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["dot"])
        ring.append(self.dot)
        ring.append(self.hints["tap"])
        self.holdring = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["held"])
        self.holdring.append(self.hints["hold"])
        self.below = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, can_target=False)
        for widget in (self.label, self.text, self.holdring):
            self.below.append(widget)
        row = Gtk.CenterBox(start_widget=self.hints["left"], center_widget=ring, end_widget=self.hints["right"])
        zones = Gtk.CenterBox(orientation=Gtk.Orientation.VERTICAL, css_classes=["zones"])
        zones.set_start_widget(self.hints["up"])
        zones.set_center_widget(row)
        zones.set_end_widget(self.hints["down"])
        overlay = Gtk.Overlay(child=zones, hexpand=True)
        overlay.add_overlay(self.below)
        overlay.connect("get-child-position", self.place)
        self.area = overlay
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=int(8 * U), css_classes=["side"])
        for icon, gesture in (("go-home-symbolic", "home"), ("go-previous-symbolic", "back")):
            key = Gtk.Button(icon_name=icon, vexpand=True, css_classes=["key"])
            key.connect("clicked", lambda _, g=gesture: self.send(g))
            side.append(key)
        self.pad = Gtk.Box(css_classes=["pad"])
        self.pad.append(side)
        self.pad.append(overlay)
        self.ring = Gtk.DrawingArea(can_target=False, hexpand=True, vexpand=True)
        self.ring.set_draw_func(self.draw)
        self.progress = 0
        shell = Gtk.Overlay(child=self.pad)
        shell.add_overlay(self.ring)
        self.win = band(shell, "bottom", SCREEN.height // 3)
        self.build_sheet()
        handle = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["handle"])
        self.keybar = band(Gtk.Box(css_classes=["keybar"], hexpand=True, vexpand=True), "bottom", BAR, "BOTTOM", False)
        self.keybar.get_child().append(Gtk.Box(hexpand=True))
        self.keybar.get_child().append(handle)
        self.keybar.get_child().append(Gtk.Box(hexpand=True))
        pull = Gtk.GestureDrag()
        pull.connect("drag-begin", self.grabbed)
        pull.connect("drag-update", self.slid)
        pull.connect("drag-end", self.pulled)
        self.keybar.add_controller(pull)
        self.bus.signal_subscribe("sm.puri.OSK0", "org.freedesktop.DBus.Properties", "PropertiesChanged", "/sm/puri/OSK0", None, 0, self.keyboard)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        drag.connect("drag-end", self.end)
        overlay.add_controller(drag)
        self.group, self.timer, self.glider, self.filler, self.spinner, self.tapper = None, 0, 0, 0, 0, 0
        self.mode, self.turn, self.dial_turn, self.speed = None, 0.0, 0.0, 0.0
        self.tune()
        self.tuning = Gio.File.new_for_path(str(TUNING)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.tuning.connect("changed", self.tune)
        self.show({})
        events = Gio.Subprocess.new(["swaymsg", "-m", "-t", "subscribe", '["window"]'], Gio.SubprocessFlags.STDOUT_PIPE)
        self.events = Gio.DataInputStream.new(events.get_stdout_pipe())
        self.read()
        self.bus.signal_subscribe("org.phoneos.Alfred", "org.gtk.Actions", "Changed", "/org/phoneos/Alfred", None, 0, self.summoned)
        self.follow(focused())

    def keyboard(self, *signal):
        shown = signal[-1].unpack()[1].get("Visible")
        if shown is not None:
            log(f"keyboard {shown}")
            self.win.set_visible(not shown)
            self.keybar.set_visible(shown)

    def place(self, overlay, widget, box):
        if widget is not self.below:
            return False
        width = overlay.get_width() - int(32 * U)
        height = widget.measure(Gtk.Orientation.VERTICAL, width)[1]
        top = (overlay.get_height() + self.centre.measure(Gtk.Orientation.VERTICAL, -1)[1]) // 2
        box.x, box.y, box.width, box.height = int(16 * U), top, width, max(min(height, overlay.get_height() - top), 0)
        return True

    def grabbed(self, *_):
        self.pull_at, self.caret_x = time.monotonic(), None

    def slid(self, gesture, dx, dy):
        if self.caret_x is None:
            if abs(dx) <= MOVE or abs(dx) <= abs(dy):
                return
            self.caret_x = dx
        steps = int((dx - self.caret_x) / CARET)
        if steps:
            self.caret_x += steps * CARET
            self.send(f"cursor:{steps}")

    def pulled(self, gesture, dx, dy):
        if self.caret_x is not None or abs(dy) <= MOVE or abs(dy) <= abs(dx):
            return
        log("keyboard dismissed")
        self.bus.call("sm.puri.OSK0", "/sm/puri/OSK0", "sm.puri.OSK0", "SetVisible", GLib.Variant("(b)", (False,)), None, 0, -1, None, None)
        quick = -dy / max((time.monotonic() - self.pull_at) * 1000, 1) / U > TUNE["swipe_speed"]
        if dy < 0 and (quick or -dy > SCREEN.height / 3):
            self.send("home" if -dy > SCREEN.height / 3 else "back")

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

    def build_sheet(self):
        from gi.repository import Gtk4LayerShell as Layer

        self.asked = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["asked"])
        head = Gtk.Box(spacing=int(8 * U), css_classes=["head"])
        head.append(Gtk.Image(icon_name="audio-volume-high-symbolic", css_classes=["voice"]))
        head.append(Gtk.Label(label="ALFRED", css_classes=["who"]))
        head.append(self.asked)
        self.reply = Gtk.Label(wrap=True, max_width_chars=10, xalign=0, yalign=0, css_classes=["reply"])
        room = SCREEN.height - SCREEN.height // 3 + 8 * U - 48 * U - 72 * U
        self.scroller = Gtk.ScrolledWindow(child=self.reply, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=int(room))
        sheet = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, width_request=int(SCREEN.width - 16 * U), css_classes=["sheet"])
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        top.append(Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["handle", "grip"]))
        top.append(head)
        pull = Gtk.GestureDrag()
        pull.connect("drag-end", self.pulled_sheet)
        top.add_controller(pull)
        sheet.append(top)
        sheet.append(self.scroller)
        self.rim = Gtk.DrawingArea(can_target=False)
        self.rim.set_draw_func(self.draw_edge)
        framed = Gtk.Overlay(child=sheet)
        framed.add_overlay(self.rim)
        self.sheet = band(framed, "bottom", -1, show=False, exclusive=False)
        self.sheet.add_css_class("floating")
        Layer.set_margin(self.sheet, Layer.Edge.BOTTOM, SCREEN.height // 3 - int(8 * U))
        for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT):
            Layer.set_anchor(self.sheet, edge, False)
        self.draining, self.left = 0, 0

    def pulled_sheet(self, gesture, dx, dy):
        if dy > MOVE and dy > abs(dx) or math.hypot(dx, dy) < MOVE:
            self.alfred("dismiss")

    def summoned(self, *signal):
        changed = signal[-1].unpack()[2]
        if "summon-state" in changed:
            self.summon = changed["summon-state"]
            self.show()
            self.open_sheet()

    def open_sheet(self):
        shown = bool(self.summon.get("sheet"))
        if shown:
            if self.reply.get_label() != self.summon.get("text", ""):
                self.reply.set_label(self.summon.get("text", ""))
                self.scroller.get_vadjustment().set_value(0)
            asked = self.summon.get("asked", "")
            self.asked.set_label(f"· “{asked}”" if asked else "")
            self.drain_for(float(self.summon.get("close", 0)))
        else:
            self.drain_for(0)
        if shown != self.sheet.get_visible():
            self.sheet.set_visible(shown)
        (self.pad.add_css_class if shown else self.pad.remove_css_class)("joined")

    def drain_for(self, seconds):
        if self.draining:
            self.ring.remove_tick_callback(self.draining)
            self.draining = 0
        self.left = 1 if seconds > 0 else 0
        self.ring.queue_draw()
        self.rim.queue_draw()
        if seconds > 0:
            self.drain_end, self.drain_s = time.monotonic() + seconds, seconds
            self.draining = self.ring.add_tick_callback(self.drained)

    def drained(self, *_):
        self.left = max(self.drain_end - time.monotonic(), 0) / self.drain_s
        self.ring.queue_draw()
        self.rim.queue_draw()
        if self.left:
            return True
        self.draining = 0
        return False

    def scroll(self, gesture):
        adj = self.scroller.get_vadjustment()
        adj.set_value(adj.get_value() + (NOTCH if gesture == "drag-down" else -NOTCH))
        self.alfred("keep")
        if self.draining:
            self.drain_for(self.drain_s)

    def alfred(self, what):
        self.bus.call("org.phoneos.Alfred", "/org/phoneos/Alfred", "org.gtk.Actions", "Activate", GLib.Variant("(sava{sv})", ("summon", [GLib.Variant("s", what)], {})), None, 0, -1, None, None)

    def changed(self, group, name):
        if group is self.group and name == "pad-state":
            self.show(group.get_action_state(name).unpack())

    def show(self, state=None):
        if state is not None:
            self.app_state = state
        self.state = {**DEFAULT, **(self.summon or self.app_state)}
        for key in HINTS:
            value = self.state.get(key, "")
            self.hints[key].set_from_icon_name(value or None)
            holder = self.holdring if key == "hold" else self.hints[key]
            holder.set_opacity(1 if value else 0)
            holder.set_visible(bool(value) or key != "tap")
        self.dot.set_visible(not self.state.get("tap"))
        self.label.set_label(self.state.get("label", ""))
        self.label.set_visible(bool(self.label.get_label()))
        self.text.set_label("" if self.state.get("sheet") else self.state.get("text", ""))
        self.text.set_visible(bool(self.text.get_label()))
        self.text.set_lines(3 if self.label.get_visible() else 4)
        self.pad.set_css_classes(["pad", *self.state.get("class", "").split(), *["glide"] * bool(self.glider)])
        loading = "loading" in self.state.get("class", "").split()
        if loading and not self.spinner:
            self.spinner = self.ring.add_tick_callback(lambda *_: self.ring.queue_draw() or True)
        elif not loading and self.spinner:
            self.ring.remove_tick_callback(self.spinner)
            self.spinner = 0
            self.ring.queue_draw()

    def send(self, gesture):
        log(f"send {gesture}")
        if self.state.get("test") and gesture != "home":
            if self.mode in (None, "hold") and not gesture.startswith(("drag", "wheel", "slide", "pan", "zoom")):
                self.report(f"{gesture} · drift {self.drift / U:.1f} units" if gesture in ("tap", "hold-end") else gesture)
            return
        if self.summon:
            if gesture.startswith(("drag", "wheel", "slide", "pan", "zoom")):
                return self.scroll(gesture) if self.summon.get("sheet") and gesture in ("drag-up", "drag-down") else None
            return self.alfred("cancel" if gesture == "back" else "dismiss")
        if gesture == "home":
            open_app("org.phoneos.Home")
        elif self.group or self.follow(focused()):
            self.group.activate_action("pad", GLib.Variant("s", gesture))

    def begin(self, gesture, x, y):
        self.stop_glide()
        self.x, self.y, self.rest, self.mode, self.trail = x, y, None, None, []
        self.turn, self.heading, self.anchor, self.sharp, self.path, self.drift = 0.0, None, (0.0, 0.0), False, 0.0, 0.0
        self.wheelable = bool(self.state.get("navigate") or self.state.get("wheel"))
        self.second = bool(self.tapper)
        if self.tapper:
            GLib.source_remove(self.tapper)
            self.tapper = 0
        wheel = self.state.get("navigate") or self.state.get("wheel")
        self.timer = GLib.timeout_add(TUNE["wheel_arm_ms"], self.start_wheel) if wheel else GLib.timeout_add(TUNE["hold_ms"], self.held)

    def held(self):
        self.timer, self.mode, self.inside = 0, "hold", True
        self.report(f"hold after {TUNE['hold_ms']} ms")
        if self.state.get("confirm"):
            self.mode, self.confirm_at = "confirm", time.monotonic()
            self.filler = self.win.add_tick_callback(lambda *_: self.fill())
        else:
            self.send("hold")
        return False

    def fill(self):
        self.progress = min((time.monotonic() - self.confirm_at) / CONFIRM_S, 1)
        self.ring.queue_draw()
        if self.progress < 1:
            return True
        self.mode, self.filler = "cancelled", 0
        self.send("hold")
        GLib.timeout_add(150, self.unfill)
        return False

    def unfill(self):
        if self.filler:
            self.win.remove_tick_callback(self.filler)
            self.filler = 0
        self.progress = 0
        self.ring.queue_draw()
        return False

    def draw(self, area, cr, w, h):
        if self.mode == "wheel":
            ok, zone = self.area.compute_bounds(area)
            x, y, w, h = (zone.get_x(), zone.get_y(), zone.get_width(), zone.get_height()) if ok else (0, 0, w, h)
            cx, cy, radius = x + w / 2, y + h / 2, min(w, h) * 0.36
            spin = self.turn - self.dial_turn
            cr.set_source_rgba(0.110, 0.110, 0.149, 0.9)
            cr.set_line_width(14 * U)
            cr.arc(cx, cy, radius, 0, 2 * math.pi)
            cr.stroke()
            step = math.radians(TUNE["wheel_step"])
            ticks = [(k * math.pi / 30, False) for k in range(60)] + [(k * step, True) for k in range(int(2 * math.pi / step))]
            for angle, major in ticks:
                a = spin + angle - math.pi / 2
                inner = radius - (9 if major else 6) * U
                cr.set_line_width((3 if major else 2) * U)
                cr.set_source_rgba(0.541, 0.541, 0.627, 0.9 if major else 0.5)
                cr.move_to(cx + inner * math.cos(a), cy + inner * math.sin(a))
                cr.line_to(cx + (radius + 6 * U) * math.cos(a), cy + (radius + 6 * U) * math.sin(a))
                cr.stroke()
            a = spin - math.pi / 2
            cr.set_source_rgb(0.231, 0.510, 0.965)
            tip, base = radius - 9 * U, radius + 7 * U
            cr.move_to(cx + tip * math.cos(a), cy + tip * math.sin(a))
            for side in (-0.09, 0.09):
                cr.line_to(cx + base * math.cos(a + side), cy + base * math.sin(a + side))
            cr.close_path()
            cr.fill()
            cr.set_source_rgb(0.910, 0.910, 0.933)
            cr.move_to(cx, cy - radius - 9 * U)
            cr.line_to(cx - 5 * U, cy - radius - 17 * U)
            cr.line_to(cx + 5 * U, cy - radius - 17 * U)
            cr.close_path()
            cr.fill()
            return
        if not self.progress and not self.spinner and not self.left:
            return
        perimeter = self.outline(cr, w, h)
        if self.left and not self.progress:
            return self.countdown(cr, perimeter)
        if self.progress:
            cr.set_source_rgb(0.973, 0.443, 0.443)
            cr.set_dash([self.progress * perimeter, perimeter])
            cr.stroke()
            return
        cr.set_line_cap(0)
        head = (time.monotonic() / SPIN_S % 1) * perimeter
        piece = TAIL * perimeter / SEGMENTS
        for i in range(SEGMENTS):
            cr.set_source_rgba(0.133, 0.773, 0.369, (1 - i / SEGMENTS) ** 2)
            cr.set_dash([piece, perimeter - piece], perimeter - (head - (i + 1) * piece) % perimeter)
            cr.stroke_preserve()
        cr.new_path()

    def outline(self, cr, w, h):
        m, r = 9.5 * U, 30.5 * U
        joined = self.pad.has_css_class("joined")
        l, t, rt, b = m, m - (self.rim.get_height() if joined else 0), w - m, h - m
        cr.move_to(w / 2, t)
        cr.arc(rt - r, t + r, r, -math.pi / 2, 0)
        cr.arc(rt - r, b - r, r, 0, math.pi / 2)
        cr.arc(l + r, b - r, r, math.pi / 2, math.pi)
        cr.arc(l + r, t + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.set_line_width(3 * U)
        cr.set_line_cap(1)
        return 2 * (rt - l) + 2 * (b - t) - 8 * r + 2 * math.pi * r

    def countdown(self, cr, perimeter):
        cr.set_source_rgb(0.231, 0.510, 0.965)
        cr.set_dash([self.left * perimeter, perimeter])
        cr.stroke()

    def draw_edge(self, area, cr, w, h):
        if not self.left:
            return
        cr.translate(-8 * U, h - 8 * U)
        self.countdown(cr, self.outline(cr, SCREEN.width, SCREEN.height // 3))

    def stop_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def update(self, gesture, dx, dy):
        self.drift = max(self.drift, math.hypot(dx, dy))
        if self.mode == "cancelled":
            return
        if self.mode == "wheel":
            return self.wheel(dx, dy)
        if self.mode in ("zoom", "pan"):
            w, h = self.area.get_width(), self.area.get_height()
            return self.send(f"zoom:{-dy / h:.4f}" if self.mode == "zoom" else f"pan:{dx:.1f}:{dy:.1f}")
        if self.mode == "confirm":
            x, y = self.x + dx, self.y + dy
            if not (0 <= x < self.area.get_width() and 0 <= y < self.area.get_height()):
                self.mode = "cancelled"
                self.unfill()
        elif self.mode == "slide":
            now = time.monotonic()
            self.trail = [s for s in self.trail if now - s[0] < TRAIL] + [(now, dx, dy)]
            self.send(f"slide:{dx / self.area.get_width():.4f}")
        elif self.mode == "hold":
            x, y = self.x + dx, self.y + dy
            inside = 0 <= x < self.area.get_width() and 0 <= y < self.area.get_height()
            if inside != self.inside:
                self.inside = inside
                self.send("hold-in" if inside else "hold-out")
        elif self.mode == "swipe":
            pass
        elif self.mode == "drag":
            now = time.monotonic()
            self.trail = [s for s in self.trail if now - s[0] < TRAIL] + [(now, dx, dy)]
            self.travel(dx, dy)
        elif self.wheelable and self.mode is None and math.hypot(dx, dy) <= TUNE["deadzone"] * U:
            if math.hypot(dx, dy) < STILL or not self.rest:
                self.rest = time.monotonic(), math.hypot(dx, dy)
            self.turning(dx, dy)
            if self.path > 1.5 * TUNE["deadzone"] * U:
                self.stop_timer()
                self.start_wheel()
        elif (moved := math.hypot(dx, dy)) > MOVE:
            self.stop_timer()
            if self.second:
                self.mode = "zoom"
                return
            if self.state.get("pan"):
                self.mode = "pan"
                return
            slide = self.state.get("slide")
            if slide == "1" and abs(dx) > abs(dy):
                self.mode = "slide"
                return
            if moved < TUNE["decide"] * U:
                return
            fast = self.fast(moved)
            if slide and abs(dx) > abs(dy) and not fast:
                self.mode = "slide"
                return
            self.mode, self.origin = "swipe" if fast else "drag", [0.0, 0.0]
            self.report(f"{'swipe ' + direction(dx, dy) if fast else 'scroll'} · {self.speed:.2f} units/ms (swipe above {TUNE['swipe_speed']:.2f})")
            if self.mode == "drag":
                self.travel(dx, dy)
        elif moved < STILL or not self.rest:
            self.rest = time.monotonic(), moved

    def end(self, gesture, dx, dy):
        self.stop_timer()
        if self.mode == "wheel":
            self.mode = None
            self.pad.remove_css_class("glide")
            self.ring.queue_draw()
            self.send("drag-end" if self.wheeled or math.hypot(dx, dy) > MOVE else "tap")
        elif self.mode in ("confirm", "cancelled"):
            self.unfill()
        elif self.mode == "hold":
            self.send("hold-end" if self.inside else "hold-cancel")
        elif self.mode == "slide":
            now, w = time.monotonic(), self.area.get_width()
            recent = [s for s in self.trail if now - s[0] < TRAIL]
            speed = (dx - recent[0][1]) / w / (now - recent[0][0]) if recent and now - recent[0][0] > 0.01 else 0
            flick = abs(speed) * w / 1000 / U > TUNE["swipe_speed"]
            self.send(f"slide-end:{dx / w:.4f}:{speed:.3f}:{int(flick)}")
        elif self.mode == "drag" and self.state.get("navigate"):
            self.send("drag-end")
        elif self.mode == "drag":
            self.fling(dx, dy)
        elif self.mode in ("zoom", "pan"):
            self.send(f"{self.mode}-end")
        elif self.mode is None and math.hypot(dx, dy) > MOVE and self.fast(math.hypot(dx, dy)):
            self.swipe(dx, dy)
            self.report(f"short swipe {direction(dx, dy)} · {self.speed:.2f} units/ms")
        elif self.mode == "swipe":
            self.swipe(dx, dy)
        elif self.mode is None and math.hypot(dx, dy) > MOVE:
            self.report(f"short scroll · {self.speed:.2f} units/ms")
            self.send("drag-end")
        elif self.edge() == "tap" and self.state.get("zoom") and not self.second:
            self.tapper = GLib.timeout_add(TAP_WAIT_MS, self.tapped)
        else:
            self.send(self.edge())

    def fast(self, moved):
        speed = (moved - self.rest[1]) / max((time.monotonic() - self.rest[0]) * 1000, 1) / U if self.rest else 99
        self.speed = speed
        return speed > TUNE["swipe_speed"]

    def report(self, text):
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(f"{time.monotonic():.3f} {text}")

    def tune(self, *_):
        try:
            TUNE.update(json.loads(TUNING.read_text()))
        except (OSError, ValueError):
            pass

    def swipe(self, dx, dy):
        way = direction(dx, dy)
        if self.state.get("navigate"):
            self.send(f"drag-{way}")
            return self.send("drag-end")
        self.send(way)

    def tapped(self):
        self.tapper = 0
        self.send("tap")
        return False

    def turning(self, dx, dy):
        ax, ay = self.anchor
        if math.hypot(dx - ax, dy - ay) < SEGMENT:
            return False
        self.path += math.hypot(dx - ax, dy - ay)
        heading = math.atan2(dy - ay, dx - ax)
        change = (heading - self.heading + math.pi) % (2 * math.pi) - math.pi if self.heading is not None else 0.0
        self.sharp = abs(change) > SHARP
        if not self.sharp:
            self.turn += change
        self.heading, self.anchor = heading, (dx, dy)
        return True

    def start_wheel(self):
        log("wheel armed")
        self.report(f"wheel armed after {TUNE['wheel_arm_ms']} ms")
        self.timer, self.wheeled = 0, False
        self.mode, self.wheel_base, self.wheel_at, self.wheel_dir, self.wheel_rate = "wheel", self.turn, time.monotonic(), 0, 0.0
        self.dial_turn = self.turn
        self.pad.add_css_class("glide")
        self.ring.queue_draw()
        return False

    def wheel(self, dx, dy):
        if not self.turning(dx, dy):
            return
        if self.sharp:
            self.wheel_base, self.wheel_at, self.wheel_dir, self.wheel_rate = self.turn, time.monotonic(), 0, 0.0
            return
        step = math.radians(TUNE["wheel_step"])
        steps = int((self.turn - self.wheel_base) / step)
        if steps:
            now, way = time.monotonic(), 1 if steps > 0 else -1
            fresh = way != self.wheel_dir or now - self.wheel_at > WHEEL_PAUSE
            if fresh:
                self.wheel_dir, self.wheel_run, self.wheel_rate = way, now, 0.0
            rate = abs(steps) * step / max(now - self.wheel_at, 0.001)
            self.wheel_rate = rate if not self.wheel_rate else self.wheel_rate + SMOOTH * (rate - self.wheel_rate)
            self.wheel_base, self.wheel_at = self.wheel_base + steps * step, now
            boost = 1 if fresh else (1 + (self.wheel_rate / WHEEL_FAST) ** 2) * 2 ** min(now - self.wheel_run, WHEEL_RAMP_S)
            count = abs(steps) * int(min(boost, WHEEL_MOST))
            self.wheeled = True
            self.report(f"wheel {'forward' if way > 0 else 'back'} {count}")
            if self.state.get("wheel"):
                self.send(f"wheel-{'next' if way > 0 else 'prev'}:{count}")
            else:
                for _ in range(min(count, abs(steps) * WHEEL_DRAGS)):
                    self.send("drag-down" if way > 0 else "drag-up")
        self.ring.queue_draw()

    def travel(self, dx, dy):
        for axis, back, forth in ((0, "left", "right"), (1, "up", "down")):
            steps = int(((dx, dy)[axis] - self.origin[axis]) / NOTCH)
            self.origin[axis] += steps * NOTCH
            for _ in range(abs(steps)):
                self.send(f"drag-{back if steps < 0 else forth}")

    def fling(self, dx, dy):
        now = time.monotonic()
        recent = [s for s in self.trail if now - s[0] < TRAIL]
        if not recent or now - recent[0][0] < 0.01:
            return self.send("drag-end")
        ms = (now - recent[0][0]) * 1000
        v = [(dx - recent[0][1]) / ms, (dy - recent[0][2]) / ms]
        v[abs(v[0]) > abs(v[1])] = 0
        if math.hypot(*v) < 2 * STOP_SPEED:
            return self.send("drag-end")
        self.pos, self.v, self.last = [dx, dy], v, now
        self.glider = self.win.add_tick_callback(lambda *_: self.glide())
        self.pad.add_css_class("glide")

    def glide(self):
        now = time.monotonic()
        ms, self.last = (now - self.last) * 1000, now
        self.pos = [p + v * ms for p, v in zip(self.pos, self.v)]
        self.v = [v * DECAY**ms for v in self.v]
        self.travel(*self.pos)
        if math.hypot(*self.v) > STOP_SPEED:
            return True
        self.glider = 0
        self.pad.remove_css_class("glide")
        self.send("drag-end")
        return False

    def stop_glide(self):
        if self.glider:
            self.win.remove_tick_callback(self.glider)
            self.glider = 0
            self.pad.remove_css_class("glide")
            self.send("drag-end")

    def edge(self):
        w, h = self.area.get_width(), self.area.get_height()
        near = min((self.x, "left"), (w - self.x, "right"), (self.y, "up"), (h - self.y, "down"))
        if self.state.get("edges") == "0" or self.state.get("navigate") or near[0] >= EDGE:
            return "tap"
        return f"tap-{near[1]}" if self.state.get("edgetaps") and near[1] in ("left", "right") else near[1]


def focused(node=None):
    node = node or json.loads(subprocess.run(["swaymsg", "-r", "-t", "get_tree"], capture_output=True).stdout)
    if node.get("focused"):
        return node.get("app_id")
    return next(filter(None, map(focused, node["nodes"] + node["floating_nodes"])), None)


def direction(dx, dy):
    if abs(dx) > abs(dy):
        return "left" if dx < 0 else "right"
    return "up" if dy < 0 else "down"


Pad()
GLib.MainLoop().run()

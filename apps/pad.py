import json
import math
import subprocess
import time

from phoneos import SCREEN, U, band, log, open_app, style

from gi.repository import Gio, GLib, Gtk

HOLD_MS, STILL, MOVE, EDGE, NOTCH, FAST = 400, 3 * U, 12 * U, 52 * U, 26 * U, 0.3 * U
DECAY, STOP_SPEED, TRAIL = 0.998, 0.05 * U, 0.1
BAR = int(36 * U)
CONFIRM_S = 1.0
SPIN_S, TAIL, SEGMENTS = 1.2, 0.35, 24
TAP_WAIT_MS = 250
WHEEL_START, WHEEL_STEP, WHEEL_FAST, SEGMENT, DECIDE = math.radians(25), math.radians(30), math.radians(360), 6 * U, 60 * U
WHEEL_PAUSE, WHEEL_RAMP_S, WHEEL_MOST, WHEEL_DRAGS, SHARP, SMOOTH = 0.35, 5, 250, 6, math.radians(90), 0.35
DEFAULT = {"up": "go-previous-symbolic"}
HINTS = ("up", "down", "left", "right", "tap", "hold")
CSS = f"""
.pad {{ background: #16161e; border: 1px solid #23232e; border-radius: {32 * U}px; margin: {8 * U}px; }}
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
        self.text = Gtk.Label(css_classes=["text"], wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=30)
        ring = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["ring"])
        self.dot = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["dot"])
        ring.append(self.dot)
        ring.append(self.hints["tap"])
        self.holdring = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["held"])
        self.holdring.append(self.hints["hold"])
        middle = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (ring, self.label, self.text, self.holdring):
            middle.append(widget)
        row = Gtk.CenterBox(start_widget=self.hints["left"], center_widget=middle, end_widget=self.hints["right"])
        self.pad = Gtk.CenterBox(orientation=Gtk.Orientation.VERTICAL, css_classes=["pad"])
        self.pad.set_start_widget(self.hints["up"])
        self.pad.set_center_widget(row)
        self.pad.set_end_widget(self.hints["down"])
        self.ring = Gtk.DrawingArea(can_target=False, hexpand=True, vexpand=True)
        self.ring.set_draw_func(self.draw)
        self.progress = 0
        overlay = Gtk.Overlay(child=self.pad)
        overlay.add_overlay(self.ring)
        self.win = band(overlay, "bottom", SCREEN.height // 3)
        handle = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["handle"])
        self.keybar = band(Gtk.Box(css_classes=["keybar"], hexpand=True, vexpand=True), "bottom", BAR, "BOTTOM", False)
        self.keybar.get_child().append(Gtk.Box(hexpand=True))
        self.keybar.get_child().append(handle)
        self.keybar.get_child().append(Gtk.Box(hexpand=True))
        pull = Gtk.GestureDrag()
        pull.connect("drag-end", self.pulled)
        self.keybar.add_controller(pull)
        self.bus.signal_subscribe("sm.puri.OSK0", "org.freedesktop.DBus.Properties", "PropertiesChanged", "/sm/puri/OSK0", None, 0, self.keyboard)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        drag.connect("drag-end", self.end)
        self.win.add_controller(drag)
        self.group, self.timer, self.glider, self.filler, self.spinner, self.tapper = None, 0, 0, 0, 0, 0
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

    def pulled(self, gesture, dx, dy):
        if dy > MOVE and dy > abs(dx):
            log("keyboard dismissed")
            self.bus.call("sm.puri.OSK0", "/sm/puri/OSK0", "sm.puri.OSK0", "SetVisible", GLib.Variant("(b)", (False,)), None, 0, -1, None, None)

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

    def summoned(self, *signal):
        changed = signal[-1].unpack()[2]
        if "summon-state" in changed:
            self.summon = changed["summon-state"]
            self.show()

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
            if key == "hold" and not value and self.state.get("navigate"):
                value = "view-list-bullet-symbolic"
                self.hints[key].set_from_icon_name(value)
            holder = self.holdring if key == "hold" else self.hints[key]
            holder.set_opacity(1 if value else 0)
            holder.set_visible(bool(value) or key != "tap")
        self.dot.set_visible(not self.state.get("tap"))
        self.label.set_label(self.state.get("label", ""))
        self.label.set_visible(bool(self.label.get_label()))
        self.text.set_label(self.state.get("text", ""))
        self.text.set_visible(bool(self.text.get_label()))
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
        if self.summon:
            what = "cancel" if gesture == "back" else "dismiss"
            return self.bus.call("org.phoneos.Alfred", "/org/phoneos/Alfred", "org.gtk.Actions", "Activate", GLib.Variant("(sava{sv})", ("summon", [GLib.Variant("s", what)], {})), None, 0, -1, None, None)
        if gesture == "home":
            open_app("org.phoneos.Home")
        elif self.group or self.follow(focused()):
            self.group.activate_action("pad", GLib.Variant("s", gesture))

    def begin(self, gesture, x, y):
        self.stop_glide()
        self.x, self.y, self.rest, self.mode, self.trail = x, y, None, None, []
        self.turn, self.heading, self.anchor, self.sharp, self.path = 0.0, None, (0.0, 0.0), False, 0.0
        self.points, self.dial, self.dial_start = [(x, y)], None, None
        self.second = bool(self.tapper)
        if self.tapper:
            GLib.source_remove(self.tapper)
            self.tapper = 0
        self.bottom = y > self.win.get_height() - EDGE
        self.timer = GLib.timeout_add(HOLD_MS, self.held)

    def held(self):
        self.timer, self.mode, self.inside = 0, "hold", True
        if self.state.get("navigate"):
            self.mode, self.origin = "navigate", [0.0, 0.0]
            self.pad.add_css_class("glide")
            self.send("navigate")
        elif self.state.get("confirm"):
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
        if self.mode == "wheel" and self.dial and self.dial_start is not None:
            cx, cy, radius = self.dial
            fx, fy = self.points[-1]
            cr.set_line_width(2 * U)
            cr.set_source_rgba(0.541, 0.541, 0.627, 0.35)
            cr.arc(cx, cy, radius, 0, 2 * math.pi)
            cr.stroke()
            for k in range(int(2 * math.pi / WHEEL_STEP)):
                a = self.dial_start + k * WHEEL_STEP
                inner = radius - (10 if k == 0 else 6) * U
                cr.set_source_rgba(0.541, 0.541, 0.627, 0.9 if k == 0 else 0.6)
                cr.move_to(cx + inner * math.cos(a), cy + inner * math.sin(a))
                cr.line_to(cx + radius * math.cos(a), cy + radius * math.sin(a))
                cr.stroke()
            swept = max(min(self.turn - self.dial_turn, 2 * math.pi), -2 * math.pi)
            cr.set_source_rgba(0.231, 0.510, 0.965, 0.8)
            cr.set_line_width(4 * U)
            (cr.arc if swept >= 0 else cr.arc_negative)(cx, cy, radius, self.dial_start, self.dial_start + swept)
            cr.stroke()
            cr.set_line_width(2 * U)
            cr.set_source_rgb(0.541, 0.541, 0.627)
            cr.move_to(cx, cy)
            cr.line_to(fx, fy)
            cr.stroke()
            cr.arc(cx, cy, 3 * U, 0, 2 * math.pi)
            cr.fill()
            cr.arc(fx, fy, 6 * U, 0, 2 * math.pi)
            cr.fill()
            return
        if not self.progress and not self.spinner:
            return
        m, r = 8 * U + 1, 32 * U - 1
        l, t, rt, b = m, m, w - m, h - m
        cr.move_to(w / 2, t)
        cr.arc(rt - r, t + r, r, -math.pi / 2, 0)
        cr.arc(rt - r, b - r, r, 0, math.pi / 2)
        cr.arc(l + r, b - r, r, math.pi / 2, math.pi)
        cr.arc(l + r, t + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        perimeter = 2 * (rt - l - 2 * r) + 2 * (b - t - 2 * r) + 2 * math.pi * r
        cr.set_line_width(3 * U)
        cr.set_line_cap(1)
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

    def stop_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def update(self, gesture, dx, dy):
        if self.mode == "cancelled":
            return
        if self.mode == "wheel":
            return self.wheel(dx, dy)
        if self.mode in ("zoom", "pan"):
            w, h = self.win.get_width(), self.win.get_height()
            return self.send(f"zoom:{-dy / h:.4f}" if self.mode == "zoom" else f"pan:{dx:.1f}:{dy:.1f}")
        if self.mode in (None, "swipe", "drag") and self.turning(dx, dy) and self.mode and self.path <= DECIDE and abs(self.turn) >= WHEEL_START:
            return self.start_wheel()
        if self.mode == "navigate":
            x, y = self.x + dx, self.y + dy
            self.inside = 0 <= x < self.win.get_width() and 0 <= y < self.win.get_height()
            if self.inside:
                self.travel(dx, dy)
        elif self.mode == "confirm":
            x, y = self.x + dx, self.y + dy
            if not (0 <= x < self.win.get_width() and 0 <= y < self.win.get_height()):
                self.mode = "cancelled"
                self.unfill()
        elif self.mode == "slide":
            now = time.monotonic()
            self.trail = [s for s in self.trail if now - s[0] < TRAIL] + [(now, dx, dy)]
            self.send(f"slide:{dx / self.win.get_width():.4f}")
        elif self.mode == "hold":
            x, y = self.x + dx, self.y + dy
            inside = 0 <= x < self.win.get_width() and 0 <= y < self.win.get_height()
            if inside != self.inside:
                self.inside = inside
                self.send("hold-in" if inside else "hold-out")
        elif self.mode == "drag":
            now = time.monotonic()
            self.trail = [s for s in self.trail if now - s[0] < TRAIL] + [(now, dx, dy)]
            if self.path > DECIDE:
                self.travel(dx, dy)
        elif (moved := math.hypot(dx, dy)) > MOVE:
            self.stop_timer()
            if self.second:
                self.mode = "zoom"
                return
            if self.bottom and -dy > abs(dx):
                self.mode = "home"
                return
            fast = not self.rest or moved - self.rest[1] > FAST * (time.monotonic() - self.rest[0]) * 1000
            if self.state.get("pan") and not fast:
                self.mode = "pan"
                return
            slide = self.state.get("slide")
            if slide and abs(dx) > abs(dy) and (slide != "slow" or not fast):
                self.mode = "slide"
                return
            self.mode, self.origin = "swipe" if fast else "drag", [dx, dy]
        elif moved < STILL or not self.rest:
            self.rest = time.monotonic(), moved

    def end(self, gesture, dx, dy):
        self.stop_timer()
        if self.mode == "wheel":
            self.mode = None
            self.pad.remove_css_class("glide")
            self.ring.queue_draw()
            self.send("drag-end")
        elif self.mode == "navigate":
            self.pad.remove_css_class("glide")
            self.send("navigate-end" if self.inside else "navigate-cancel")
        elif self.mode in ("confirm", "cancelled"):
            self.unfill()
        elif self.mode == "home":
            if dy < -MOVE:
                self.send("home")
        elif self.mode == "hold":
            self.send("hold-end" if self.inside else "hold-cancel")
        elif self.mode == "slide":
            now, w = time.monotonic(), self.win.get_width()
            recent = [s for s in self.trail if now - s[0] < TRAIL]
            speed = (dx - recent[0][1]) / w / (now - recent[0][0]) if recent and now - recent[0][0] > 0.01 else 0
            self.send(f"slide-end:{dx / w:.4f}:{speed:.3f}")
        elif self.mode == "drag":
            self.fling(dx, dy)
        elif self.mode in ("zoom", "pan"):
            self.send(f"{self.mode}-end")
        elif self.mode == "swipe":
            self.send(direction(dx, dy))
        elif self.edge() == "tap" and self.state.get("zoom") and not self.second:
            self.tapper = GLib.timeout_add(TAP_WAIT_MS, self.tapped)
        else:
            self.send(self.edge())

    def tapped(self):
        self.tapper = 0
        self.send("tap")
        return False

    def turning(self, dx, dy):
        ax, ay = self.anchor
        if math.hypot(dx - ax, dy - ay) < SEGMENT:
            return False
        self.path += math.hypot(dx - ax, dy - ay)
        self.points = self.points[-39:] + [(self.x + dx, self.y + dy)]
        heading = math.atan2(dy - ay, dx - ax)
        change = (heading - self.heading + math.pi) % (2 * math.pi) - math.pi if self.heading is not None else 0.0
        self.sharp = abs(change) > SHARP
        if not self.sharp:
            self.turn += change
        self.heading, self.anchor = heading, (dx, dy)
        return True

    def start_wheel(self):
        log(f"wheel from {self.mode}")
        self.stop_timer()
        self.mode, self.wheel_base, self.wheel_at, self.wheel_dir, self.wheel_rate = "wheel", self.turn, time.monotonic(), 0, 0.0
        self.fit()
        self.anchor_dial()
        self.pad.add_css_class("glide")
        self.ring.queue_draw()

    def fit(self):
        pts = self.points[-24:]
        n = len(pts)
        if n < 5:
            return
        sx, sy = sum(p[0] for p in pts), sum(p[1] for p in pts)
        sxx, syy, sxy = sum(p[0] ** 2 for p in pts), sum(p[1] ** 2 for p in pts), sum(p[0] * p[1] for p in pts)
        z = [p[0] ** 2 + p[1] ** 2 for p in pts]
        a = [[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, n]]
        b = [-sum(p[0] * q for p, q in zip(pts, z)), -sum(p[1] * q for p, q in zip(pts, z)), -sum(z)]
        det = det3(a)
        if abs(det) < 1e-6:
            return
        d, e, f = (det3([[b[i] if j == k else a[i][j] for j in range(3)] for i in range(3)]) / det for k in range(3))
        cx, cy = -d / 2, -e / 2
        r2 = cx * cx + cy * cy - f
        if r2 <= (8 * U) ** 2 or r2 >= (self.win.get_width() * 0.6) ** 2:
            return
        fit = (cx, cy, math.sqrt(r2))
        self.dial = fit if not self.dial else tuple(o + 0.3 * (v - o) for o, v in zip(self.dial, fit))

    def anchor_dial(self):
        if self.dial:
            fx, fy = self.points[-1]
            self.dial_start, self.dial_turn = math.atan2(fy - self.dial[1], fx - self.dial[0]), self.turn

    def wheel(self, dx, dy):
        if not self.turning(dx, dy):
            return
        self.fit()
        if self.dial and self.dial_start is None:
            self.anchor_dial()
        if self.sharp:
            self.wheel_base, self.wheel_at, self.wheel_dir, self.wheel_rate = self.turn, time.monotonic(), 0, 0.0
            self.anchor_dial()
            return
        steps = int((self.turn - self.wheel_base) / WHEEL_STEP)
        if steps:
            now, way = time.monotonic(), 1 if steps > 0 else -1
            fresh = way != self.wheel_dir or now - self.wheel_at > WHEEL_PAUSE
            if fresh:
                self.wheel_dir, self.wheel_run, self.wheel_rate = way, now, 0.0
            rate = abs(steps) * WHEEL_STEP / max(now - self.wheel_at, 0.001)
            self.wheel_rate = rate if not self.wheel_rate else self.wheel_rate + SMOOTH * (rate - self.wheel_rate)
            self.wheel_base, self.wheel_at = self.wheel_base + steps * WHEEL_STEP, now
            boost = 1 if fresh else (1 + (self.wheel_rate / WHEEL_FAST) ** 2) * 2 ** min(now - self.wheel_run, WHEEL_RAMP_S)
            count = abs(steps) * int(min(boost, WHEEL_MOST))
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
        w, h = self.win.get_width(), self.win.get_height()
        near = min((self.x, "left"), (w - self.x, "right"), (self.y, "back"), (h - self.y, "down"))
        if self.state.get("edges") == "0" or near[0] >= EDGE:
            return "tap"
        return f"tap-{near[1]}" if self.state.get("edgetaps") and near[1] in ("left", "right") else near[1]


def focused(node=None):
    node = node or json.loads(subprocess.run(["swaymsg", "-r", "-t", "get_tree"], capture_output=True).stdout)
    if node.get("focused"):
        return node.get("app_id")
    return next(filter(None, map(focused, node["nodes"] + node["floating_nodes"])), None)


def det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def direction(dx, dy):
    if abs(dx) > abs(dy):
        return "left" if dx < 0 else "right"
    return "back" if dy < 0 else "down"


Pad()
GLib.MainLoop().run()

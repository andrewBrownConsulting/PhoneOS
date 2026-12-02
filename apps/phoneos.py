import faulthandler
import json
import os
import signal
import subprocess
import sys
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

faulthandler.register(signal.SIGUSR1, all_threads=True)
SCREEN = Gdk.Display.get_default().get_monitors()[0].get_geometry()
U = SCREEN.width / 400
Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons"))
HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT = os.path.expanduser("~/.cache/phoneos/context")
STATE = os.path.expanduser("~/.cache/phoneos/state")
CSS = 'window { background: #0f0f14; color: #ffffff; font-family: "Droid Sans"; }\n'


def log(event):
    print(f"{time.monotonic():.3f} {os.path.basename(sys.argv[0])} {event}", flush=True)


def style(css):
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS + css)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def sway(command):
    return subprocess.run(["swaymsg", command], capture_output=True).returncode == 0


def open_app(app_id):
    if not sway(f'[app_id="{app_id}"] focus'):
        name = app_id.split(".")[-1].lower()
        sway(f"workspace {name}; exec python3 {HERE}/{name}.py")


def band(child, edge, height, layer="TOP", show=True, exclusive=True):
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell as Layer

    os.environ.pop("LD_PRELOAD", None)
    win = Gtk.Window(child=child, default_height=height)
    Layer.init_for_window(win)
    Layer.set_layer(win, getattr(Layer.Layer, layer))
    for side in (edge, "left", "right"):
        Layer.set_anchor(win, getattr(Layer.Edge, side.upper()), True)
    if exclusive:
        Layer.auto_exclusive_zone_enable(win)
    else:
        Layer.set_exclusive_zone(win, -1)
    if show:
        win.present()
    return win


class App(Gtk.Application):
    name = ""
    css = ""

    def __init__(self):
        super().__init__(application_id=f"org.phoneos.{self.name}")
        pad = Gio.SimpleAction(name="pad", parameter_type=GLib.VariantType("s"))
        pad.connect("activate", lambda _, gesture: self.received(gesture.get_string()))
        self.add_action(pad)
        self.state = Gio.SimpleAction.new_stateful("pad-state", None, GLib.Variant("a{ss}", {}))
        self.add_action(self.state)
        tool = Gio.SimpleAction(name="tool", parameter_type=GLib.VariantType("s"))
        tool.connect("activate", lambda _, call: self.called(json.loads(call.get_string())))
        self.add_action(tool)
        self.tool_result = Gio.SimpleAction.new_stateful("tool-result", None, GLib.Variant("s", ""))
        self.add_action(self.tool_result)
        self.win = None

    def called(self, call):
        log(f"tool {call['name']} {call.get('args', {})}")
        if not self.win:
            self.activate()
        handler = getattr(self, f"tool_{call['name']}", None)
        try:
            text = handler(call["id"], **call.get("args", {})) if handler else f"I can't {call['name']} yet"
        except Exception as e:
            text = f"That didn't work: {e}"
        if text is not None:
            self.answer(call["id"], text)

    def context(self, text):
        os.makedirs(CONTEXT, exist_ok=True)
        path = os.path.join(CONTEXT, f"{self.name}.txt")
        if not os.path.exists(path) or open(path).read() != text:
            with open(path, "w") as f:
                f.write(text)

    def state_text(self, text):
        if text != getattr(self, "stated", None):
            os.makedirs(STATE, exist_ok=True)
            with open(os.path.join(STATE, f"{self.name}.txt"), "w") as f:
                f.write(text)
            self.stated = text

    def answer(self, call_id, text):
        log(f"tool answer {text}")
        self.tool_result.set_state(GLib.Variant("s", json.dumps({"id": call_id, "text": text})))

    def keyboard(self, visible):
        Gio.bus_get_sync(Gio.BusType.SESSION).call("sm.puri.OSK0", "/sm/puri/OSK0", "sm.puri.OSK0", "SetVisible", GLib.Variant("(b)", (visible,)), None, 0, -1, None, None)

    def hint(self, **hints):
        self.state.set_state(GLib.Variant("a{ss}", hints))

    def received(self, gesture):
        log(f"pad {gesture}")
        if gesture.startswith("cursor:"):
            return self.caret(Gtk.MovementStep.LOGICAL_POSITIONS, int(gesture[7:]))
        self.gesture(gesture)

    def caret(self, step, count):
        focus = self.win and self.win.get_focus()
        if isinstance(focus, (Gtk.Text, Gtk.TextView)):
            focus.emit("move-cursor", step, count, False)

    def do_activate(self):
        if self.win:
            return self.win.present()
        style(self.css)
        self.win = Gtk.ApplicationWindow(application=self, title=self.name, child=self.build())
        self.win.connect("notify::is-active", lambda w, _: self.focused(w.is_active()))
        self.win.present()

    def focused(self, active):
        if active:
            self.paint_id = self.win.get_frame_clock().connect("after-paint", self.paint)
        self.shown(active)

    def paint(self, clock):
        clock.disconnect(self.paint_id)
        log("shown")

    def build(self):
        return Gtk.Box()

    def gesture(self, gesture):
        pass

    def shown(self, active):
        pass

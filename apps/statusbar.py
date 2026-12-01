import time
from pathlib import Path

from phoneos import U, band, style
from gi.repository import Gio, GLib, Gtk

NM = "org.freedesktop.NetworkManager"
CSS = f".bar {{ color: #9a9aa8; font-size: {12 * U}px; padding: 0 {24 * U}px; }}"


def proxy(path, interface):
    return Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None, NM, path, interface)


def battery():
    for supply in Path("/sys/class/power_supply").iterdir():
        if (supply / "type").read_text().strip() == "Battery":
            level = (supply / "capacity").read_text().strip() + "%"
            return f"Charging {level}" if (supply / "status").read_text().strip() == "Charging" else level
    return ""


class Bar:
    def __init__(self):
        style(CSS)
        self.time, self.state = Gtk.Label(), Gtk.Label()
        band(Gtk.CenterBox(css_classes=["bar"], start_widget=self.time, end_widget=self.state), "top", round(36 * U))
        self.nm, self.wifi = proxy("/org/freedesktop/NetworkManager", NM), None
        self.nm.connect("g-properties-changed", lambda _, changed, __: "Devices" in changed.unpack() and self.find())
        self.find()
        GLib.timeout_add_seconds(2, self.update)

    def find(self):
        devices = [proxy(path, NM + ".Device") for path in self.nm.get_cached_property("Devices") or []]
        self.wifi = next((d for d in devices if d.get_cached_property("DeviceType") == GLib.Variant("u", 2)), None)
        if self.wifi:
            self.wifi.connect("g-properties-changed", lambda *_: self.update())
        self.update()

    def update(self):
        online = self.wifi and self.wifi.get_cached_property("State") == GLib.Variant("u", 100)
        self.time.set_label(time.strftime("%H:%M"))
        self.state.set_label(f"{'Wi-Fi' if online else 'No Wi-Fi'}    {battery()}")
        return True


Bar()
GLib.MainLoop().run()

import mmap
import os
import selectors
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gst", "1.0")
import libcamera as lc
import numpy as np
from gi.repository import GLib, Gst, Gtk

U = 2.7
BLACK = 16
HOLD_MS = 400
PREVIEW = "appsrc name=src is-live=true do-timestamp=true format=time ! glupload ! glcolorconvert ! glshader name=shader ! glvideoflip method=upper-right-diagonal ! gtk4paintablesink name=sink"
PHOTO = "appsrc name=src caps=video/x-bayer,format=rggb,width={w},height={h},framerate=0/1 ! bayer2rgb ! videoflip method=counterclockwise ! videoconvert ! jpegenc quality=92 ! filesink location={f}"
VIDEO = "appsrc name=src is-live=true do-timestamp=true format=time caps=video/x-raw,format=RGB,{caps},framerate=30/1 ! glupload ! glcolorconvert ! glshader name=shader ! glvideoflip method=counterclockwise ! gldownload ! videoconvert ! x264enc speed-preset=superfast tune=zerolatency pass=qual quantizer=23 ! h264parse ! matroskamux name=m ! filesink location={f} pulsesrc ! audioconvert ! opusenc ! m."
SHADER = """#version 100
precision mediump float;
varying vec2 v_texcoord;
uniform sampler2D tex;
uniform float r, g, b;
void main() {
  vec3 c = (texture2D(tex, v_texcoord).rgb - 0.0627) * vec3(r, g, b) / 0.9373;
  gl_FragColor = vec4(pow(clamp(c, 0.0, 1.0), vec3(0.4545)), 1.0);
}
"""
CSS = f"""
window {{ background: #0f0f14; }}
.view {{ border-radius: {4 * U}px; margin: {48 * U}px {8 * U}px 0; }}
.pad {{ background: #16161e; border: 1px solid #23232e; border-radius: {32 * U}px; margin: {8 * U}px; }}
.pad.rec {{ background: #2a1216; border-color: #ef4444; }}
.dot {{ background: #34344a; border-radius: 999px; min-width: {10 * U}px; min-height: {10 * U}px; }}
.ring {{ border: {U}px solid #23232e; border-radius: 999px; padding: {12 * U}px; }}
.rec .dot {{ background: #ef4444; min-width: {16 * U}px; min-height: {16 * U}px; }}
.rec .ring {{ border-color: transparent; }}
.label {{ color: #ffffff; font-size: {28 * U}px; font-weight: 700; font-feature-settings: "tnum"; }}
"""


def since_exec():
    started = int(Path("/proc/self/stat").read_text().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
    return (float(Path("/proc/uptime").read_text().split()[0]) - started) * 1000


def stamp(folder, ext):
    path = Path.home() / folder
    path.mkdir(exist_ok=True)
    return path / time.strftime(f"PhoneOS-%Y%m%d-%H%M%S.{ext}")


def lut(gain, top):
    v = np.clip((np.arange(top + 1) - BLACK * (top + 1) // 256) * gain / (top + 1 - BLACK * (top + 1) // 256), 0, 1)
    return (v ** (1 / 2.2) * 255).astype(np.uint8)


def run_once(desc, data, **caps):
    pipe = Gst.parse_launch(desc.format(**caps))
    pipe.set_state(Gst.State.PLAYING)
    src = pipe.get_by_name("src")
    src.emit("push-buffer", Gst.Buffer.new_wrapped(data.tobytes()))
    src.emit("end-of-stream")
    msg = pipe.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
    pipe.set_state(Gst.State.NULL)
    return msg and msg.type == Gst.MessageType.EOS


class Camera(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app, self.photo_at, self.rows, self.gains = app, None, 0, np.array([2.0, 1.0, 2.0])
        cm = lc.CameraManager.singleton()
        self.cm = cm
        self.cam = next(c for c in cm.cameras if c.properties[lc.properties.Location] == lc.properties.LocationEnum.Front)
        self.cam.acquire()
        cfg = self.cam.generate_configuration([lc.StreamRole.Raw, lc.StreamRole.Viewfinder])
        cfg.at(1).size = lc.Size(320, 240)
        cfg.validate()
        self.cam.configure(cfg)
        raw, view = cfg.at(0), cfg.at(1)
        self.w, self.h, self.stride = raw.size.width, raw.size.height, raw.stride
        alloc = lc.FrameBufferAllocator(self.cam)
        alloc.allocate(raw.stream)
        alloc.allocate(view.stream)
        self.requests, self.frames = [], []
        for i, (b, v) in enumerate(zip(alloc.buffers(raw.stream), alloc.buffers(view.stream))):
            req = self.cam.create_request(i)
            req.add_buffer(raw.stream, b)
            req.add_buffer(view.stream, v)
            p = b.planes[0]
            m = mmap.mmap(p.fd, p.length, mmap.MAP_SHARED, mmap.PROT_READ, offset=p.offset)
            self.requests.append(req)
            self.frames.append(np.frombuffer(m, np.uint8)[: self.stride * self.h].reshape(self.h, self.stride))
        self.alloc = alloc

    def run(self):
        try:
            self.cam.start()
            for req in self.requests:
                self.cam.queue_request(req)
            sel = selectors.DefaultSelector()
            sel.register(self.cm.event_fd, selectors.EVENT_READ)
            while True:
                sel.select()
                for req in self.cm.get_ready_requests():
                    if req.status == lc.Request.Status.Complete:
                        self.frame(self.frames[req.cookie])
                    req.reuse()
                    self.cam.queue_request(req)
        except Exception as e:
            GLib.idle_add(self.app.say, f"Camera failed: {e}")

    def frame(self, raw):
        if not self.rows:
            self.rows = (np.flatnonzero(raw[:, :64].any(axis=1))[-1] + 1) // 8 * 8
        raw = raw[: self.rows]
        tiles = raw[:, : self.w * 5 // 4].reshape(self.rows // 4, 4, self.w // 4, 5)
        r, g, b = tiles[:, 0, :, 0], tiles[:, 0, :, 2], tiles[:, 2, :, 2]
        m = np.maximum(np.array([c[::8, ::8].mean() for c in (r, g, b)]) - BLACK, 1)
        target = np.clip(0.18 * (255 - BLACK) / m[1], 1, 16) * m[1] / m
        self.gains += (target - self.gains) * 0.1
        self.app.show(np.dstack((r, g, b)), self.gains)
        if self.photo_at:
            threading.Thread(target=self.save, args=(raw.copy(), self.gains.copy(), self.photo_at)).start()
            self.photo_at = None

    def save(self, raw, gains, tapped):
        px = raw[:, : self.w * 5 // 4].reshape(self.rows, self.w // 4, 5)[:, :, :4].reshape(self.rows // 2, 2, self.w // 2, 2)
        cells = px.sum(axis=(1, 3), dtype=np.uint16)
        out = np.empty(cells.shape, np.uint8)
        for (y, x), k in zip(((0, 0), (0, 1), (1, 0), (1, 1)), gains[[0, 1, 1, 2]]):
            out[y::2, x::2] = lut(k, 1023)[cells[y::2, x::2]]
        path = stamp("Pictures", "jpg")
        part = path.with_suffix(".jpg.part")
        ok = run_once(PHOTO, out, w=out.shape[1], h=out.shape[0], f=part)
        if ok:
            part.rename(path)
        GLib.idle_add(self.app.saved, ok, (time.monotonic() - tapped) * 1000)


class App(Gtk.Application):
    def do_activate(self):
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        self.frames, self.first, self.rec, self.hold, self.moved, self.caps = 0, True, None, 0, False, None
        try:
            self.camera = Camera(self)
        except Exception as e:
            self.camera = None
            self.error = f"Camera failed: {e}"
        self.preview = self.pipeline(PREVIEW)
        self.src = self.preview.get_by_name("src")
        paintable = self.preview.get_by_name("sink").props.paintable
        paintable.connect("invalidate-contents", self.painted)
        self.view = Gtk.Picture(paintable=paintable, content_fit=Gtk.ContentFit.CONTAIN, overflow=Gtk.Overflow.HIDDEN)
        self.view.add_css_class("view")
        self.view.set_size_request(-1, 512 * U)
        ring = Gtk.Box(halign=Gtk.Align.CENTER, css_classes=["ring"])
        ring.append(Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, css_classes=["dot"]))
        self.label = Gtk.Label(css_classes=["label"], visible=False)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4 * U, valign=Gtk.Align.CENTER)
        inner.append(ring)
        inner.append(self.label)
        self.pad = Gtk.Box(vexpand=True, css_classes=["pad"])
        inner.set_hexpand(True)
        self.pad.append(inner)
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self.begin)
        drag.connect("drag-update", self.update)
        drag.connect("drag-end", self.end)
        self.pad.add_controller(drag)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.view)
        box.append(self.pad)
        win = Gtk.ApplicationWindow(application=self, child=box)
        Gtk.StyleContext.add_provider_for_display(win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        win.fullscreen()
        win.present()
        self.preview.set_state(Gst.State.PLAYING)
        if self.camera:
            self.camera.start()
        else:
            self.say(self.error)
        GLib.timeout_add_seconds(5, self.report)

    def pipeline(self, desc):
        pipe = Gst.parse_launch(desc)
        pipe.get_by_name("shader").props.fragment = SHADER
        return pipe

    def show(self, rgb, gains):
        uniforms = Gst.Structure.new_from_string("u, r=(float)%f, g=(float)%f, b=(float)%f" % tuple(gains))
        for pipe in (self.preview, self.rec):
            if pipe:
                pipe.get_by_name("shader").props.uniforms = uniforms
        if not self.caps:
            self.caps = f"width={rgb.shape[1]},height={rgb.shape[0]}"
            self.src.props.caps = Gst.Caps.from_string(f"video/x-raw,format=RGB,{self.caps},framerate=30/1")
        self.src.emit("push-buffer", Gst.Buffer.new_wrapped(rgb.tobytes()))
        if self.rec:
            self.rec.get_by_name("src").emit("push-buffer", Gst.Buffer.new_wrapped(rgb.tobytes()))

    def painted(self, _):
        self.frames += 1
        if self.first:
            self.first = False
            print(f"first frame {since_exec():.0f} ms after exec", flush=True)

    def report(self):
        print(f"preview {self.frames / 5:.1f} fps", flush=True)
        self.frames = 0
        return True

    def say(self, text, ms=0):
        self.label.set_label(text)
        self.label.set_visible(bool(text))
        if ms:
            GLib.timeout_add(ms, self.clear)

    def clear(self):
        if not self.rec:
            self.say("")
        return False

    def begin(self, g, x, y):
        self.moved = False
        self.hold = GLib.timeout_add(HOLD_MS, self.record)

    def update(self, g, dx, dy):
        if self.rec:
            _, x, y = g.get_start_point()
            self.inside = self.pad.contains(x + dx, y + dy)
            self.tick()
        elif dx * dx + dy * dy > (12 * U) ** 2 and not self.moved:
            self.moved = True
            GLib.source_remove(self.hold)

    def end(self, g, dx, dy):
        if self.rec:
            self.stop(self.inside)
        elif not self.moved:
            GLib.source_remove(self.hold)
            self.photo()

    def photo(self):
        if not self.camera:
            return
        self.camera.photo_at = time.monotonic()
        self.view.set_opacity(0)
        GLib.timeout_add(120, lambda: self.view.set_opacity(1))

    def record(self):
        if not self.camera:
            return False
        self.path = stamp("Videos", "mkv")
        self.part = self.path.with_suffix(".mkv.part")
        rec = self.pipeline(VIDEO.format(caps=self.caps, f=self.part))
        rec.set_state(Gst.State.PLAYING)
        self.rec, self.inside, self.started = rec, True, time.monotonic()
        self.pad.add_css_class("rec")
        self.timer = GLib.timeout_add(250, self.tick)
        self.tick()
        return False

    def tick(self):
        s = int(time.monotonic() - self.started)
        self.say(f"{s // 60}:{s % 60:02d}" if self.inside else "Cancelled")
        return True

    def stop(self, keep):
        rec, self.rec = self.rec, None
        GLib.source_remove(self.timer)
        self.pad.remove_css_class("rec")
        threading.Thread(target=self.finish, args=(rec, keep, self.part, self.path)).start()
        self.say("Saving" if keep else "Cancelled", 0 if keep else 1500)

    def finish(self, rec, keep, part, path):
        released = time.monotonic()
        if keep:
            rec.send_event(Gst.Event.new_eos())
            msg = rec.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
            keep = msg and msg.type == Gst.MessageType.EOS
        rec.set_state(Gst.State.NULL)
        if keep:
            part.rename(path)
        else:
            part.unlink(missing_ok=True)
        print(f"video {'saved' if keep else 'discarded'} {(time.monotonic() - released) * 1000:.0f} ms after release", flush=True)
        GLib.idle_add(self.say, "Video saved" if keep else "Cancelled", 1500)

    def saved(self, ok, ms):
        print(f"photo {'saved' if ok else 'failed'} {ms:.0f} ms after tap", flush=True)
        self.say("Saved" if ok else "Photo failed", 1500)


Gst.init(None)
App().run(sys.argv)

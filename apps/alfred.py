import json
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import date, datetime
from pathlib import Path

from phoneos import U, App, log, open_app
from gi.repository import GLib, Gtk, Pango

DATA = Path.home() / ".local/share/alfred"
MODEL = DATA / "models/Qwen3-1.7B-Q4_K_M.gguf"
CHATS = DATA / "v2"
SERVER = "http://127.0.0.1:8081"
MODEL_NAME = "Qwen 3 1.7B · on this phone"
SYSTEM = "You are Alfred, a helpful assistant on Andy's phone. Answer briefly and plainly."
UNDO_S = 6
CSS = f"""
.heading {{ font-size: {32 * U}px; font-weight: 700; margin: {16 * U}px {24 * U}px {12 * U}px; }}
list {{ background: none; margin: 0 {24 * U}px; }}
list > row {{ border-radius: {12 * U}px; padding: 0 {16 * U}px; min-height: {48 * U}px; margin-bottom: {4 * U}px; }}
list > row.highlight {{ background: #3b82f6; }}
.item {{ color: #ffffff; font-size: {20 * U}px; }}
.side {{ color: #9a9aa8; font-size: {12 * U}px; }}
.highlight .side {{ color: #dbe8ff; }}
.model {{ color: #66667a; font-size: {12 * U}px; margin: {8 * U}px {24 * U}px; }}
.title {{ font-size: {20 * U}px; font-weight: 700; margin: {12 * U}px {24 * U}px 0; }}
.thread .model {{ margin-top: {2 * U}px; }}
.bubble {{ border-radius: {16 * U}px; padding: {8 * U}px {12 * U}px; font-size: {16 * U}px; margin: {4 * U}px {24 * U}px; }}
.mine {{ background: #3b82f6; color: #ffffff; border-bottom-right-radius: {4 * U}px; }}
.theirs {{ background: #1c1c26; color: #e8e8f0; border-bottom-left-radius: {4 * U}px; }}
.failed {{ color: #f87171; }}
entry {{ background: #1c1c26; color: #ffffff; border: {U}px solid #2a2a38; border-radius: 999px; min-height: {48 * U}px; padding: 0 {16 * U}px; margin: {8 * U}px {24 * U}px {12 * U}px; font-size: {16 * U}px; caret-color: #3b82f6; }}
.undo {{ background: #262632; color: #e8e8ee; border: none; box-shadow: none; border-radius: {12 * U}px; padding: {10 * U}px; margin: {8 * U}px {24 * U}px; font-size: {14 * U}px; font-weight: 400; }}
"""


def when(stamp):
    moment = datetime.fromtimestamp(stamp)
    days = (date.today() - moment.date()).days
    return moment.strftime("%H:%M") if days == 0 else "yesterday" if days == 1 else moment.strftime("%a") if days < 7 else f"{moment.day} {moment:%b}"


def healthy():
    try:
        return urllib.request.urlopen(SERVER + "/health", timeout=1).status == 200
    except OSError:
        return False


def start_server():
    if healthy():
        return True
    log("starting llama-server")
    subprocess.Popen(["llama-server", "-m", str(MODEL), "--host", "127.0.0.1", "--port", "8081", "-c", "4096", "-t", "4", "--jinja"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(240):
        time.sleep(0.5)
        if healthy():
            log("llama-server ready")
            return True
    return False


class Alfred(App):
    name = "Alfred"
    css = CSS

    def build(self):
        CHATS.mkdir(parents=True, exist_ok=True)
        self.chats, self.at, self.chat, self.stop, self.busy, self.deleted, self.timer = [], None, None, None, False, None, 0
        self.ready = False
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, activate_on_single_click=True)
        self.list.connect("row-activated", lambda _, row: self.open(row.get_index()))
        self.scroll = Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.status = Gtk.Label(label="Loading the model…", xalign=0, css_classes=["model"])
        self.undo = Gtk.Button(css_classes=["undo"], visible=False)
        self.undo.connect("clicked", lambda _: self.restore())
        browse = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (Gtk.Label(label="Alfred", xalign=0, css_classes=["heading"]), self.scroll, self.undo, self.status):
            browse.append(widget)

        self.title = Gtk.Label(xalign=0, css_classes=["title"], ellipsize=Pango.EllipsizeMode.END)
        self.thread_status = Gtk.Label(label=MODEL_NAME, xalign=0, css_classes=["model"])
        self.bubbles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.END, vexpand=True)
        self.messages = Gtk.ScrolledWindow(child=self.bubbles, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.messages.get_vadjustment().connect("changed", lambda adj: adj.set_value(adj.get_upper()))
        self.entry = Gtk.Entry(placeholder_text="Message")
        self.entry.connect("activate", lambda _: self.send())
        thread = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["thread"])
        for widget in (self.title, self.thread_status, self.messages, self.entry):
            thread.append(widget)

        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, transition_duration=150)
        self.pages.add_named(browse, "list")
        self.pages.add_named(thread, "thread")
        self.load()
        threading.Thread(target=lambda: GLib.idle_add(self.loaded, start_server()), daemon=True).start()
        return self.pages

    def loaded(self, ok):
        self.ready = ok
        self.status.set_label(MODEL_NAME if ok else "Couldn't start the model")
        self.thread_status.set_label(self.status.get_label())
        return False

    def load(self, keep=None):
        found = []
        for path in CHATS.glob("*.json"):
            try:
                found.append((path, json.loads(path.read_text())))
            except (OSError, ValueError):
                continue
        self.chats = [None] + sorted(found, key=lambda c: c[1].get("updated", 0), reverse=True)
        self.list.remove_all()
        for chat in self.chats:
            box = Gtk.Box()
            box.append(Gtk.Label(label=chat[1]["title"] if chat else "New chat", xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["item"]))
            box.append(Gtk.Label(label=when(chat[1]["updated"]) if chat else "", css_classes=["side"]))
            self.list.append(box)
        paths = [c and c[0] for c in self.chats]
        self.at = None
        if keep in paths:
            self.highlight(paths.index(keep))
        self.hints()

    def highlight(self, at):
        if self.at is not None and (old := self.list.get_row_at_index(self.at)):
            old.remove_css_class("highlight")
        self.at = at
        row = self.list.get_row_at_index(at)
        row.add_css_class("highlight")
        self.hints()

    def hints(self):
        if self.pages.get_visible_child_name() == "thread":
            return self.hint(tap="input-keyboard-symbolic", down="input-keyboard-symbolic", hold="media-playback-stop-symbolic" if self.busy else "")
        chat = self.at is not None and self.chats[self.at]
        tap = "chat-message-new-symbolic" if self.at == 0 else "go-next-symbolic" if chat else ""
        self.hint(navigate="1", tap=tap, left="user-trash-symbolic" if chat else "", right="edit-undo-symbolic" if self.deleted else "")

    def gesture(self, gesture):
        if self.pages.get_visible_child_name() == "thread":
            if gesture == "back":
                self.leave()
            elif gesture in ("tap", "down"):
                self.type()
            elif gesture == "hold" and self.busy:
                self.stop = True
            return
        if gesture == "back":
            open_app("org.phoneos.Home")
        elif gesture in ("drag-up", "drag-down"):
            step = -1 if gesture == "drag-up" else 1
            self.highlight(0 if self.at is None else min(max(self.at + step, 0), len(self.chats) - 1))
        elif gesture == "navigate" and self.at is None:
            self.highlight(0)
        elif gesture == "tap" and self.at is not None:
            self.open(self.at)
        elif gesture == "left" and self.at is not None and self.chats[self.at]:
            self.delete(self.chats[self.at][0])
        elif gesture == "right" and self.deleted:
            self.restore()

    def open(self, at):
        chat = self.chats[at]
        if chat:
            self.chat = {"path": chat[0], **chat[1]}
        else:
            self.chat = {"path": CHATS / f"{datetime.now():%Y%m%d-%H%M%S}.json", "title": "New chat", "updated": time.time(), "messages": []}
        self.title.set_label(self.chat["title"])
        while child := self.bubbles.get_first_child():
            self.bubbles.remove(child)
        for message in self.chat["messages"]:
            self.bubble(message["role"], message["content"])
        self.pages.set_visible_child_name("thread")
        self.hints()
        if not chat:
            self.type()

    def bubble(self, role, text):
        mine = role == "user"
        label = Gtk.Label(label=text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0, selectable=False,
                          max_width_chars=26 if mine else 30, halign=Gtk.Align.END if mine else Gtk.Align.START,
                          css_classes=["bubble", "mine" if mine else "theirs"])
        self.bubbles.append(label)
        return label

    def type(self):
        self.entry.grab_focus()
        self.keyboard(True)

    def send(self):
        text = self.entry.get_text().strip()
        if not text or self.busy:
            return
        self.entry.set_text("")
        if not self.chat["messages"]:
            self.chat["title"] = text[:40]
            self.title.set_label(self.chat["title"])
        self.chat["messages"].append({"role": "user", "content": text})
        self.bubble("user", text)
        self.reply = self.bubble("assistant", "▍")
        self.busy, self.stop, self.answer = True, False, ""
        self.hints()
        self.save()
        messages = [{"role": "system", "content": SYSTEM}] + self.chat["messages"]
        threading.Thread(target=self.generate, args=(messages,), daemon=True).start()

    def generate(self, messages):
        body = json.dumps({"messages": messages, "stream": True, "chat_template_kwargs": {"enable_thinking": False}}).encode()
        try:
            if not start_server():
                raise OSError("the model is not running")
            request = urllib.request.Request(SERVER + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=300) as response:
                for raw in response:
                    if self.stop:
                        break
                    line = raw.decode().strip()
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    piece = json.loads(line[6:])["choices"][0]["delta"].get("content") or ""
                    if piece:
                        GLib.idle_add(self.grow, piece)
            GLib.idle_add(self.finished, None)
        except (OSError, ValueError, KeyError) as e:
            GLib.idle_add(self.finished, str(e))

    def grow(self, piece):
        self.answer += piece
        self.reply.set_label(self.answer.lstrip() + "▍")
        return False

    def finished(self, error):
        self.busy = False
        text = self.answer.strip()
        if error and not text:
            self.reply.set_label(f"Couldn't answer: {error}")
            self.reply.add_css_class("failed")
            log(f"alfred failed: {error}")
        else:
            self.reply.set_label(text + (" …" if self.stop else ""))
            self.chat["messages"].append({"role": "assistant", "content": text})
            self.save()
        self.hints()
        return False

    def save(self):
        self.chat["updated"] = time.time()
        data = {k: v for k, v in self.chat.items() if k != "path"}
        self.chat["path"].write_text(json.dumps(data))

    def leave(self):
        self.stop = True
        self.win.set_focus(None)
        self.keyboard(False)
        self.pages.set_visible_child_name("list")
        self.load(keep=self.chat and self.chat["path"])

    def delete(self, path):
        if self.deleted:
            self.forget()
        hidden = path.with_suffix(".deleted")
        path.replace(hidden)
        self.deleted = (hidden, path)
        self.undo.set_label("Deleted chat  ·  Pad › to undo")
        self.undo.set_visible(True)
        self.timer = GLib.timeout_add_seconds(UNDO_S, self.forget)
        self.load()

    def restore(self):
        hidden, path = self.deleted
        hidden.replace(path)
        self.clear()
        self.load(keep=path)

    def forget(self):
        if self.deleted:
            self.deleted[0].unlink(missing_ok=True)
        self.clear()
        return False

    def clear(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.deleted, self.timer = None, 0
        self.undo.set_visible(False)
        self.hints()

    def shown(self, active):
        if not active and self.pages.get_visible_child_name() == "thread":
            self.keyboard(False)


Alfred().run(sys.argv)

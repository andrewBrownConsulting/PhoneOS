import sys
import time
from datetime import date, datetime
from pathlib import Path

from phoneos import U, App, log, open_app
from gi.repository import Gio, GLib, Gtk, Pango

NOTES = Path.home() / "Notes"
TRASH = NOTES / ".trash"
UNDO_S = 6
CSS = f"""
.heading {{ font-size: {28 * U}px; font-weight: 700; margin: {16 * U}px {24 * U}px {8 * U}px; }}
list {{ background: none; margin: 0 {16 * U}px {16 * U}px; }}
list > row {{ border-radius: {12 * U}px; padding: {9 * U}px {12 * U}px; min-height: {42 * U}px; }}
list > row.highlight {{ background: #1c1c28; }}
.section {{ color: #7a7a8c; font-size: {12 * U}px; letter-spacing: 0.06em; margin: {14 * U}px {12 * U}px {4 * U}px; }}
.name {{ color: #ffffff; font-size: {17 * U}px; }}
.when, .preview {{ color: #9a9aa8; font-size: {13 * U}px; }}
.name + .when {{ font-size: {15 * U}px; }}
.empty {{ color: #7a7a8c; font-size: {15 * U}px; margin-top: {80 * U}px; }}
.undo {{ background: #262632; color: #e8e8ee; border: none; box-shadow: none; font-weight: 400; border-radius: {12 * U}px; padding: {10 * U}px {14 * U}px; margin: {8 * U}px {16 * U}px; font-size: {14 * U}px; }}
.nav {{ background: none; border: none; box-shadow: none; color: #3b82f6; font-size: {16 * U}px; padding: 0; min-height: 0; }}
.bar {{ margin: {10 * U}px {24 * U}px 0; }}
.stamp {{ color: #7a7a8c; font-size: {13 * U}px; }}
textview, textview text {{ background: none; color: #e8e8ee; caret-color: #3b82f6; font-size: {17 * U}px; }}
textview {{ margin: {6 * U}px {24 * U}px; }}
"""


def ago(when):
    days = (date.today() - when.date()).days
    if days == 0:
        return "Today", when.strftime("%H:%M")
    if days == 1:
        return "Yesterday", when.strftime("%H:%M")
    if days < 7:
        return "Previous 7 days", when.strftime("%a")
    if days < 30:
        return "Previous 30 days", f"{when.day} {when:%b}"
    return when.strftime("%B %Y"), f"{when.day} {when:%b}"


class Note:
    def __init__(self, path):
        self.path = path
        lines = [line.strip() for line in path.read_text().splitlines() if line.strip()]
        self.title = lines[0].lstrip("# ") if lines else "New note"
        self.preview = " · ".join(lines[1:4])
        self.when = datetime.fromtimestamp(path.stat().st_mtime)


class Notes(App):
    name = "Notes"
    css = CSS

    def build(self):
        NOTES.mkdir(exist_ok=True)
        TRASH.mkdir(exist_ok=True)
        self.notes, self.at, self.note, self.deleted, self.saver, self.undo_timer, self.loading = [], None, None, None, 0, 0, False
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, activate_on_single_click=True)
        self.list.connect("row-activated", lambda _, row: self.open(self.notes[row.get_index()]))
        self.list.set_header_func(self.header)
        self.empty = Gtk.Label(label="No notes yet", justify=Gtk.Justification.CENTER, css_classes=["empty"])
        self.undo = Gtk.Button(css_classes=["undo"], visible=False)
        self.undo.connect("clicked", lambda _: self.restore())
        self.scroll = Gtk.ScrolledWindow(child=self.list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        browse = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for widget in (Gtk.Label(label="Notes", xalign=0, css_classes=["heading"]), self.empty, self.scroll, self.undo):
            browse.append(widget)

        self.buffer = Gtk.TextBuffer()
        self.title_tag = self.buffer.create_tag("title", weight=700, scale=28 / 17, pixels_below_lines=int(8 * U))
        self.buffer.connect("changed", self.edited)
        self.text = Gtk.TextView(buffer=self.buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR, vexpand=True, pixels_inside_wrap=int(4 * U), pixels_below_lines=int(6 * U))
        back = Gtk.Button(label="‹ Notes", css_classes=["nav"])
        back.connect("clicked", lambda _: self.close())
        self.stamp = Gtk.Label(hexpand=True, xalign=1, css_classes=["stamp"])
        bar = Gtk.Box(css_classes=["bar"])
        bar.append(back)
        bar.append(self.stamp)
        edit = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        edit.append(bar)
        edit.append(Gtk.ScrolledWindow(child=self.text, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, transition_duration=150)
        self.pages.add_named(browse, "list")
        self.pages.add_named(edit, "edit")
        self.load()
        return self.pages

    def load(self, keep=None):
        self.list.remove_all()
        self.notes = sorted((Note(p) for p in NOTES.glob("*.md")), key=lambda n: n.when, reverse=True)
        self.notes.insert(0, None)
        for note in self.notes:
            if note is None:
                self.list.append(Gtk.Label(label="+ New note", xalign=0, css_classes=["name"]))
                continue
            section, stamp = ago(note.when)
            top = Gtk.Box()
            top.append(Gtk.Label(label=note.title, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["name"]))
            top.append(Gtk.Label(label=stamp, css_classes=["when"]))
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            row.append(top)
            if note.preview:
                row.append(Gtk.Label(label=note.preview, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["preview"]))
            self.list.append(row)
        self.empty.set_visible(len(self.notes) == 1)
        paths = [n and n.path for n in self.notes]
        self.at = None
        if keep in paths:
            self.highlight(paths.index(keep))
        self.hints()

    def header(self, row, before):
        note = self.notes[row.get_index()]
        previous = before and self.notes[before.get_index()]
        if note is None:
            row.set_header(None)
            return
        section = ago(note.when)[0]
        if previous is None or ago(previous.when)[0] != section:
            row.set_header(Gtk.Label(label=section.upper(), xalign=0, css_classes=["section"]))
        else:
            row.set_header(None)

    def highlight(self, at):
        if self.at is not None and (old := self.list.get_row_at_index(self.at)):
            old.remove_css_class("highlight")
        self.at = at
        row = self.list.get_row_at_index(at)
        row.add_css_class("highlight")
        GLib.idle_add(self.reveal, row)
        self.hints()

    def reveal(self, row):
        ok, bounds = row.compute_bounds(self.list)
        if ok:
            adj = self.scroll.get_vadjustment()
            adj.clamp_page(bounds.get_y() - 30 * U, bounds.get_y() + bounds.get_height() + 8 * U)

    def hints(self):
        if self.pages.get_visible_child_name() == "edit":
            return self.hint(tap="input-keyboard-symbolic", down="input-keyboard-symbolic")
        picked = self.at is not None and self.notes[self.at] is not None
        new = self.at == 0
        self.hint(navigate="1", tap="document-new-symbolic" if new else "go-next-symbolic" if picked else "", left="user-trash-symbolic" if picked else "", right="edit-undo-symbolic" if self.deleted else "")

    def gesture(self, gesture):
        if self.pages.get_visible_child_name() == "edit":
            if gesture == "back":
                self.close()
            elif gesture in ("tap", "down"):
                self.type()
        elif gesture == "back":
            open_app("org.phoneos.Home")
        elif gesture in ("drag-up", "drag-down") and self.notes:
            step = -1 if gesture == "drag-up" else 1
            self.highlight(0 if self.at is None else min(max(self.at + step, 0), len(self.notes) - 1))
        elif gesture == "navigate" and self.at is None:
            self.highlight(0)
        elif gesture == "tap" and self.at is not None:
            self.open(self.notes[self.at])
        elif gesture == "left" and self.at is not None and self.notes[self.at] is not None:
            self.delete(self.notes[self.at])
        elif gesture == "right" and self.deleted:
            self.restore()

    def open(self, note):
        self.note = note.path if note else NOTES / f"{datetime.now():%Y%m%d-%H%M%S}.md"
        self.loading = True
        self.buffer.set_text(self.note.read_text() if note else "")
        self.loading = False
        self.style_title()
        self.buffer.place_cursor(self.buffer.get_end_iter())
        self.stamp.set_label(f"{datetime.now() if not note else note.when:%-d %B %Y at %H:%M}")
        self.pages.set_visible_child_name("edit")
        self.hints()
        self.type()

    def type(self):
        self.text.grab_focus()
        self.keyboard(True)

    def edited(self, _):
        if self.loading:
            return
        self.style_title()
        self.stamp.set_label("Editing")
        if self.saver:
            GLib.source_remove(self.saver)
        self.saver = GLib.timeout_add(400, self.save)

    def style_title(self):
        start, end = self.buffer.get_bounds()
        self.buffer.remove_tag(self.title_tag, start, end)
        line_end = start.copy()
        line_end.forward_to_line_end()
        self.buffer.apply_tag(self.title_tag, start, line_end)

    def save(self):
        self.saver = 0
        text = self.buffer.get_text(*self.buffer.get_bounds(), False)
        if text.strip():
            tmp = self.note.with_suffix(".tmp")
            tmp.write_text(text if text.endswith("\n") else text + "\n")
            tmp.replace(self.note)
            self.stamp.set_label("Saved")
        elif self.note.exists():
            self.note.unlink()
        log(f"saved {self.note.name} {len(text)}")
        return False

    def close(self):
        if self.saver:
            GLib.source_remove(self.saver)
        self.save()
        self.win.set_focus(None)
        self.keyboard(False)
        self.pages.set_visible_child_name("list")
        self.load(keep=self.note)

    def delete(self, note):
        target = TRASH / note.path.name
        note.path.replace(target)
        self.deleted = (target, note.path)
        self.undo.set_label(f"Deleted “{note.title}”  ·  Pad › to undo")
        self.undo.set_visible(True)
        if self.undo_timer:
            GLib.source_remove(self.undo_timer)
        self.undo_timer = GLib.timeout_add_seconds(UNDO_S, self.forget)
        at = self.at
        self.load()
        if self.notes:
            self.highlight(min(at, len(self.notes) - 1))

    def restore(self):
        target, path = self.deleted
        target.replace(path)
        self.forget()
        self.load(keep=path)

    def forget(self):
        self.deleted, self.undo_timer = None, 0
        self.undo.set_visible(False)
        self.hints()
        return False

    def tool_new_note(self, call_id, text):
        NOTES.mkdir(exist_ok=True)
        lines = text.strip().split("\n", 1)
        path = NOTES / f"{datetime.now():%Y%m%d-%H%M%S}.md"
        path.write_text(f"# {lines[0]}\n" + (lines[1].strip() + "\n" if len(lines) > 1 else ""))
        self.open(Note(path))
        return f"Noted: {lines[0]}"

    def tool_read_note(self, call_id, words=""):
        notes = sorted((Note(p) for p in NOTES.glob("*.md")), key=lambda n: n.when, reverse=True)
        hit = next((n for n in notes if all(w in n.path.read_text().casefold() for w in words.casefold().split())), None)
        if not hit:
            return f"No note mentions {words}" if words else "There are no notes"
        return " ".join(line.strip("# ") for line in hit.path.read_text().splitlines() if line.strip())

    def shown(self, active):
        if not active and self.pages.get_visible_child_name() == "edit":
            self.keyboard(False)
        if active and self.pages.get_visible_child_name() == "list":
            self.load(keep=self.notes[self.at] and self.notes[self.at].path if self.at is not None and self.at < len(self.notes) else None)


Notes().run(sys.argv)

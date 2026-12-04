# PhoneOS V2

Read [docs/MISSION.md](docs/MISSION.md) first; [docs/WISHLIST.md](docs/WISHLIST.md) holds what we want but have not built. Priority 1 is time to market, priority 2 is performance.
Use off-the-shelf software for everything that is not the Pad, the app screens or the AI tools, and write
the least code possible. No code comments.

- Stack: postmarketOS on the OnePlus 6 (V1's phone and scripts live in ~/LocalStorage/PhoneOS, which is the
  reference for phone access: SSH over USB at 172.16.42.1 or Wi-Fi 192.168.1.112, user `user`, see its
  scripts/ssh.sh and scripts/phone-lock.sh). Session: Sway (off-the-shelf wlroots compositor, configured by text, IPC via swaymsg); the status bar and the Pad are their own programs on the layer-shell (gtk4-layer-shell) with exclusive zones, and apps are separate programs shown full size in the middle (Andy, 1 Dec: start as we mean to continue, use a compositor, don't worry about the cost). Camera: libcamera through
  GStreamer `libcamerasrc`. Apps: Python + GTK4 (PyGObject).
- Programs (apps/): statusbar.py and pad.py (layer-shell bands), buttons.py (power and volume keys from Sway
  nop bindings, the volume bar, volume up + power within 0.6 s = screenshot to ~/Pictures; Sway drops one release
  in a key combo, so combos go by press times), home.py, camera.py, gallery.py, notes.py and podcasts.py
  (apps; podcasts fetches RSS feeds directly, finds shows through the iTunes search API, streams with playbin + scaletempo; sections come from podcast:chapters or the timestamps in the episode notes, swipes left/right skip between them (else back 15 s / forward 30 s), a swipe down lists them with speed and sleep, chapters titled as ads are skipped), settings.py (Train my voice; Sound: a 5-band EQ per output), sound.py (the EQ: PipeWire filter-chain
  smart filters in front of the speaker, wired and Bluetooth sinks, written to ~/.config/pipewire from
  ~/.config/phoneos/eq.json, changed live with pw-cli; the speaker also has a fixed measured correction),
  texts.py (messages: a urllib Matrix client of the local conduit, with mautrix-whatsapp linked by pairing code; set up
  by session/texts-setup; starts with the session, unread count or "!" in the status bar through ~/.cache/phoneos/bar/Texts),
  phoneos.py (shared: units, style, Sway helpers, the App base). Keyboard: squeekboard (off the shelf,
  input-method-v2), themed by session/keyboard.css and scaled to the Pad's third
  minus the Pad's keyboard bar (a bottom-layer band arranged on top of it; swipe down on it hides the
  keyboard, a short swipe up hides it and sends back, a long pull up past a third of the screen goes home; a sideways drag on it moves the text cursor a character per 8 units, sent as cursor:<n> and handled by the App base in any focused text field). Stevia (Phosh's keyboard, with word completion) needs phoc's zphoc_device_state_v1 and will not run under Sway, so we stay on squeekboard. While it is visible the Pad is hidden, so apps never resize. Notes are Markdown files in ~/Notes. Each app is a Gtk.Application `org.phoneos.<Name>`; the
  Pad talks to the focused app (Sway focus events) over GApplication's standard org.gtk.Actions: it activates
  the `pad` action with the gesture name (back, down, left, right, tap, hold, hold-in, hold-out, hold-end,
  hold-cancel, drag-up/down/left/right, drag-end; home and back are also buttons inside the Pad's left edge, so the Pad is one shell: buttons, then the gesture zones) and shows the app's stateful
  `pad-state` action (a{ss}: up, down, left, right, tap, hold, label, class, edges, confirm, navigate, slide, wheel, zoom, pan, edgetaps: edge taps on the left/right arrive as tap-left / tap-right instead of left / right). class: rec (red,
  Camera), listen (amber, Alfred hearing you), loading (green, a fading line spins round the border). navigate (lists and grids):
  a screen has navigation or hold, never both; with navigate there is no hold and no edge taps, slow drags move the
  highlight at once (drag steps, no glide after lifting), a tap anywhere opens it. Swipe or drag is decided from the speed
  over the first 30 units of movement (swipes above 0.35 units/ms; measured on Andy's thumb: swipes 1.5-2.5,
  scrolls 0.02-0.09), and a swipe stays a swipe. slide: horizontal
  drags stream slide:<fraction> and slide-end:<fraction>:<speed> ("slow": only slow drags, quick swipes stay swipes). Wheel: on screens with navigate or
  wheel, a touch that stays inside a deadzone round where it landed (20 units) becomes the wheel, after resting 250 ms
  or as soon as it circles inside the zone (path over 1.5x the zone); leaving the zone first makes it a scroll or
  swipe, never a wheel; lifting without circling is a tap; tunable in Settings > Gestures (~/.config/phoneos/gestures.json); every 30° is a step, more when spinning fast; clockwise
  sends drag-down, anticlockwise drag-up (a few per notch at most), or wheel-next:<count> / wheel-prev:<count> if
  the app sets wheel; the count grows with spin speed squared and doubles each second of spinning one way (up to
  250 a notch; a pause or reversal resets it); lifting sends drag-end.
  zoom: a centre tap waits 250 ms; a second touch that slides streams zoom:<up fraction> and zoom-end. pan (pan mode,
  e.g. a zoomed photo): every drag, slow or quick, streams pan:<dx px>:<dy px> (moved since the touch began, 1:1) and
  pan-end; only the home pull from the bottom edge and taps stay gestures. With confirm set, a hold must
  be kept until the Pad's border fills (1 s after the hold starts) before the app gets hold; lifting or sliding
  off cancels. Hints are symbolic icon names
  (Adwaita, or apps/icons), never words; label is status text. Apps release hardware
  when their window loses focus. Switching is a Sway focus change; each app opens on its own workspace.
- Every app must be entirely usable from Pad gestures and entirely usable through Alfred (Andy, 2 Dec 2026): each feature
  has a gesture path (touch is only a shortcut) and a tool in apps/<app>.tools.json.
- Universal Alfred: an app declares tools in apps/<app>.tools.json (name, description, JSON-schema parameters,
  "open" to bring the app forward) and implements tool_<name>(call_id, **args) returning the reply text (or calling
  self.answer(call_id, text) later). Alfred reads every *.tools.json, lets the model pick one, makes sure the app is
  running, activates its `tool` action and waits for `tool-result`. A power-button hold summons Alfred from anywhere;
  its `summon-state` (label, text, class) shows on the Pad over the focused app; a reply (sheet, asked, close) rises as a sheet out of the top of the Pad (a second layer surface, no exclusive zone, up to the status bar): Pad drags scroll it and keep it open, a Pad tap or a tap or swipe down on the sheet's top strip closes it, a blue line round the whole outline of sheet and Pad (each surface draws the shared outline, so it reads as one shape) drains until it closes (the border is where the Pad shows time: confirm fill, loading spin, this countdown); summon states carry no status words, the Pad colour says listening (amber) or thinking (green). llama-server keeps the summon prompt
  with the tools in its own slot (id_slot 1, -np 2), so only the request itself is read each time.
- V1 (~/LocalStorage/PhoneOS) is read-only reference: reuse ideas and, only where off-the-shelf fails,
  small proven pieces of code.

## Designs (kept from V1; the code was scrapped)

- Design system: https://claude.ai/artifact/MiApQFNW9njWLDNgmBHv6Y (tokens: colours, Droid Sans type scale,
  4-unit grid, radii; the three screen bands; Pad, rows, buttons, status bar). Token values are also in
  docs/theme-tokens-V1.slint (design units: 400 wide; the OnePlus 6 is 2.7 px per unit).
- Mockup canvas: https://claude.ai/artifact/EK3vRGxEvByeD3KESXCjRv (Camera, Pad zones B, Headphones v2,
  Keyboard v2 iOS-style row, Notes, Music, Gallery, Alfred summon, Volume, Lyrics).
- Gesture grammar: docs/GESTURES-V1.md (the universal Pad mapping section is current; app details are V1).
- Usability review and the undo / error / Pad-hint models: docs/USABILITY-REVIEW-V1.md.
- VM: scripts/vm.sh runs the OS in QEMU on the Mac, watched live in the browser (docs/TESTING.md); performance
  is only measured on the phone.
- Deploy: scripts/deploy.sh copies and restarts our programs in place (phoneos-v2-reload: Sway keeps running,
  open apps come back on their workspaces); scripts/deploy.sh full restarts the whole session.

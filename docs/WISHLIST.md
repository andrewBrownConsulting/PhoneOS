# Wishlist

Things we want but have not built, newest first. Each says why it waits.

- **The everyday apps** (Andy, 4 Dec 2026): PhoneOS needs users, and users need a phone with no missing basics.
  In order: calls and SMS (ModemManager or oFono); messaging (Matrix, bridged to WhatsApp, Signal and Telegram;
  the EU's Digital Markets Act opens WhatsApp to other clients); a browser (an off-the-shelf engine with a Pad
  shell, which also covers banks, ride-hailing and shops on the web); maps and navigation (OpenStreetMap);
  email, calendar and contacts (IMAP, CalDAV, CardDAV); alarms, clock and timers; an authenticator for 2FA codes
  and wallet passes. Each waits only for building. No Waydroid and no Android compatibility layer, ever: apps
  that require Google Play Integrity (banking, payments, government) come to open phones through years of
  pressure on the companies and regulators, never by giving in to Android. Keep a record of which apps lock
  open phones out, so that pressure is concrete.
- **Locked out: WhatsApp** (Andy, 4 Dec 2026): Meta licenses no third-party client for personal accounts.
  Texts uses mautrix-whatsapp, which links as a companion device (against WhatsApp's terms), so a primary phone
  running WhatsApp must come online about every 14 days. The EU's Digital Markets Act forces interoperability
  for messaging services only, and not in the UK. We push for UK interoperability by making noise.
- **Texts** (4 Dec 2026, left out of v1 to ship sooner): linking by QR code (pairing code only today; needs qrencode);
  dictation into the composer on a Pad hold (Alfred's whisper path); marking a conversation unread; notification
  banners (mako with Gio.Notification); playing voice notes and videos (shown as chips today); older history when
  scrolling to the top of a thread (the newest 50 load); SMS through ModemManager as a second source in the same list.

- **Stereo speakers** (Andy, 2 Dec 2026; given up for now): the earpiece (WCD934x RX0, PCM 0, MultiMedia1)
  plays music fine from aplay, but PipeWire prepares the PCM twice and this kernel's q6asm-dai fails the second
  prepare ("Buffer already allocated", DSP error 9), leaving the DSP stream stuck until a reboot. Routing the
  speaker's MultiMedia3 to SLIMBUS_0_RX as well silenced the speaker. Needs a q6asm-dai fix (close before a second
  prepare) or a kernel with it.
- **Voice self-training:** a GPU on the home server to make the nightly training and the 4B model fast.
- **Alfred:** duck the music while Alfred speaks; deleting a photo from Gallery (it has no delete-with-undo yet).
- **Keyboard** (suggestion bar, swipe typing, autocorrect, enlarged key above the thumb): squeekboard 1.43.1
  can't do any of them. Stevia 0.55 (hunspell or presage completion) refuses to start under Sway because it
  requires phoc's zphoc_device_state_v1 (pos-wayland.c, pos_wayland_has_wl_protcols); a three-line patch making
  it optional, upstreamed, would open that route. Cursor movement is done: drag the keyboard bar sideways.
  Swipe typing: the only off-the-shelf route is wvkbd -O | swipeGuess | completelyTypeWord (all in pmOS), which
  is basic and loses input-method show/hide and our squeekboard theme.
- **Microphone after a bad boot:** on boots where SLIMbus logs "QMI wait timeout" every microphone records
  silence until a reboot (not every time: the 2 Dec 02:37 boot logged it and the mics worked). Alfred and Train my voice
  now notice all-zero recordings and say a restart fixes it; recovering without a reboot needs the kernel fix.
- **Rear camera** (disabled, REAR = False in camera.py): the imx519 sometimes times out on its I2C bus when it
  starts streaming and stays broken until a reboot. Needs a kernel or driver fix.
- **Podcasts:** removing ads and sponsor reads that are spliced into the audio: MinusPod or Podly on the home
  server (Whisper transcript + the home llama-server marks the ads), the phone subscribes to its cleaned feed URL;
  downloading episodes for offline listening; a grid of show artwork as in the mockup.
- **Notes:** making, renaming and moving folders on the phone (today they come from Alfred or the file system).

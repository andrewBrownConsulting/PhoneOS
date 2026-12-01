# PhoneOS V2

Read [docs/MISSION.md](docs/MISSION.md) first. Priority 1 is time to market, priority 2 is performance.
Use off-the-shelf software for everything that is not the Pad, the app screens or the AI tools, and write
the least code possible. No code comments.

- Stack: postmarketOS on the OnePlus 6 (V1's phone and scripts live in ~/LocalStorage/PhoneOS, which is the
  reference for phone access: SSH over USB at 172.16.42.1 or Wi-Fi 192.168.1.112, user `user`, see its
  scripts/ssh.sh and scripts/phone-lock.sh). Session: cage (one-app kiosk). Camera: libcamera through
  GStreamer `libcamerasrc`. Apps: Python + GTK4 (PyGObject).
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

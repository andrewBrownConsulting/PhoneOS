# PhoneOS V2

A Linux-based phone OS where gestures and AI are fully supported input methods.

## Priorities (Andy, 1 Dec 2026)

1. **Time to market.** Ship working features fast. Use known-good, off-the-shelf software for everything
   that is not PhoneOS's own (OS, kernel, drivers, display session, camera stack, media, keyboard, power,
   sensors). Write the least code that gets there. Custom code is only for what makes PhoneOS PhoneOS:
   the gesture Pad, the app screens, and the AI tools.
2. **Performance.** Every interaction feels instant. Heavy work runs in native, GPU-accelerated libraries
   (GStreamer, libcamera, Mesa), never in our glue code. Measure on the phone.

## Tenets (kept from V1)

1. **Always show the state of the device.** What is playing, recording, listening, uploading, offline or
   failing is always visible where you are looking. A state with no visible sign is a bug.
2. **A general OS.** Nothing above the hardware layer assumes one phone. The OnePlus 6 is the first device.
3. **Usability heuristics, for power users.** Nielsen's 10 heuristics: undo for destructive actions,
   errors that say what failed and offer a way out, hints on the Pad.
4. **Everything from the Pad.** The bottom third of the screen is the gesture Pad. Every action can be done
   with the thumb on the Pad; touching content is only a shortcut.
5. **AI has full control.** Every feature is also usable by the assistant through a tool the app declares.
6. **Animations show state, never delay it.**

## The screen: three programs (Andy, 1 Dec 2026)

The compositor shows three bands, each its own program: the status bar at the top, the focused app in the
middle, and the gesture Pad in the bottom third. The status bar and the Pad are always there and never
change size; switching apps only changes the middle. The Pad sends gestures to the focused app.

## The Pad (universal mapping, from V1)

The Pad is always exactly the bottom third of the screen. Never change its size, for any app or any reason
(Andy, 1 Dec 2026). Apps fit their content into the space above it.


Quick swipe up = back, a swipe up that starts on the Pad's bottom edge = home (Andy, 1 Dec 2026),
quick swipe down and left/right = the app's own, middle tap = action,
middle hold = long action. Sliding off the Pad cancels an action (not navigation). Invisible 45-degree
edge zones: a still tap on an edge = that edge's swipe. Hold-to-confirm fills the Pad's border.
Undo takes the top half of the Pad while it is available.

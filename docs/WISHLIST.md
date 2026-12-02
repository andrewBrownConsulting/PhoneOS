# Wishlist

Things we want but have not built, newest first. Each says why it waits.

- **Stereo speakers** (Andy, 2 Dec 2026; given up for now): the earpiece (WCD934x RX0, PCM 0, MultiMedia1)
  plays music fine from aplay, but PipeWire prepares the PCM twice and this kernel's q6asm-dai fails the second
  prepare ("Buffer already allocated", DSP error 9), leaving the DSP stream stuck until a reboot. Routing the
  speaker's MultiMedia3 to SLIMBUS_0_RX as well silenced the speaker. Needs a q6asm-dai fix (close before a second
  prepare) or a kernel with it.
- **Voice self-training:** a "forget my recordings" option (the clips live on the home server), and a GPU there
  to make the nightly training and the 4B model fast.
- **Alfred:** a spoken reply (Piper, V1's en_GB-alan-medium voice), Gallery tools, and context that changes
  (what's playing, Wi-Fi, headphones) without breaking the cached summon prompt.
- **Microphone after a bad boot:** on boots where SLIMbus logs "QMI wait timeout" every microphone records
  silence until a reboot (not every time: the 2 Dec 02:37 boot logged it and the mics worked). Alfred and Train my voice
  now notice all-zero recordings and say a restart fixes it; recovering without a reboot needs the kernel fix.
- **Rear camera** (disabled, REAR = False in camera.py): the imx519 sometimes times out on its I2C bus when it
  starts streaming and stays broken until a reboot. Needs a kernel or driver fix.
- **Camera on sleep:** release the camera when the screen sleeps with Camera in front.
- **Keyboard:** the suggestion bar, the enlarged key above the thumb, hold space to move the cursor.
- **Notes:** folders, pinned notes, checklists.
- **Music:** remember the queue across restarts.
- **Wi-Fi:** the speed test from the mockup.

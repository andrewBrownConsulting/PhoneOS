# Wishlist

Things we want but have not built, newest first. Each says why it waits.

- **Voice fine-tune at home** (Andy, 2 Dec 2026): Settings shows sample sentences; I hold the Pad and read each
  aloud, and the phone saves the recording with its text. With 50-200 of them, fine-tune whisper on a PC with a
  GPU to learn my accent and phrasing, then copy the model back to the phone. Training cannot run on the phone.
  Until then the same sample lines could steer whisper as its prompt (names, places, my phrases).
- **Alfred:** a spoken reply (Piper, V1's en_GB-alan-medium voice), summon from anywhere with a power-button
  hold, and tools so Alfred can drive the apps (Music, Wi-Fi, Headphones, Camera, Notes).
- **Microphone after a bad boot:** on boots where SLIMbus logs "QMI wait timeout" every microphone records
  silence until a reboot. Detect it and recover, or find the kernel fix.
- **Rear camera** (disabled, REAR = False in camera.py): the imx519 sometimes times out on its I2C bus when it
  starts streaming and stays broken until a reboot. Needs a kernel or driver fix.
- **Camera on sleep:** release the camera when the screen sleeps with Camera in front.
- **Keyboard:** the suggestion bar, the enlarged key above the thumb, hold space to move the cursor.
- **Notes:** folders, pinned notes, checklists.
- **Music:** remember the queue across restarts.
- **Wi-Fi:** the speed test from the mockup.

# Sawt - صوت

A voice-first chat for blind users. Everything on screen is read aloud, messages are dictated by voice, incoming messages are read automatically, controls are very large, and pictures are described in words.

Free tools only: Python, Flask, SQLite, Pillow, pywebview. The browser's built-in speech engine does the speaking and listening. Nothing is published online and nothing costs money.

## Run

    pip install flask pywebview pillow
    python app.py          # opens Sawt in its own desktop window
    python app.py --web    # web version, opens http://127.0.0.1:5057 in the browser

Demo accounts (made on first run, password `demo1234`): `layla`, `omar`, `mona`. Anyone can also create a real account on the sign-in screen and chat with other accounts. Messages are stored in the file `sawt` (SQLite) next to the app.

## What it does

- Reads every screen when it opens, and each button or field when it is selected (can be turned off).
- Press R to read the screen again, Escape to stop speaking, M inside a chat to record a message.
- Dictation: the big microphone button records; the app reads back what it heard; say "send" or press Send.
- Incoming messages are read automatically as they arrive, in any screen, with the sender's name.
- Pictures: the sender can add a short description. The app also describes every picture itself: wide/tall, dark/bright, dominant colours, and the colours of the top, bottom, left, right and middle. This is made offline and free from the pixels, so it tells colours and layout, not objects.
- Voice settings: speaking speed, pitch, volume, choice of voice (the voices installed on the device), test button.
- Appearance: Arabic or English (full RTL), light/dark/automatic with a big dark-mode button in the top corner, three colour palettes, three text sizes.

Note: voice input uses the browser's speech recognition. In Chrome and Edge it needs an internet connection; typing always works as well.

## Backups

`backup.py` keeps a daily copy of the database in `backups/` next to it (outside the served web folder), keeping the newest 14. A copy is made on the first start of each day; for a fixed daily time, schedule `python backup.py` in Windows Task Scheduler. Each copy passes an integrity check before it counts.

Check a backup any time with `python restore_test.py` (compares the newest copy with the live database). To restore: close the app, copy the chosen `backups/sawt-YYYY-MM-DD.db` over the `sawt` database file, start the app.

## Security notes

- Sessions expire after 7 days; the cookie is HttpOnly, SameSite=Lax and Secure over HTTPS.
- Login (8 failures / 5 min per client and username) and sign-up (10 / hour per client) are throttled in memory, per process. Behind several workers, use a shared store.
- Cross-site POST/PUT requests are refused (Origin check). Responses carry CSP, nosniff, no-referrer and no-store for the API.
- Passwords: 6 to 128 characters. Usernames: 3 to 32 ASCII letters, digits, `_` or `.`.
- Pictures are re-encoded to JPEG (drops EXIF/GPS), rotated by EXIF before description, and limited to 40 megapixels; the web page shrinks them to 1600 px before upload.
- Every account can see every other account in the contact list. Fine for a demo, but add contacts/invites before real use.
- The demo accounts are public. Do not put private messages in them.

## Windows .exe (same recipe as the other projects)

auto-py-to-exe: Script Location `app.py`, One File, Window Based, Add Folder `web` -> `web` and `data` -> `data`, icon `Sawt.ico`, name `Sawt`, and these hidden imports: `webview`, `webview.platforms.winforms`, `webview.platforms.edgechromium`, `clr`, `clr_loader`. Keep the exe and the `sawt` data file in the same folder.

## Tests

    pip install pytest playwright
    python -m pytest -q

`tests/test_api.py` checks accounts, real messages between accounts, privacy of images, settings and the colour naming. `tests/test_ui.py` opens the real page in Chrome with a recording speech engine and checks that screens, incoming messages and picture descriptions are really spoken, that the speaking rate is applied, Arabic is RTL, the dark-mode button is in the corner and large, and every button is at least 56 px tall.

## Diagrams

`docs/erd.png` (database), `docs/flow.png` (how the parts talk), `docs/usecase.png` (use cases). Sources are the `.dot` files.

## Credits

Seed photo: "Sunset at Porto Covo" by Alvesgaspar, Wikimedia Commons, CC BY-SA / GFDL.

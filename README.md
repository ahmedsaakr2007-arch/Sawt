# Sawt - صوت

A voice-first chat for blind users. Sawt reads every screen and every control aloud in its own voice, messages are dictated by voice, incoming messages are read automatically, controls are very large, and pictures are described in words.

Free tools only: Python, Flask, SQLite, Pillow, pywebview. The browser's built-in speech engine does the speaking and listening. Nothing is published online and nothing costs money.

## Run

    pip install flask pywebview pillow
    python app.py          # opens Sawt in its own desktop window
    python app.py --web    # web version, opens http://127.0.0.1:5057 in the browser

Demo accounts (made on first run, password `demo1234`): `layla`, `omar`, `mona`. Anyone can also create a real account on the sign-in screen and chat with other accounts. Messages are stored in the file `sawt` (SQLite) next to the app.

## Encryption

Message text, pictures and session tokens are encrypted at rest (AES-256-GCM; the session table keeps only a hash of each token) and passwords are stored as Argon2id hashes. The key is `sawt.key` next to the database, created on first run with mode 0600, or `SAWT_KEY` in the environment. **Copy the key together with the database**: the daily backup holds the database only, and without the key its messages cannot be read. Existing databases are converted with `python migrate_encrypt.py --db sawt`. Details and proof: [docs/encryption.md](docs/encryption.md).

## What it does

- Reads every screen when it opens, and each button or field when it is selected (can be turned off).
- Press R to read the screen again, Escape to stop speaking, M inside a chat to record a message.
- Dictation: the big microphone button records; the app reads back what it heard; say "send" or press Send.
- Incoming messages are read automatically as they arrive, in any screen, with the sender's name.
- Pictures: the sender can add a short description. The app also describes every picture itself: wide/tall, dark/bright, dominant colours, and the colours of the top, bottom, left, right and middle. This is made offline and free from the pixels, so it tells colours and layout, not objects.
- Voice settings: speaking speed, pitch, volume, choice of voice (the voices installed on the device), test button.
- Appearance: Arabic or English (full RTL), light/dark/automatic with a big dark-mode button in the top corner, three colour palettes, three text sizes.

Note: voice input uses the browser's speech recognition. In Chrome and Edge it needs an internet connection; typing always works as well.

## Screens

All of these were taken by clicking through the running app in a browser (1280x800, English, large text): signing in, opening a chat, opening settings, and letting the tour open on its own.

![The chat list with the spoken summary line](screenshots/sw-chats.png)
![A chat with a picture and its description](screenshots/sw-chat.png)
![Settings, with screen reader mode at the top](screenshots/sw-settings.png)
![The first step of the tour](screenshots/sw-tour.png)
![The chat list in dark mode](screenshots/sw-dark.png)

A 30-second recording of the app in use is in [evidence/sawt-demo.mp4](evidence/sawt-demo.mp4). The narration is a synthetic voice: the recording was made in a headless browser, where the device's own speech voices are not available, so the spoken part is generated separately and laid over the picture. What you see is the real app; what you hear is not the app's voice.

The app describes a picture in these words, and the README uses the same words: "Colours and layout, read from the picture itself:" followed by the size, the light or dark tone, the main colours and the colour of the top, bottom, left, right and middle. It describes colours and layout, not objects, because the description is made offline from the pixels.


## Screen readers

Sawt has a screen reader mode: a switch in settings that stops Sawt's own voice, so the device's screen reader can speak without two voices at once. The app also labels its controls (ARIA names, roles and states), announces through a polite live region, and offers a five-step tour.

What is checked: the tests in `tests/test_ui.py` run the page in Chrome and check the labels, the live region, the focus moves, the tour and that Sawt keeps quiet when the mode is on.

What is not checked: no real screen reader was used. TalkBack, VoiceOver and NVDA were not tried, so how they announce these screens, when they pick up the live region, and whether the hint and the field label overlap on the first focus are not verified. Screen reader mode is the dependable path; the automatic hint is only a hint.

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

The delivered archive gives **32 passed, 0 failed, 0 skipped**, with Playwright installed and Chrome present. An earlier delivery reported 19 passed and 1 skipped; that count was wrong, because the UI tests never ran - the whole module skipped itself when Playwright was missing.

## Diagrams

`docs/erd.png` (database), `docs/flow.png` (how the parts talk), `docs/usecase.png` (use cases). Sources are the `.dot` files.

## Credits

Seed photo: "Sunset at Porto Covo" by Alvesgaspar, Wikimedia Commons, CC BY-SA / GFDL.

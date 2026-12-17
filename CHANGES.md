# Changes - Sawt, change list 05

## Incoming messages in screen-reader mode (17 December)

**What was wrong.** Screen-reader mode silences Sawt so the device's own screen reader can speak, and that part worked. But nothing told the screen reader that a message had arrived. `pollInbox` handed every new message to `speak()`, which returns immediately in that mode, and the message list is `aria-live="off"`, so both voices were quiet at once. A blind user sat in a chat, a message arrived, and nothing said so. That is worse than having no screen-reader mode at all: the app looks like it is working.

**What changed.**

- `pollInbox` sends a new message to `srAnnounce` when screen-reader mode is on, and still to `speak` when it is off. The text is the same `msgSpeech` line Sawt says aloud, so the sender comes first: "Omar عمر يقول: ...".
- `srAnnounce` now queues announcements and reads them one at a time, 1.2 s plus 30 ms per character apart, at most 6 s. Two messages that arrive together are both announced, in order. Replacing the region's text, which is what it did before, announces only the last one.
- Sawt's own voice stays silent in that mode, so nothing is said twice, and `auto_read` still gates it: with automatic reading off nothing is announced either way.
- New test: `tests/test_ui.py::test_incoming_text_is_announced_in_screen_reader_mode`. It turns screen-reader mode on through the API, sends two messages from another account, and checks both reached the live region, in order, with Sawt silent. It fails without the fix above.

**Proof.**

    python3 -m pytest tests -q
    49 passed

and a two-account run in the browser: screen-reader mode on, two messages sent 300 ms apart, both announced in `#srLive` 2.1 s apart, no speech from Sawt; the same account with the mode off still hears "Omar عمر يقول: ...".

**Still not checked.** No commercial screen reader was used: NVDA, JAWS, VoiceOver and TalkBack are not available on this machine. What is checked is the markup they read and the region they listen to.

## Encryption at rest (15 December)

**What was wrong.** Message text and pictures were stored in SQLite as they were written, and the session table held the session token itself. Anyone who got the file, or one of the 14 daily copies in `backups/`, read every conversation and could take over any session that was still live. Passwords were already hashed (werkzeug scrypt), so those were not exposed.

**What changed.**

- Message text and pictures are sealed with AES-256-GCM into new columns, `messages.body_enc` and `messages.image_enc`. Every value gets its own random 96-bit nonce, and the row id is bound into the seal, so a sealed value copied into another message does not open.
- The session table stores `sha256:<hash>` of the token, never the token. A copy of the database is no longer a set of live sessions.
- Passwords are now Argon2id (19 MiB, t=2, p=1). Hashes written by the old build still verify, and are replaced with Argon2id at the user's next successful login.
- The key is `SAWT_KEY` in the environment, or `sawt.key` beside the database created on first run with mode 0600. `app.logger` prints which one at startup, never the key. `docs/encryption.md` says where it lives and what a fresh machine does.
- `migrate_encrypt.py` seals an existing database: it adds the columns, seals every plaintext message, hashes every plaintext session token, reads each value back before clearing the plaintext, and is safe to run twice. Live sessions survive it, because the client keeps the token and the table keeps its hash.
- `crypto_std.py` is copied unchanged from `dev-standards/python/crypto_std.py`; the rules behind it are in `dev-standards/docs/crypto-standard.md`.
- Dependencies added: `cryptography==51.0.1`, `argon2-cffi==25.1.0`. CI now runs the whole `tests` directory instead of two files.

**Proof.**

    python3 -m pytest tests -q
    31 passed, 1 skipped

The new file is `tests/test_crypto_at_rest.py`. Removing the protection makes it fail, which is the point: with `send_message` writing the plaintext body and image straight into the table again, the same command gives

    4 failed, 6 passed
    FAILED test_message_plaintext_never_reaches_the_database
    FAILED test_picture_is_sealed_and_still_served
    FAILED test_one_changed_byte_is_not_shown
    FAILED test_value_moved_to_another_row_is_not_shown

What the tests hold: after a message is sent, the plaintext is absent from the database file itself; a flipped byte in a sealed value shows `[unreadable]` instead of the text; a sealed value copied into another message does not open; the stored session token is not the cookie and does not authenticate; new passwords are `$argon2id$`; a werkzeug hash still logs in and comes back as Argon2id; a row written before encryption still reads; the migration seals a plaintext row and keeps its session valid; the keyfile is created `0600` beside the database.


# Changes - Sawt, change list 04

## Account isolation fix (13 December)

**What was wrong.** `GET /api/contacts` returned every row in `users` except the caller, so any signed-in account could list the username and display name of every other account in the database, including strangers, without ever having exchanged a message with them. The audit flagged it as "every account sees all accounts". Message content was not exposed: threads, pictures and the inbox were already scoped to the two people in the conversation (checked route by route and proven by test below). The fault was the account directory.

**What changed.**

- `GET /api/contacts` now returns only accounts this user has exchanged at least one message with, in either direction. The unread count and last message are unchanged.
- New `GET /api/find?username=<exact>` returns one account (id, username, display_name) or 404. It excludes yourself, and it is throttled (`FIND_LIMIT`, 30 lookups per 5 minutes per client) so it cannot be used to walk a list of names.
- The chats screen has a "Find someone by username" field and a Find button (a form, so Enter works), announced through its `aria-label`, with the error "No account with that username" when nothing matches. The empty-list line now says to type a username instead of asking a friend to create one. Strings added in English and Arabic.
- Nothing else in the app changed: same routes, same message scoping, same speech behaviour.

**Proof.**

    python3 -m pytest tests -q
    34 passed in 54.22s

Two new tests carry the fix: `test_new_account_cannot_list_everyone_but_can_find_one` (a fresh account's contact list is empty while three other accounts exist; the exact-username lookup finds one; after one message only that person appears, on both sides) and `test_one_account_cannot_read_another_pair_messages` (a stranger calling the API directly gets `[]` for another pair's thread and inbox, 404 for their picture, and cannot mark their messages read).

Against the running app over HTTP, as a newly registered account `zara` in a seeded database: `/api/contacts` -> `[]`, `/api/find?username=omar` -> omar, `/api/find?username=bogus99` -> 404, `/api/messages/1` -> `[]`, `/api/image/1` -> 404, then one message to omar and the list holds omar only. Screenshots of the chats screen with the new field, and of the chat it opened: `sawt-chats-with-find.png`, `sawt-chat-from-find.png`.


## Correction after the tester's run (second delivery)

Two things were wrong in the first delivery and are fixed here.

1. **Auto-detection silenced the app.** Screen reader mode used to switch itself on for the session on any `focusin` not preceded by a `pointerdown`, and `srOn()` then made `speak()` return before the speech engine. A keyboard-only user tabbing into the login form got a silent app they never asked for. Detection now never silences anything: it sets `S.srHinted`, announces once through the polite live region, and stops. `srOn()` reads only the stored `sr_mode` setting, so speech stops only when the user turns the switch on. Nothing in the app can now silence itself.
2. **The test count was wrong.** The first delivery reported "19 passed, 1 skipped". The 13 tests in `tests/test_ui.py` never ran: the module calls `pytest.importorskip("playwright.sync_api")`, and playwright was not installed here, so the whole module was skipped at import and counted as one skip. Seven of those tests then failed for the tester. The counts below come from the delivered archive with playwright installed.

### Test counts, from the unzipped archive

`python3 -m playwright --version` -> 1.65.3, Chrome at `/usr/bin/google-chrome`, no skipped tests:

    python3 -m pytest tests -q
    32 passed in 56.18s

All seven tests the tester named pass: `test_screen_is_read_aloud_on_login`, `test_incoming_text_is_read_automatically`, `test_incoming_image_is_described`, `test_arabic_is_rtl_and_reads_arabic`, `test_speaking_rate_is_applied`, `test_screen_reader_mode_keeps_sawt_quiet`, `test_chat_list_has_one_spoken_summary`. Zero skipped: the desktop pywebview test now skips itself only when pywebview is missing, and it is reported as skipped when it does - it is not counted as a pass.

Built from `9417fad` on https://github.com/ahmedsaakr2007-arch/Sawt. Read-only clone: nothing was pushed. Every screenshot below was captured by clicking through the running app in a browser; nothing was produced by calling a function or a route directly.

## 28.1 Screen reader mode

- A `sr_mode` switch in settings ("Screen reader mode"), stored per user.
- When it is on, Sawt stops speaking on its own: `speak()` returns before it reaches the speech engine, and "Read screen" moves focus to the main region instead of talking, so the device's own screen reader can do the talking. `aria-live` announcements still go to the screen reader through the polite live region `#srLive`.
- Detection only offers the switch. A `focusin` arriving with no pointer press before it is taken as a hint that a screen reader may be running; the app then says once, through the polite live region, that screen reader mode is in Settings, and stops there. It never turns the mode on and never silences speech by itself. A browser page cannot ask whether a screen reader is running, so the switch is the only thing that changes behaviour.
- `web/app.js`, `web/i18n.js`, `web/index.html`, `web/style.css`.

## 28.2 A test that fails when a control has no accessible name

- `tests/test_ui.py`: `test_every_control_has_an_accessible_name` walks the chat list, one chat and settings, and fails if any button, link, input, select or dialog has no accessible name (aria-label, aria-labelledby, visible text, or a label pointing at it).
- `NAME_JS` in the same file is the in-page collector the test uses.

## 28.3 One spoken summary at the top of the chat list

- `summaryLine()` builds one sentence: "2 unread in 2 chats.", "1 unread in 1 chat.", or "No unread messages."
- It renders as `#summary` above the list with `aria-live="polite"`, and it is the first thing "Read screen" says on that screen.
- Singular and plural are separate strings in both languages.

## 28.4 Picture description wording

- The app now prints the same words the README uses: "Colours and layout, read from the picture itself:" / "الألوان والتوزيع، مقروءة من الصورة نفسها:" followed by the details. `imgAuto` in `web/i18n.js`; the README's Screens section repeats the sentence.

## 28.5 A spoken five-step first-run tour, replayable from settings

- Five steps: chats, speaking a message, hearing messages, pictures, settings.
- It opens by itself once for a new account (`tour_done`), is a `role="dialog"` with `aria-labelledby`, moves focus to the step title, and speaks each step unless screen reader mode is on.
- "Play the tour again" in settings replays it at any time.

## 28.6 Screenshots and a 30-second recording

- `screenshots/`: five shots at 1280x800, English, large text, taken by clicking through the app - chat list (light), one chat with a picture and its description, settings, the tour, and the chat list in dark mode.
- `evidence/sawt-demo.mp4`: 30.9 s, 1280x800, h264 + aac, 410 KB. Made by driving the app in a headless browser: sign in, chat list with the summary, open the chat with the picture, settings, the tour. **The narration is a synthetic voice (gTTS).** The headless browser has no speech voices installed, so the app's own speech cannot be heard in a recording; the voice you hear was generated separately and laid over the picture. The picture is the real app, the voice is not the app's voice.

## Settings table migration

`data/schema.sql` gains `sr_mode INTEGER NOT NULL DEFAULT 0` and `tour_done INTEGER NOT NULL DEFAULT 0` on `settings`. Existing databases are upgraded on start: `ensure_settings_columns(con)` runs `ALTER TABLE settings ADD COLUMN` for each column that is missing, right after the schema script, so an old database keeps its rows and gains the two columns at their defaults. `SETTING_FIELDS` accepts both as booleans, and `settings_of()` returns them as booleans.

Test: `tests/test_api.py::test_old_database_gains_the_new_settings` builds a database with the old 11-column `settings` table, opens the app on it, and checks both fields default to false and can be set.

## Tests

`python3 -m pytest tests -q` -> **32 passed, nothing skipped** (playwright 1.65.3 installed, Chrome at /usr/bin/google-chrome). The earlier "19 passed, 1 skipped" was wrong: the 13 tests in tests/test_ui.py were skipped at import because playwright was missing, and seven of them failed for the tester.

New tests: `test_old_database_gains_the_new_settings`, `test_every_control_has_an_accessible_name`, `test_screen_reader_mode_keeps_sawt_quiet`, `test_chat_list_has_one_spoken_summary`, `test_tour_has_five_steps_and_replays_from_settings`.

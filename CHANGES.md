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

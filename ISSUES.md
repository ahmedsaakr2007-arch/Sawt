# Issues - Sawt, change list 04

## Verified, and how

- **Settings migration, from the delivered archive.** The zip was unzipped clean, a database was built from the previous schema (no `sr_mode`, no `tour_done`), and the app was started from the unzipped files on that database. `/api/me` returned both fields as `false`, `PUT /api/settings` stored them, and the row was read back from SQLite. Commands and output are in the report next to the zip name.
- **Accessible names.** `test_every_control_has_an_accessible_name` runs against the unzipped copy and passes for the chat list, a chat and settings.
- **Screen reader mode keeps Sawt quiet.** `test_screen_reader_mode_keeps_sawt_quiet` drives the page in a real browser: with the mode on, no speech call reaches the speech engine; with it off, one does.
- **Screenshots and the recording.** Each was made by clicking through the running app. The tour shot is the tour opening by itself for an account that had not seen it.
- **Picture description wording** appears in the app, in the message and in the README in the same words (the tour describes pictures in its own shorter sentence).

## Not verified, and why

- **Screen reader behaviour on a real screen reader (TalkBack, VoiceOver, NVDA).** Not observed. The tests check the DOM - accessible names, roles, live regions, focus moves - not what a screen reader announces. Whether a given screen reader announces `#summary` and `#srLive` at the right moment needs a real device and a real screen reader.
- **Auto-detection of a screen reader.** It is a heuristic: focus arriving with no pointer press before it. In the first delivery it turned screen reader mode on by itself and silenced the app; that fired for keyboard-only users, who got a silent app they never chose. That was a real defect, not a risk: it is fixed in this delivery. Detection now only announces once that the switch exists. It still cannot ask the browser whether a screen reader is running, and it may still fail to fire on a device where the screen reader starts with a tap - a missed hint now costs nothing, because nothing is silenced.
- **The first delivery's test count was wrong.** 19 passed and 1 skipped was reported; the 13 browser tests in tests/test_ui.py had been skipped at import because playwright was not installed, and seven of them failed for the tester. playwright is installed here now, all 32 tests run, and the count in CHANGES.md comes from the unzipped archive.
- **The recording's audio.** The narration is synthetic and was generated outside the app, because a headless browser has no speech voices. The recording therefore does not demonstrate the app's own voice; it demonstrates the screens and the order a user meets them.
- **Desktop window (`python app.py`).** Not run: pywebview and a display are not available here, so that test skips itself.

## Judgment calls

- The two new settings sit at the top of settings under "Screen reader and help", above the voice sliders, because they are the two controls a screen reader user needs first. The voice controls keep their place below.
- Singular and plural got their own strings ("1 unread in 1 chat.") instead of a number glued to a plural word, so the sentence reads correctly when spoken.
- Screen reader mode still lets the polite live region speak to the screen reader; only Sawt's own voice is silenced. Two voices talking at once is the problem the item names, not all announcements.

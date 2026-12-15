# Encryption in Sawt

The rules are in `dev-standards/docs/crypto-standard.md`. This page is what they
mean for this app, and what to do when you run it somewhere new.

## What is sealed, and what is not

| Stored | How |
| --- | --- |
| Message text (`messages.body_enc`) | AES-256-GCM, one random nonce per message, bound to the row id |
| Message pictures (`messages.image_enc`) | AES-256-GCM, same rule |
| Session tokens (`sessions.token`) | only `sha256:<hash>` is stored; the token itself lives in the browser cookie |
| Passwords (`users.password_hash`) | Argon2id (19 MiB, t=2, p=1); older werkzeug hashes still verify and are replaced on the next login |
| Usernames, display names, timestamps, read marks, picture description | plain, because the app sorts, joins and filters on them |
| Settings | plain: they are not personal data |

The `body` and `image` columns are kept for one reason: a database written by an
older build has its messages there. Reads prefer `body_enc` and fall back to
`body`, so both work. After `migrate_encrypt.py` runs, `body` is empty and
`image` is NULL for every migrated row.

## Where the key lives

One 32-byte key, in one of two places, checked in this order:

1. `SAWT_KEY` in the environment, base64 or hex. This is how it is set on a
   server, in a CI secret, or in a launcher script.
2. `sawt.key` next to the database file, created on first run with mode `0600`.
   This is the desktop case: `python app.py` just works.

`app.logger.info("encryption key: ...")` prints which one was used at startup.
It prints the location, never the key.

**A fresh machine** with no key makes a new one and runs. New messages are
sealed with it. Rows sealed with a different key cannot be read on that machine:
they show `[unreadable]` and the app logs a warning, it does not crash and it
does not show the ciphertext.

**So: copy `sawt.key` together with the database.** The daily dump in
`backups/` holds the database only. A dump without the key is not a backup, it
is noise. The key is not put in the dump on purpose: a backup that carries the
key next to the ciphertext is not encrypted.

## Existing databases

    python migrate_encrypt.py --db sawt --dry-run   # what it would do
    python migrate_encrypt.py --db sawt             # do it

It adds the two columns if they are missing, seals every plaintext message,
hashes every plaintext session token, reads each sealed value back and compares
it before clearing the plaintext, and is safe to run twice. Sessions stay valid
across the migration: the client keeps the token, the table keeps its hash.

## Building the desktop app

`cryptography` and `argon2-cffi` ship compiled wheels, and PyInstaller collects
both with its standard hooks. Build as usual, then run the built app once on a
machine that has never had it, and check that it creates `sawt.key` beside the
database and that a message survives a restart.

## Proving it

    python -m pytest tests -q

`tests/test_crypto_at_rest.py` is the part that matters. It fails if a message
or a picture is stored as itself, if a changed byte is shown as if nothing
happened, if a sealed value moved to another message still opens, if the session
table holds the token the browser holds, or if new passwords are not Argon2id.

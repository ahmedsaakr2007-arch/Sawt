#!/usr/bin/env python3
"""Seal the rows a database already has, and hash the session tokens in it.

    python migrate_encrypt.py --db sawt --dry-run     # report only
    python migrate_encrypt.py --db sawt               # do it, then verify every row

It is safe to run twice: a row that is already sealed is left alone. Nothing is
blanked until its sealed copy has been read back and compared, and the plaintext
columns are only cleared at the end, so a failure in the middle leaves the data
readable by the running app.
"""
import argparse
import os
import sqlite3
import sys

import crypto_std


def keyring_for(db_path):
    keyfile = os.path.join(os.path.dirname(os.path.abspath(db_path)), "sawt.key")
    return crypto_std.load_keyring("SAWT_KEY", keyfile)


def aad(mid, column):
    return "sawt:messages:%d:%s" % (mid, column)


def migrate(db_path, dry_run=False):
    ring, source = keyring_for(db_path)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    have = {r[1] for r in con.execute("PRAGMA table_info(messages)")}
    for name, kind in (("body_enc", "TEXT"), ("image_enc", "BLOB")):
        if name not in have:
            if dry_run:
                print("would add column messages.%s" % name)
            else:
                con.execute("ALTER TABLE messages ADD COLUMN %s %s" % (name, kind))
    con.commit()

    print("key: %s" % source)
    todo = con.execute(
        "SELECT * FROM messages WHERE (body <> '' AND (body_enc IS NULL OR body_enc = ''))"
        " OR (image IS NOT NULL AND (image_enc IS NULL OR image_enc = ''))").fetchall()
    print("messages to seal: %d" % len(todo))
    sealed = 0
    for row in todo:
        mid = row["id"]
        body_enc = row["body_enc"] or ring.encrypt(row["body"] or "", aad=aad(mid, "body"))
        image_enc = row["image_enc"] or (
            ring.encrypt(row["image"], aad=aad(mid, "image")) if row["image"] else None)
        if ring.decrypt(body_enc, aad=aad(mid, "body")) != (row["body"] or ""):
            raise SystemExit("row %d did not read back; nothing cleared" % mid)
        if image_enc is not None and ring.decrypt_bytes(image_enc, aad=aad(mid, "image")) != row["image"]:
            raise SystemExit("row %d image did not read back; nothing cleared" % mid)
        if dry_run:
            continue
        con.execute("UPDATE messages SET body_enc=?, image_enc=?, body='', image=NULL WHERE id=?",
                    (body_enc, image_enc, mid))
        sealed += 1
    if not dry_run:
        con.commit()

    sessions = con.execute("SELECT token FROM sessions WHERE token NOT LIKE 'sha256:%'").fetchall()
    print("session tokens to hash: %d" % len(sessions))
    if not dry_run:
        for row in sessions:
            con.execute("UPDATE sessions SET token=? WHERE token=?",
                        (crypto_std.token_hash(row["token"]), row["token"]))
        con.commit()

    left = con.execute(
        "SELECT COUNT(*) FROM messages WHERE (body <> '' AND (body_enc IS NULL OR body_enc = ''))"
        " OR (image IS NOT NULL AND (image_enc IS NULL OR image_enc = ''))").fetchone()[0]
    print("%s: sealed %d messages, hashed %d tokens, %d left to seal"
          % ("dry run" if dry_run else "done", sealed, len(sessions), left))
    return 0 if left == 0 or dry_run else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("SAWT_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "sawt"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not os.path.isfile(args.db):
        raise SystemExit("database not found: %s" % args.db)
    sys.exit(migrate(args.db, args.dry_run))

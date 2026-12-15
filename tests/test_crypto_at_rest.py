"""What the database holds after a message is sent.

These are the tests that fail if the protection is removed: if a message body or
a picture is stored as itself, if a changed byte is shown as if nothing happened,
or if the session token in the table is the token the browser holds.
"""
import base64
import io
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as sawt
import crypto_std
import migrate_encrypt


@pytest.fixture()
def env(tmp_path):
    sawt._attempts.clear()
    path = str(tmp_path / "t.db")
    return sawt.create_app(path, seed=True).test_client(), path


def login(client, user="layla", password="demo1234"):
    return client.post("/api/login", json={"username": user, "password": password})


def jpeg(color=(10, 120, 200)):
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(out, "JPEG", quality=90)
    return out.getvalue()


def rows(path, sql, args=()):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def test_message_plaintext_never_reaches_the_database(env):
    client, path = env
    assert login(client).status_code == 200
    secret = "موعد التحليل يوم التلات الساعة عشرة"
    r = client.post("/api/messages/2", json={"body": secret})
    assert r.status_code == 201
    assert r.get_json()["body"] == secret
    raw = open(path, "rb").read()
    assert secret.encode("utf-8") not in raw
    stored = rows(path, "SELECT body, body_enc FROM messages ORDER BY id DESC LIMIT 1")[0]
    assert stored["body"] == ""
    assert stored["body_enc"].startswith(crypto_std.ENVELOPE)
    listed = client.get("/api/messages/2").get_json()
    assert listed[-1]["body"] == secret


def test_picture_is_sealed_and_still_served(env):
    client, path = env
    assert login(client).status_code == 200
    r = client.post("/api/messages/2", json={"body": "صورة", "image_b64": base64.b64encode(jpeg()).decode()})
    assert r.status_code == 201
    mid = r.get_json()["id"]
    raw = open(path, "rb").read()
    assert b"\xff\xd8\xff" not in raw
    got = client.get("/api/image/%d" % mid)
    assert got.status_code == 200 and got.data.startswith(b"\xff\xd8\xff")


def test_one_changed_byte_is_not_shown(env):
    client, path = env
    assert login(client).status_code == 200
    secret = "رسالة هتتعدل في الداتابيز"
    client.post("/api/messages/2", json={"body": secret})
    mid, sealed = rows(path, "SELECT id, body_enc FROM messages ORDER BY id DESC LIMIT 1")[0]
    head, body = sealed.rsplit(":", 1)
    raw = bytearray(crypto_std._b64d(body))
    raw[-1] ^= 0x01
    con = sqlite3.connect(path)
    con.execute("UPDATE messages SET body_enc=? WHERE id=?",
                (head + ":" + crypto_std._b64e(bytes(raw)), mid))
    con.commit()
    con.close()
    shown = client.get("/api/messages/2").get_json()
    assert shown[-1]["body"] == "[unreadable]"
    assert secret not in shown[-1]["body"]


def test_value_moved_to_another_row_is_not_shown(env):
    client, path = env
    assert login(client).status_code == 200
    client.post("/api/messages/2", json={"body": "الأولى"})
    client.post("/api/messages/2", json={"body": "التانية"})
    last = rows(path, "SELECT id, body_enc FROM messages ORDER BY id DESC LIMIT 2")
    con = sqlite3.connect(path)
    con.execute("UPDATE messages SET body_enc=? WHERE id=?", (last[1]["body_enc"], last[0]["id"]))
    con.commit()
    con.close()
    shown = client.get("/api/messages/2").get_json()
    assert shown[-1]["body"] == "[unreadable]"


def test_session_token_is_stored_as_a_hash(env):
    client, path = env
    assert login(client).status_code == 200
    cookie = client.get_cookie("sawt_token").value
    stored = rows(path, "SELECT token FROM sessions")[0]["token"]
    assert stored.startswith("sha256:") and cookie not in stored
    thief = sawt.create_app(path).test_client()
    thief.set_cookie("sawt_token", stored)
    assert thief.get("/api/me").status_code == 401


def test_new_passwords_are_argon2id(env):
    client, path = env
    assert client.post("/api/register", json={"username": "sara", "display_name": "Sara",
                                             "password": "abcd12"}).status_code == 200
    stored = rows(path, "SELECT password_hash FROM users WHERE username='sara'")[0]["password_hash"]
    assert stored.startswith("$argon2id$")
    assert "abcd12" not in stored


def test_an_older_password_hash_still_logs_in_and_is_replaced(env):
    from werkzeug.security import generate_password_hash

    client, path = env
    con = sqlite3.connect(path)
    con.execute("INSERT INTO users(username,display_name,password_hash) VALUES(?,?,?)",
                ("old", "Old", generate_password_hash("legacy-pass")))
    con.execute("INSERT INTO settings(user_id,lang) VALUES((SELECT id FROM users WHERE username='old'),'ar')")
    con.commit()
    con.close()
    assert login(client, "old", "legacy-pass").status_code == 200
    after = rows(path, "SELECT password_hash FROM users WHERE username='old'")[0]["password_hash"]
    assert after.startswith("$argon2id$")


def test_a_row_from_before_encryption_still_reads(env):
    client, path = env
    con = sqlite3.connect(path)
    con.execute("INSERT INTO messages(sender_id,recipient_id,kind,body) VALUES(1,2,'text','قديمة من غير تشفير')")
    con.commit()
    con.close()
    assert login(client).status_code == 200
    shown = client.get("/api/messages/2").get_json()
    assert shown[-1]["body"] == "قديمة من غير تشفير"


def test_migration_seals_what_is_there(tmp_path):
    path = str(tmp_path / "m.db")
    sawt.create_app(path, seed=False).test_client()
    con = sqlite3.connect(path)
    con.execute("INSERT INTO users(username,display_name,password_hash) VALUES('a','A','x')")
    con.execute("INSERT INTO users(username,display_name,password_hash) VALUES('b','B','x')")
    con.execute("INSERT INTO settings(user_id,lang) VALUES(1,'ar')")
    con.execute("INSERT INTO messages(sender_id,recipient_id,kind,body) VALUES(1,2,'text','رسالة قديمة')")
    con.execute("INSERT INTO sessions(token,user_id) VALUES('live-token',1)")
    con.commit()
    con.close()

    assert migrate_encrypt.migrate(path, dry_run=True) == 0
    assert rows(path, "SELECT body FROM messages")[0]["body"] == "رسالة قديمة"

    assert migrate_encrypt.migrate(path) == 0
    sealed = rows(path, "SELECT body, body_enc FROM messages")[0]
    assert sealed["body"] == "" and sealed["body_enc"].startswith(crypto_std.ENVELOPE)
    token = rows(path, "SELECT token FROM sessions")[0]["token"]
    assert token == crypto_std.token_hash("live-token")

    client = sawt.create_app(path).test_client()
    client.set_cookie("sawt_token", "live-token")
    assert client.get("/api/me").status_code == 200


def test_the_key_is_private_and_beside_the_database(tmp_path):
    path = str(tmp_path / "k.db")
    sawt.create_app(path, seed=False).test_client()
    keyfile = str(tmp_path / "sawt.key")
    assert os.path.exists(keyfile)
    assert oct(os.stat(keyfile).st_mode & 0o777) == "0o600"

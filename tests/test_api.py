import base64, io, os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as sawt


@pytest.fixture(autouse=True)
def _fresh_limits():
    """No test may inherit another test's throttle state."""
    sawt._attempts.clear()
    yield
    sawt._attempts.clear()


@pytest.fixture()
def client(tmp_path):
    sawt._attempts.clear()
    a = sawt.create_app(str(tmp_path / "t.db"), seed=True)
    return a.test_client()


def login(c, u="layla", p="demo1234"):
    return c.post("/api/login", json={"username": u, "password": p})


def png(color=(200, 30, 30), size=(80, 40)):
    from PIL import Image
    b = io.BytesIO(); Image.new("RGB", size, color).save(b, "PNG")
    return base64.b64encode(b.getvalue()).decode()


def test_seed_and_login(client):
    assert login(client).status_code == 200
    me = client.get("/api/me").get_json()
    assert me["username"] == "layla" and me["settings"]["rate"] == 1.0


def test_bad_login_and_auth_required(client):
    assert login(client, p="nope").status_code == 401
    assert client.get("/api/contacts").status_code == 401


def test_register_and_duplicate(client):
    r = client.post("/api/register", json={"username": "sara", "display_name": "Sara", "password": "abcd12", "lang": "en"})
    assert r.status_code == 200
    assert client.get("/api/me").get_json()["settings"]["lang"] == "en"
    assert client.post("/api/register", json={"username": "sara", "display_name": "X", "password": "abcd12"}).status_code == 409
    assert client.post("/api/register", json={"username": "a", "display_name": "X", "password": "abcd12"}).status_code == 400


def test_real_messages_between_accounts(client):
    login(client, "layla")
    omar = [c for c in client.get("/api/contacts").get_json() if c["username"] == "omar"][0]
    r = client.post("/api/messages/%d" % omar["id"], json={"body": "hello omar"})
    assert r.status_code == 201
    other = sawt.create_app(client.application.config["DB_PATH"]).test_client()
    login(other, "omar")
    new = other.get("/api/inbox/new?after=0").get_json()
    assert any(m["body"] == "hello omar" and m["sender_name"].startswith("Layla") for m in new)
    layla = [c for c in other.get("/api/contacts").get_json() if c["username"] == "layla"][0]
    assert layla["unread"] >= 1
    other.get("/api/messages/%d?mark=1" % layla["id"])
    layla = [c for c in other.get("/api/contacts").get_json() if c["username"] == "layla"][0]
    assert layla["unread"] == 0


def test_empty_and_self_message_rejected(client):
    login(client)
    me = client.get("/api/me").get_json()
    assert client.post("/api/messages/%d" % me["id"], json={"body": "x"}).status_code == 400
    other = client.get("/api/contacts").get_json()[0]["id"]
    assert client.post("/api/messages/%d" % other, json={"body": "  "}).status_code == 400


def test_image_description_meta_and_privacy(client):
    login(client)
    omar = [c for c in client.get("/api/contacts").get_json() if c["username"] == "omar"][0]
    r = client.post("/api/messages/%d" % omar["id"], json={"body": "red box", "image_b64": png()}).get_json()
    assert r["kind"] == "image" and r["meta"]["colors"][0] == "red" and r["meta"]["orientation"] == "landscape"
    assert client.get(r["image_url"]).status_code == 200
    mona = sawt.create_app(client.application.config["DB_PATH"]).test_client()
    login(mona, "mona")
    assert mona.get(r["image_url"]).status_code == 404


def test_bad_image(client):
    login(client)
    uid = client.get("/api/contacts").get_json()[0]["id"]
    assert client.post("/api/messages/%d" % uid, json={"image_b64": base64.b64encode(b"junk").decode()}).status_code == 400


def test_settings_clamped_and_validated(client):
    login(client)
    s = client.put("/api/settings", json={"rate": 9, "volume": -3, "theme": "dark", "palette": "c", "auto_read": False}).get_json()
    assert s["rate"] == 2.0 and s["volume"] == 0.0 and s["theme"] == "dark" and s["palette"] == "c" and s["auto_read"] is False
    assert client.put("/api/settings", json={"palette": "z"}).status_code == 400


def test_color_names():
    assert sawt.color_name(0, 0, 0) == "black" and sawt.color_name(255, 255, 255) == "white"
    assert sawt.color_name(20, 30, 220) == "blue" and sawt.color_name(30, 200, 40) == "green"


def test_security_headers_and_cookie_flags(client):
    r = client.post("/api/login", json={"username": "layla", "password": "demo1234"}, headers={"X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["Set-Cookie"] and "HttpOnly" in r.headers["Set-Cookie"]
    me = client.get("/api/me")
    assert me.headers["Cache-Control"] == "no-store"
    assert me.headers["X-Content-Type-Options"] == "nosniff"
    assert "default-src 'self'" in me.headers["Content-Security-Policy"]


def test_cross_site_post_refused(client):
    login(client)
    r = client.put("/api/settings", json={"rate": 1.5}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert client.put("/api/settings", json={"rate": 1.5}, headers={"Origin": "http://localhost"}).status_code == 200


def test_login_throttle(client):
    for _ in range(8):
        assert login(client, p="wrong-password").status_code == 401
    assert login(client, p="wrong-password").status_code == 429
    sawt._attempts.clear()


def test_settings_reject_nan_and_register_limits(client):
    login(client)
    assert client.put("/api/settings", data='{"rate": NaN}', content_type="application/json").status_code in (200, 400)
    assert client.get("/api/me").get_json()["settings"]["rate"] == 1.0
    assert client.post("/api/register", json={"username": "x" * 40, "display_name": "X", "password": "abcdef"}).status_code == 400
    assert client.post("/api/register", json={"username": "ok_user", "display_name": "X" * 80, "password": "abcdef"}).status_code == 400
    assert client.post("/api/register", json={"username": "ok_user", "display_name": 5, "password": "abcdef"}).status_code == 400


def test_exif_rotation_and_bad_image(client):
    from PIL import Image
    im = Image.new("RGB", (100, 40), (10, 200, 10))
    ex = im.getexif(); ex[274] = 6  # rotate 90: should be described as portrait
    b = io.BytesIO(); im.save(b, "JPEG", exif=ex)
    login(client)
    omar = [c for c in client.get("/api/contacts").get_json() if c["username"] == "omar"][0]
    r = client.post("/api/messages/%d" % omar["id"], json={"image_b64": base64.b64encode(b.getvalue()).decode()})
    assert r.status_code == 201 and r.get_json()["meta"]["orientation"] == "portrait"
    assert client.post("/api/messages/%d" % omar["id"], json={"image_b64": "not base64!!"}).status_code == 400


def test_hsts_only_over_https_and_no_demo_seed_by_default(tmp_path):
    app = sawt.create_app(str(tmp_path / "n.db"))          # no flag: no demo users
    c = app.test_client()
    assert c.post("/api/login", json={"username": "layla", "password": "demo1234"}).status_code in (400, 401, 403)
    assert "Strict-Transport-Security" not in c.get("/").headers
    h = c.get("/", headers={"X-Forwarded-Proto": "https"}).headers
    assert "max-age=" in h.get("Strict-Transport-Security", "")


def test_body_length_check_constraint(tmp_path):
    import sqlite3
    path = str(tmp_path / "c.db")
    sawt.create_app(path, seed=True)
    con = sqlite3.connect(path)
    try:
        con.execute("INSERT INTO messages(sender_id,recipient_id,kind,body) VALUES(1,2,'text',?)", ("x" * 4001,))
        raised = False
    except sqlite3.IntegrityError:
        raised = True
    con.close()
    assert raised, "overlong body must be rejected by the CHECK constraint"


def test_old_database_gains_the_new_settings(tmp_path):
    import sqlite3
    import app as sawt
    path = str(tmp_path / "old-sawt")
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE settings(user_id INTEGER PRIMARY KEY, rate REAL NOT NULL DEFAULT 1.0,
        pitch REAL NOT NULL DEFAULT 1.0, volume REAL NOT NULL DEFAULT 1.0, voice TEXT NOT NULL DEFAULT '',
        lang TEXT NOT NULL DEFAULT 'ar', theme TEXT NOT NULL DEFAULT 'system', palette TEXT NOT NULL DEFAULT 'a',
        text_size TEXT NOT NULL DEFAULT 'xl', auto_read INTEGER NOT NULL DEFAULT 1, read_on_focus INTEGER NOT NULL DEFAULT 1)""")
    con.commit(); con.close()
    a = sawt.create_app(path, seed=True)
    c = a.test_client()
    assert c.post("/api/login", json={"username": "layla", "password": "demo1234"}).status_code == 200
    st = c.get("/api/me").get_json()["settings"]
    assert st["sr_mode"] is False and st["tour_done"] is False
    got = c.put("/api/settings", json={"sr_mode": True, "tour_done": True}).get_json()
    assert got["sr_mode"] is True and got["tour_done"] is True


def test_new_account_cannot_list_everyone_but_can_find_one(client):
    """A fresh account must not get a directory of every user, and must still be able
    to start a chat by typing an exact username."""
    assert login(client).status_code == 200
    layla = client.get("/api/me").get_json()
    assert client.post("/api/register", json={"username": "zara", "display_name": "Zara",
                                              "password": "secret123"}).status_code == 200
    assert client.get("/api/me").get_json()["username"] == "zara"

    assert client.get("/api/contacts").get_json() == []

    found = client.get("/api/find?username=layla")
    assert found.status_code == 200 and found.get_json()["display_name"] == layla["display_name"]
    assert client.get("/api/find?username=nobody-here").status_code == 404
    assert client.get("/api/find?username=").status_code == 400

    zara_id = client.get("/api/me").get_json()["id"]
    assert client.post("/api/messages/%d" % layla["id"], json={"body": "hello"}).status_code == 201
    names = [c["username"] for c in client.get("/api/contacts").get_json()]
    assert names == ["layla"]

    other = sawt.create_app(client.application.config["DB_PATH"]).test_client()
    other.post("/api/login", json={"username": "layla", "password": "demo1234"})
    assert "zara" in [c["username"] for c in other.get("/api/contacts").get_json()]
    assert zara_id


def test_one_account_cannot_read_another_pair_messages(client):
    """Direct API calls, not the UI: a stranger must not read a conversation, its
    pictures, or mark its messages read."""
    assert login(client).status_code == 200
    layla = client.get("/api/me").get_json()
    omar_id = [c["id"] for c in client.get("/api/contacts").get_json() if c["username"] == "omar"][0]
    text = client.post("/api/messages/%d" % omar_id, json={"body": "private hello"})
    pic = client.post("/api/messages/%d" % omar_id, json={"body": "a picture", "image_b64": png()})
    assert text.status_code == 201 and pic.status_code == 201
    mid_image = pic.get_json()["id"]

    stranger = sawt.create_app(client.application.config["DB_PATH"]).test_client()
    stranger.post("/api/register", json={"username": "stranger1", "display_name": "Stranger",
                                         "password": "secret123"})
    assert stranger.get("/api/messages/%d" % layla["id"]).get_json() == []
    assert stranger.get("/api/messages/%d" % omar_id).get_json() == []
    assert stranger.get("/api/inbox/new").get_json() == []
    assert stranger.get("/api/image/%d" % mid_image).status_code == 404
    assert stranger.get("/api/messages/%d?mark=1" % omar_id).status_code == 200

    omar = sawt.create_app(client.application.config["DB_PATH"]).test_client()
    omar.post("/api/login", json={"username": "omar", "password": "demo1234"})
    unread = [m for m in omar.get("/api/inbox/new").get_json() if m["sender_id"] == layla["id"]]
    assert unread and all(not m["read"] for m in unread)


def own_account(c, username):
    """Each throttle test gets its own account, so its bucket starts empty."""
    r = c.post("/api/register", json={"username": username, "display_name": username,
                                      "password": "abcd12", "lang": "en"})
    assert r.status_code == 200
    return r


def test_username_lookup_is_throttled(client):
    own_account(client, "thr_a")
    codes = [client.get("/api/find?username=no_such_user_%d" % i).status_code for i in range(31)]
    assert codes[:30] == [404] * 30
    assert codes[30] == 429
    assert client.get("/api/find?username=no_such_user_0").get_json()["error"] == "rate"


def test_refused_lookups_do_not_extend_the_window(client):
    own_account(client, "thr_b")
    for i in range(30):
        assert client.get("/api/find?username=no_such_%d" % i).status_code == 404
    for i in range(25):
        assert client.get("/api/find?username=again_%d" % i).status_code == 429
    acct = [len(v) for k, v in sawt._attempts.items() if k[0] == "find" and k[1].startswith("u:")]
    ip = [len(v) for k, v in sawt._attempts.items() if k[0] == "find" and k[1].startswith("ip:")]
    assert acct == [30], acct
    assert ip == [30], ip


def test_lookup_window_clears(client, monkeypatch):
    own_account(client, "thr_c")
    base = sawt.time.time()
    for i in range(30):
        client.get("/api/find?username=no_such_%d" % i)
    assert client.get("/api/find?username=omar").status_code == 429
    monkeypatch.setattr(sawt.time, "time", lambda: base + 301)
    assert client.get("/api/find?username=omar").status_code == 200


def test_take_is_atomic_under_concurrency():
    import threading
    sawt._attempts.clear()
    got = []
    lock = threading.Lock()

    def worker():
        ok = sawt.take("find", [("u:1", (30, 300)), ("ip:1", (120, 300))])
        with lock:
            got.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(60)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got.count(True) == 30, got.count(True)

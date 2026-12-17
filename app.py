"""Sawt - a voice-first chat for blind users.

python app.py          -> opens its own desktop window (pywebview)
python app.py --web    -> web version, opens http://127.0.0.1:<port> in the browser
"""
import colorsys
import math
import io
import json
import os
import secrets
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from functools import wraps

from flask import Flask, g, jsonify, request, send_from_directory
from urllib.parse import urlsplit

import crypto_std
import observability

APP_NAME = "Sawt"
MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
SESSION_DAYS = 7
LOGIN_LIMIT = (8, 300)      # failed attempts, per seconds, per client + username
REGISTER_LIMIT = (10, 3600)  # registrations per seconds per client
FIND_LIMIT = (30, 300)       # allowed username lookups, per account, per 5 minutes
FIND_IP_LIMIT = (120, 300)   # allowed username lookups, per client IP, per 5 minutes
_DUMMY_HASH = crypto_std.hash_password("not-a-real-password")
_attempts = {}
_attempts_lock = threading.Lock()


def too_many(bucket, key, limit, record=False):
    """Tiny in-memory throttle (per process). Returns True when the limit is reached."""
    n, window = limit
    now = time.time()
    k = (bucket, key)
    with _attempts_lock:
        hits = [t for t in _attempts.get(k, []) if now - t < window]
        if record:
            hits.append(now)
        _attempts[k] = hits
        if len(_attempts) > 5000:
            for kk in [kk for kk, v in _attempts.items() if not v or now - v[-1] > 3600]:
                _attempts.pop(kk, None)
        return len(hits) >= n


def take(bucket, pairs):
    """Spend one attempt across every key at once, under one lock.

    pairs is [(key, (n, window)), ...]. Returns True only when every key still has
    room, and then records the attempt on all of them. A refused call records
    nothing, so retrying cannot push the window forward.
    """
    now = time.time()
    with _attempts_lock:
        fresh = {}
        for key, (n, window) in pairs:
            hits = [t for t in _attempts.get((bucket, key), []) if now - t < window]
            if len(hits) >= n:
                return False
            fresh[(bucket, key)] = hits
        for k, hits in fresh.items():
            hits.append(now)
            _attempts[k] = hits
        if len(_attempts) > 5000:
            for kk in [kk for kk, v in _attempts.items() if not v or now - v[-1] > 3600]:
                _attempts.pop(kk, None)
        return True


def res_path(rel):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def data_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


SETTING_FIELDS = {
    "rate": (0.5, 2.0, float), "pitch": (0.5, 2.0, float), "volume": (0.0, 1.0, float),
    "voice": None, "lang": ("ar", "en"), "theme": ("system", "light", "dark"), "palette": ("a", "b", "c"),
    "text_size": ("l", "xl", "xxl"), "auto_read": bool, "read_on_focus": bool,
    "sr_mode": bool, "tour_done": bool,
}


def ensure_encryption_columns(con) -> None:
    """Add the sealed columns to a database made before messages were encrypted."""
    have = {r[1] for r in con.execute("PRAGMA table_info(messages)")}
    for name, kind in (("body_enc", "TEXT"), ("image_enc", "BLOB")):
        if name not in have:
            con.execute("ALTER TABLE messages ADD COLUMN %s %s" % (name, kind))
    con.commit()


def ensure_settings_columns(con) -> None:
    """Add the settings a newer build needs to a database made by an older one."""
    have = {r[1] for r in con.execute("PRAGMA table_info(settings)")}
    for name in ("sr_mode", "tour_done"):
        if name not in have:
            con.execute("ALTER TABLE settings ADD COLUMN %s INTEGER NOT NULL DEFAULT 0" % name)
    con.commit()

COLOR_NAMES = ["black", "white", "gray", "red", "orange", "yellow", "green", "blue", "purple", "pink", "brown"]


def color_name(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    if v < 0.18:
        return "black"
    if s < 0.14:
        return "white" if v > 0.85 else "gray"
    d = h * 360
    if v < 0.5 and 10 <= d < 50:
        return "brown"
    if d < 15 or d >= 345:
        return "red"
    if d < 40:
        return "orange"
    if d < 70:
        return "yellow"
    if d < 165:
        return "green"
    if d < 255:
        return "blue"
    if d < 295:
        return "purple"
    return "pink"


def dominant(img):
    small = img.resize((24, 24))
    counts = {}
    raw = small.tobytes()
    for i in range(0, len(raw), 3):
        n = color_name(raw[i], raw[i + 1], raw[i + 2])
        counts[n] = counts.get(n, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    return ranked[0][0], [n for n, c in ranked if c >= 24 * 24 * 0.12][:3]


def analyse_image(raw):
    """Offline, free image analysis: size, orientation, brightness, colours by region."""
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    img = Image.open(io.BytesIO(raw))
    if img.width * img.height > MAX_IMAGE_PIXELS:
        raise ValueError("image too large")
    img.draft("RGB", (2560, 2560))
    img.load()
    img = ImageOps.exif_transpose(img)  # phone photos: apply rotation before describing orientation
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    img = img.convert("RGB")
    img.thumbnail((1280, 1280))
    w, h = img.size
    lum = img.convert("L").resize((16, 16))
    avg = sum(lum.tobytes()) / 256
    top = dominant(img.crop((0, 0, w, h // 2)))[0]
    bottom = dominant(img.crop((0, h // 2, w, h)))[0]
    left = dominant(img.crop((0, 0, w // 2, h)))[0]
    right = dominant(img.crop((w // 2, 0, w, h)))[0]
    centre = dominant(img.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4)))[0]
    main, colors = dominant(img)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    meta = {
        "w": w, "h": h,
        "orientation": "square" if abs(w - h) < 0.1 * max(w, h) else ("landscape" if w > h else "portrait"),
        "brightness": "dark" if avg < 70 else ("bright" if avg > 170 else "medium"),
        "colors": colors or [main], "top": top, "bottom": bottom, "left": left, "right": right, "centre": centre,
    }
    return out.getvalue(), meta


def create_app(db_path=None, seed=None):
    app = Flask(__name__, static_folder=None)
    app.config["DB_PATH"] = db_path or os.environ.get("SAWT_DB") or os.path.join(data_dir(), "sawt")
    app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024

    # Errors go to the dashboard only when the host set SENTRY_DSN, and never
    # with a message, a name or a chat line inside them.
    observability.init_app(app)

    # The key that seals messages. SAWT_KEY wins; otherwise sawt.key beside the
    # database, created on first run with mode 0600. Copy it with the database or
    # the rows cannot be read back.
    keyring, key_source = crypto_std.load_keyring(
        "SAWT_KEY", os.path.join(os.path.dirname(os.path.abspath(app.config["DB_PATH"])), "sawt.key"))
    app.config["KEYRING"] = keyring
    app.logger.info("encryption key: %s", key_source)

    def connect():
        con = sqlite3.connect(app.config["DB_PATH"])
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    with connect() as con:
        with open(res_path("data/schema.sql"), encoding="utf-8") as f:
            con.executescript(f.read())
        ensure_settings_columns(con)
        ensure_encryption_columns(con)
        if seed is None:
            seed = os.environ.get("SAWT_DEMO_SEED") == "1"   # demo accounts only when asked for
        if seed and con.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed_demo(con, keyring)

    # daily backup: one dated copy on the first start of each day, newest 14 kept
    try:
        import backup
        backup.DB_PATH = app.config["DB_PATH"]
        backup.BACKUP_DIR = os.path.join(os.path.dirname(app.config["DB_PATH"]), "backups")
        backup.run()
    except BaseException:
        pass  # a backup problem must never stop the app

    def db():
        if "db" not in g:
            g.db = connect()
        return g.db

    @app.teardown_appcontext
    def close(_exc):
        con = g.pop("db", None)
        if con is not None:
            con.close()

    @app.before_request
    def csrf_origin_check():
        # Cookies are SameSite=Lax; also refuse state-changing requests whose Origin is another site.
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin and origin != "null" and urlsplit(origin).netloc != request.host:
                return err("origin", "Cross-site request refused", 403)
            if origin == "null":
                return err("origin", "Cross-site request refused", 403)

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.is_secure or request.headers.get("X-Forwarded-Proto", "") == "https":
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        resp.headers.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
        resp.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def client_ip():
        fwd = request.headers.get("X-Forwarded-For", "")
        return (fwd.split(",")[0].strip() if fwd else request.remote_addr) or "?"

    def err(code, msg, status=400):
        return jsonify({"error": code, "message": msg}), status

    def _aad(mid, column):
        # Bound to the row, so a sealed value moved to another message will not open.
        return "sawt:messages:%d:%s" % (mid, column)

    def open_field(row, column):
        """One sealed text field. A row that will not open is never shown as plaintext."""
        sealed = row[column + "_enc"]
        if not sealed:
            return row[column] or ""
        try:
            return keyring.decrypt(sealed, aad=_aad(row["id"], column))
        except crypto_std.CryptoError:
            app.logger.warning("message %s: %s did not open", row["id"], column)
            return "[unreadable]"

    def open_image(row):
        if not row["image_enc"]:
            return row["image"] or b""
        try:
            return keyring.decrypt_bytes(row["image_enc"], aad=_aad(row["id"], "image"))
        except crypto_std.CryptoError:
            app.logger.warning("message %s: image did not open", row["id"])
            return b""

    def auth(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            tok = crypto_std.token_hash(request.cookies.get("sawt_token", ""))
            row = db().execute(
                "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? "
                "AND s.created_at > datetime('now', ?)", (tok, "-%d days" % SESSION_DAYS)).fetchone()
            if not row:
                return err("auth", "Not signed in", 401)
            g.user = row
            return fn(*a, **kw)
        return wrapper

    def settings_of(uid):
        r = db().execute("SELECT * FROM settings WHERE user_id=?", (uid,)).fetchone()
        d = dict(r)
        d.pop("user_id")
        d["auto_read"] = bool(d["auto_read"])
        d["read_on_focus"] = bool(d["read_on_focus"])
        d["sr_mode"] = bool(d["sr_mode"])
        d["tour_done"] = bool(d["tour_done"])
        return d

    def msg_json(r):
        d = {"id": r["id"], "sender_id": r["sender_id"], "recipient_id": r["recipient_id"], "kind": r["kind"],
             "body": open_field(r, "body"), "created_at": r["created_at"], "read": r["read_at"] is not None,
             "mine": r["sender_id"] == g.user["id"]}
        if r["kind"] == "image":
            d["image_url"] = "/api/image/%d" % r["id"]
            d["meta"] = json.loads(r["image_meta"] or "{}")
        return d

    def new_session(uid):
        tok = secrets.token_urlsafe(32)
        # Only the hash is stored: a copy of the database is not a set of live sessions.
        db().execute("INSERT INTO sessions(token,user_id) VALUES(?,?)", (crypto_std.token_hash(tok), uid))
        db().commit()
        resp = jsonify({"ok": True})
        db().execute("DELETE FROM sessions WHERE created_at <= datetime('now', ?)", ("-%d days" % SESSION_DAYS,))
        db().commit()
        secure = request.is_secure or request.headers.get("X-Forwarded-Proto", "") == "https"
        resp.set_cookie("sawt_token", tok, httponly=True, secure=secure, samesite="Lax",
                        max_age=60 * 60 * 24 * SESSION_DAYS)
        return resp

    @app.get("/")
    def index():
        return send_from_directory(res_path("web"), "index.html")

    @app.get("/<path:p>")
    def static_files(p):
        if p.startswith("api/"):
            return err("not_found", "Not found", 404)
        return send_from_directory(res_path("web"), p)

    @app.post("/api/register")
    def register():
        d = request.get_json(silent=True) or {}
        if not all(isinstance(x, str) for x in (d.get("username") or "", d.get("display_name") or "", d.get("password") or "")):
            return err("username", "Invalid input")
        username = (d.get("username") or "").strip().lower()
        name = (d.get("display_name") or "").strip()
        pw = d.get("password") or ""
        if too_many("reg", client_ip(), REGISTER_LIMIT, record=True):
            return err("rate", "Too many accounts created. Try again later.", 429)
        if (len(username) < 3 or len(username) > 32 or not username.isascii()
                or not username.replace("_", "").replace(".", "").isalnum()):
            return err("username", "Username must be 3 to 32 letters or digits")
        if not name or len(name) > 50:
            return err("name", "Name is required (50 characters at most)")
        if len(pw) < 6 or len(pw) > 128:
            return err("password", "Password must be 6 to 128 characters")
        try:
            cur = db().execute("INSERT INTO users(username,display_name,password_hash) VALUES(?,?,?)",
                               (username, name, crypto_std.hash_password(pw)))
        except sqlite3.IntegrityError:
            return err("taken", "Username is taken", 409)
        lang = d.get("lang") if d.get("lang") in ("ar", "en") else "ar"
        db().execute("INSERT INTO settings(user_id,lang) VALUES(?,?)", (cur.lastrowid, lang))
        db().commit()
        return new_session(cur.lastrowid)

    @app.post("/api/login")
    def login():
        d = request.get_json(silent=True) or {}
        uname, pw = d.get("username") or "", d.get("password") or ""
        if not isinstance(uname, str) or not isinstance(pw, str):
            return err("credentials", "Wrong username or password", 401)
        key = client_ip() + "|" + uname.strip().lower()
        if too_many("login", key, LOGIN_LIMIT):
            return err("rate", "Too many attempts. Wait a few minutes and try again.", 429)
        u = db().execute("SELECT * FROM users WHERE username=?", (uname.strip().lower(),)).fetchone()
        # always hash-check, so a missing user takes as long as a wrong password
        ok = crypto_std.verify_password(u["password_hash"] if u else _DUMMY_HASH, pw)
        if not u or not ok:
            too_many("login", key, LOGIN_LIMIT, record=True)
            return err("credentials", "Wrong username or password", 401)
        if crypto_std.needs_rehash(u["password_hash"]):
            # an older hash still verifies; this is the only moment we can replace it
            db().execute("UPDATE users SET password_hash=? WHERE id=?",
                         (crypto_std.hash_password(pw), u["id"]))
            db().commit()
        return new_session(u["id"])

    @app.post("/api/logout")
    @auth
    def logout():
        db().execute("DELETE FROM sessions WHERE token=?",
                     (crypto_std.token_hash(request.cookies.get("sawt_token", "")),))
        db().commit()
        resp = jsonify({"ok": True})
        resp.delete_cookie("sawt_token")
        return resp

    @app.get("/api/me")
    @auth
    def me():
        u = g.user
        last = db().execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE recipient_id=?", (u["id"],)).fetchone()[0]
        return jsonify({"id": u["id"], "username": u["username"], "display_name": u["display_name"],
                        "settings": settings_of(u["id"]), "last_incoming_id": last})

    @app.put("/api/settings")
    @auth
    def put_settings():
        d = request.get_json(silent=True) or {}
        sets, vals = [], []
        for k, rule in SETTING_FIELDS.items():
            if k not in d:
                continue
            v = d[k]
            if isinstance(rule, tuple) and rule and isinstance(rule[0], str):
                if v not in rule:
                    return err(k, "Invalid value for " + k)
            elif isinstance(rule, tuple):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    return err(k, "Invalid value for " + k)
                if not math.isfinite(v):
                    return err(k, "Invalid value for " + k)
                v = min(max(v, rule[0]), rule[1])
            elif rule is bool:
                v = 1 if v else 0
            else:
                v = str(v)[:200]
            sets.append(k + "=?")
            vals.append(v)
        if sets:
            db().execute("UPDATE settings SET " + ",".join(sets) + " WHERE user_id=?", vals + [g.user["id"]])
            db().commit()
        return jsonify(settings_of(g.user["id"]))

    @app.get("/api/contacts")
    @auth
    def contacts():
        me_id = g.user["id"]
        # Only people this account has already exchanged a message with. Listing every
        # account in the database would hand any signed-in user a directory of everyone.
        rows = db().execute(
            "SELECT id,username,display_name FROM users u WHERE u.id<>? AND EXISTS ("
            " SELECT 1 FROM messages m WHERE (m.sender_id=? AND m.recipient_id=u.id)"
            " OR (m.sender_id=u.id AND m.recipient_id=?)) ORDER BY display_name",
            (me_id, me_id, me_id)).fetchall()
        out = []
        for r in rows:
            last = db().execute(
                "SELECT * FROM messages WHERE (sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?) "
                "ORDER BY id DESC LIMIT 1", (me_id, r["id"], r["id"], me_id)).fetchone()
            unread = db().execute("SELECT COUNT(*) FROM messages WHERE sender_id=? AND recipient_id=? AND read_at IS NULL",
                                  (r["id"], me_id)).fetchone()[0]
            out.append({"id": r["id"], "username": r["username"], "display_name": r["display_name"], "unread": unread,
                        "last": msg_json(last) if last else None})
        out.sort(key=lambda c: (-(c["last"]["id"] if c["last"] else 0)))
        return jsonify(out)

    @app.get("/api/find")
    @auth
    def find_user():
        # Start a chat with someone new without exposing a list of every account:
        # the username has to be typed exactly, and lookups are throttled. The account
        # is the limit that holds; the IP ceiling only stops one address fanning out.
        if not take("find", [("u:" + str(g.user["id"]), FIND_LIMIT),
                            ("ip:" + client_ip(), FIND_IP_LIMIT)]):
            return err("rate", "Too many lookups. Wait a few minutes and try again.", 429)
        uname = (request.args.get("username") or "").strip().lower()
        if not uname:
            return err("username", "Type a username to find")
        r = db().execute("SELECT id,username,display_name FROM users WHERE username=? AND id<>?",
                         (uname, g.user["id"])).fetchone()
        if not r:
            return err("not_found", "No account with that username", 404)
        return jsonify({"id": r["id"], "username": r["username"], "display_name": r["display_name"]})

    @app.get("/api/messages/<int:uid>")
    @auth
    def get_messages(uid):
        me_id = g.user["id"]
        after = request.args.get("after", 0, type=int)
        if not db().execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            return err("not_found", "No such user", 404)
        rows = db().execute(
            "SELECT * FROM messages WHERE id>? AND ((sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?)) "
            "ORDER BY id", (after, me_id, uid, uid, me_id)).fetchall()
        if request.args.get("mark") == "1":
            db().execute("UPDATE messages SET read_at=datetime('now') WHERE sender_id=? AND recipient_id=? AND read_at IS NULL",
                         (uid, me_id))
            db().commit()
        return jsonify([msg_json(r) for r in rows])

    @app.post("/api/messages/<int:uid>")
    @auth
    def send_message(uid):
        import base64
        d = request.get_json(silent=True) or {}
        if uid == g.user["id"] or not db().execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            return err("recipient", "Invalid recipient")
        body = d.get("body") or ""
        if not isinstance(body, str):
            return err("body", "Invalid message")
        body = body.strip()[:4000]
        kind, jpg, meta = "text", None, None
        if d.get("image_b64") and isinstance(d.get("image_b64"), str):
            try:
                raw = base64.b64decode(d["image_b64"], validate=True)
                if len(raw) > MAX_IMAGE_BYTES:
                    return err("too_big", "Image is too large", 413)
                jpg, meta = analyse_image(raw)
            except Exception:
                return err("image", "Could not read that image")
            kind = "image"
        elif not body:
            return err("empty", "Message is empty")
        # Insert first: the sealed value is bound to the row id, so it is written
        # in a second statement and the plaintext never reaches the database.
        cur = db().execute(
            "INSERT INTO messages(sender_id,recipient_id,kind,body,image_meta) VALUES(?,?,?,?,?)",
            (g.user["id"], uid, kind, "", json.dumps(meta) if meta else None))
        mid = cur.lastrowid
        db().execute("UPDATE messages SET body_enc=?, image_enc=? WHERE id=?",
                     (keyring.encrypt(body, aad=_aad(mid, "body")),
                      keyring.encrypt(jpg, aad=_aad(mid, "image")) if jpg else None, mid))
        db().commit()
        r = db().execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
        return jsonify(msg_json(r)), 201

    @app.get("/api/inbox/new")
    @auth
    def inbox_new():
        after = request.args.get("after", 0, type=int)
        rows = db().execute(
            "SELECT m.*, u.display_name AS sender_name FROM messages m JOIN users u ON u.id=m.sender_id "
            "WHERE m.recipient_id=? AND m.id>? ORDER BY m.id", (g.user["id"], after)).fetchall()
        out = []
        for r in rows:
            d = msg_json(r)
            d["sender_name"] = r["sender_name"]
            out.append(d)
        return jsonify(out)

    @app.get("/api/image/<int:mid>")
    @auth
    def image(mid):
        r = db().execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
        if not r or r["kind"] != "image" or g.user["id"] not in (r["sender_id"], r["recipient_id"]):
            return err("not_found", "Not found", 404)
        resp = app.response_class(open_image(r), mimetype="image/jpeg")
        resp.headers["Cache-Control"] = "private, max-age=3600"
        return resp

    return app


def seed_demo(con, keyring):
    """Demo accounts (password: demo1234) with a short conversation, including one picture."""
    from PIL import Image
    users = [("layla", "Layla ليلى"), ("omar", "Omar عمر"), ("mona", "Mona منى")]
    ids = {}
    for u, n in users:
        cur = con.execute("INSERT INTO users(username,display_name,password_hash) VALUES(?,?,?)",
                          (u, n, crypto_std.hash_password("demo1234")))
        ids[u] = cur.lastrowid
        con.execute("INSERT INTO settings(user_id,lang) VALUES(?,?)", (cur.lastrowid, "ar"))
    with open(res_path("data/seed_photo.jpg"), "rb") as f:
        buf = io.BytesIO(f.read())
    jpg, meta = analyse_image(buf.getvalue())
    rows = [
        ("layla", "omar", "text", "صباح الخير يا عمر! جاهز للمذاكرة النهاردة؟", None),
        ("omar", "layla", "text", "صباح النور. أيوه جاهز، هعدي عليكي الساعة ١٠.", None),
        ("layla", "omar", "text", "Good morning! I sent you the sunset photo from yesterday.", None),
        ("layla", "omar", "image", "الغروب من البلكونة", (jpg, meta)),
        ("mona", "omar", "text", "Omar, are you coming to the library later?", None),
        ("mona", "layla", "text", "ليلى، ممكن تبعتيلي ملخص المحاضرة؟", None),
    ]
    for s, r, k, b, im in rows:
        cur = con.execute(
            "INSERT INTO messages(sender_id,recipient_id,kind,body,image_meta) VALUES(?,?,?,?,?)",
            (ids[s], ids[r], k, "", json.dumps(im[1]) if im else None))
        con.execute("UPDATE messages SET body_enc=?, image_enc=? WHERE id=?",
                    (keyring.encrypt(b, aad="sawt:messages:%d:body" % cur.lastrowid),
                     keyring.encrypt(im[0], aad="sawt:messages:%d:image" % cur.lastrowid) if im else None,
                     cur.lastrowid))
    con.commit()


def free_port(preferred=5057):
    for p in (preferred, 0):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            return s.getsockname()[1]
        except OSError:
            continue
        finally:
            s.close()
    return 5057


def serve(app, port):
    from werkzeug.serving import make_server
    srv = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    app = create_app()
    port = free_port(int(os.environ.get("SAWT_PORT", "5057")))
    web_mode = "--web" in sys.argv
    if web_mode:
        print("Sawt web version: http://127.0.0.1:%d  (Ctrl+C to stop)" % port)
        threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:%d" % port)).start()
        app.run(host="127.0.0.1", port=port, threaded=True)
        return
    serve(app, port)
    try:
        import webview
        webview.create_window("Sawt - صوت", "http://127.0.0.1:%d" % port, width=1100, height=800, min_size=(380, 560))
        webview.start()
    except Exception as e:  # no pywebview / no WebView2: fall back to the browser
        print("Desktop window unavailable (%s). Opening the browser instead." % e)
        webbrowser.open("http://127.0.0.1:%d" % port)
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()

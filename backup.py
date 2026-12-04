#!/usr/bin/env python3
"""Daily SQLite backup using the online backup API (safe while the app is running).

Edit the three settings below, or override them with environment variables.
Prunes only files this script created (name pattern PREFIX-YYYY-MM-DD.db).
"""
import os, re, sqlite3, sys, datetime

# ---- settings (Sawt) ------------------------------------------------------
def _base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

DB_PATH    = os.environ.get("BACKUP_DB_PATH") or os.environ.get("SAWT_DB") or os.path.join(_base_dir(), "sawt")
BACKUP_DIR = os.environ.get("BACKUP_DIR",      os.path.join(_base_dir(), "backups"))  # outside the served web/ folder
KEEP       = int(os.environ.get("BACKUP_KEEP", "14"))                # newest N daily copies kept
PREFIX     = os.environ.get("BACKUP_PREFIX",   "sawt")
# ---------------------------------------------------------------------------

PATTERN = re.compile(r"^%s-\d{4}-\d{2}-\d{2}\.db$" % re.escape(PREFIX))


def run(force=False):
    if not os.path.isfile(DB_PATH):
        raise SystemExit("database not found: %s" % DB_PATH)  # never create an empty db by accident
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = "%s-%s.db" % (PREFIX, datetime.date.today().isoformat())
    dest = os.path.join(BACKUP_DIR, name)
    made = False
    if force or not os.path.exists(dest):
        tmp = dest + ".part"
        if os.path.exists(tmp):
            os.remove(tmp)
        src = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True)
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close(); src.close()
        chk = sqlite3.connect(tmp)
        ok = chk.execute("pragma integrity_check").fetchone()[0]
        chk.close()
        if ok != "ok":
            os.remove(tmp)
            raise SystemExit("backup failed integrity_check: %s" % ok)
        os.replace(tmp, dest)
        made = True
    mine = sorted(f for f in os.listdir(BACKUP_DIR) if PATTERN.match(f))
    removed = []
    for f in mine[:-KEEP] if KEEP > 0 else []:
        os.remove(os.path.join(BACKUP_DIR, f)); removed.append(f)
    print("%s %s; kept %d, pruned %d" % ("created" if made else "already exists:", name, len(mine) - len(removed), len(removed)))


if __name__ == "__main__":
    run(force="--force" in sys.argv)

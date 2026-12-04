#!/usr/bin/env python3
"""Check that the newest backup opens, passes integrity_check and matches the live DB row counts.

Usage: python3 restore_test.py            (uses the same settings as backup.py)
       python3 restore_test.py FILE.db    (test a specific backup)
Exit code 0 = ok, 1 = problem. Counts can differ slightly if the app wrote after the backup;
the script reports the difference and only fails if a backup table has MORE rows than live
or a table is missing.
"""
import os, re, sqlite3, sys, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import backup


def counts(path):
    c = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by 1")]
    out = {t: c.execute('select count(*) from "%s"' % t.replace('"', '""')).fetchone()[0] for t in tabs}
    c.close(); return out


def main():
    if len(sys.argv) > 1:
        target = sys.argv[1]
    else:
        files = sorted(f for f in os.listdir(backup.BACKUP_DIR) if backup.PATTERN.match(f))
        if not files:
            print("FAIL: no backups found in", backup.BACKUP_DIR); return 1
        target = os.path.join(backup.BACKUP_DIR, files[-1])
    tmpd = tempfile.mkdtemp()
    try:
        copy = os.path.join(tmpd, "restored.db")
        shutil.copyfile(target, copy)          # restore = copy the file; test on the copy, never on live data
        c = sqlite3.connect(copy); ok = c.execute("pragma integrity_check").fetchone()[0]; c.close()
        print("backup:", target); print("integrity_check:", ok)
        if ok != "ok": return 1
        b = counts(copy); l = counts(backup.DB_PATH); bad = False
        for t in sorted(set(b) | set(l)):
            flag = "" if b.get(t) == l.get(t) else "  <-- differs"
            print("%-30s backup=%-8s live=%-8s%s" % (t, b.get(t), l.get(t), flag))
            if t not in b or (t in l and b[t] > l[t]): bad = True
        print("RESULT:", "FAIL" if bad else "ok"); return 1 if bad else 0
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

import os
import sqlite3

import backup
import restore_test


def _mkdb(path):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t(v TEXT)")
    con.execute("INSERT INTO t VALUES('hello')")
    con.commit()
    con.close()


def _use(tmp_path):
    db = str(tmp_path / "sawt")
    backup.DB_PATH = db
    backup.BACKUP_DIR = str(tmp_path / "backups")
    backup.KEEP = 14
    backup.PREFIX = "sawt"
    import re
    backup.PATTERN = re.compile(r"^sawt-\d{4}-\d{2}-\d{2}\.db$")
    return db


def test_backup_once_a_day_and_prune(tmp_path):
    db = _use(tmp_path)
    _mkdb(db)
    backup.run()
    files = os.listdir(backup.BACKUP_DIR)
    assert len(files) == 1 and backup.PATTERN.match(files[0])
    backup.run()  # same day: no second copy
    assert len(os.listdir(backup.BACKUP_DIR)) == 1
    # backup content matches
    con = sqlite3.connect(os.path.join(backup.BACKUP_DIR, files[0]))
    assert con.execute("SELECT v FROM t").fetchone()[0] == "hello"
    con.close()
    # oldest beyond KEEP are pruned; foreign files are never touched
    for i in range(20):
        name = "sawt-2020-01-%02d.db" % (i + 1)
        open(os.path.join(backup.BACKUP_DIR, name), "w").close()
    open(os.path.join(backup.BACKUP_DIR, "keep-me.txt"), "w").close()
    backup.run()
    left = os.listdir(backup.BACKUP_DIR)
    assert len([f for f in left if backup.PATTERN.match(f)]) == 14
    assert "keep-me.txt" in left


def test_restore_test_script(tmp_path, capsys, monkeypatch):
    import sys
    monkeypatch.setattr(sys, "argv", ["restore_test.py"])
    db = _use(tmp_path)
    _mkdb(db)
    backup.run()
    assert restore_test.main() == 0
    out = capsys.readouterr().out
    assert "integrity_check: ok" in out and "RESULT: ok" in out

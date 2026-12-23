"""SQLite: hang doi thong bao chuyen khoan."""
import os, sqlite3, time
from contextlib import contextmanager

import say

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "pay.db")
ANN = os.path.join(BASE, "ann")

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS tx(
  id INTEGER PRIMARY KEY,
  ts INTEGER,
  amount INTEGER,
  gateway TEXT,
  content TEXT,
  descr TEXT,
  sender TEXT,
  text TEXT,
  mp3 TEXT,
  ready INTEGER DEFAULT 0,
  played INTEGER DEFAULT 0,
  created INTEGER,
  disp2 TEXT
);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
"""


@contextmanager
def db():
    """Mo ket noi, commit khi xong va LUON dong (neu khong se ro ri file descriptor)."""
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def conn():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    return c


def init():
    os.makedirs(ANN, exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)
        try:                                    # DB cu: them cot disp2 (chuoi hien tuy y)
            c.execute("ALTER TABLE tx ADD COLUMN disp2 TEXT")
        except sqlite3.OperationalError:
            pass


def insert_tx(tx_id, amount, gateway, content, descr, sender, text, ts=None, disp2=None):
    """INSERT OR IGNORE theo id giao dich (chong trung). Tra True neu la ban ghi moi."""
    with db() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO tx(id, ts, amount, gateway, content, descr, sender, text, created, disp2)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (int(tx_id), int(ts or time.time()), int(amount), gateway or "", content or "",
             descr or "", sender or "", text, int(time.time()), disp2))
        return cur.rowcount == 1


def need_tts(limit=3):
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM tx WHERE ready=0 AND mp3 IS NULL ORDER BY created LIMIT ?", (limit,))]


def set_ready(tx_id, mp3):
    with db() as c:
        c.execute("UPDATE tx SET mp3=?, ready=1 WHERE id=?", (mp3 or "", int(tx_id)))


def pending():
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id, amount, text, mp3, ts, sender, content, descr, disp2 FROM tx"
            " WHERE ready=1 AND played=0 AND mp3 <> '' ORDER BY created")]
    for r in rows:                      # chuoi hien tren man CYD (ASCII hoa, khong dau)
        r["disp"] = r.get("disp2") or say.display_text(r.get("sender") or "", r.get("content") or "", r.get("descr") or "")
        r.pop("content", None)
        r.pop("descr", None)
        r.pop("disp2", None)
    return rows


def mark_played(tx_id):
    with db() as c:
        c.execute("UPDATE tx SET played=1 WHERE id=?", (int(tx_id),))


def history(limit=20):
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id, ts, amount, sender, text, mp3, ready, played, content, descr, disp2 FROM tx"
            " ORDER BY created DESC LIMIT ?", (int(limit),))]
    for r in rows:
        r["disp"] = r.get("disp2") or say.display_text(r.get("sender") or "", r.get("content") or "", r.get("descr") or "")
        r.pop("content", None)
        r.pop("descr", None)
        r.pop("disp2", None)
    return rows


def kv_get(k, default=None):
    with db() as c:
        r = c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default


def kv_set(k, v):
    with db() as c:
        c.execute("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
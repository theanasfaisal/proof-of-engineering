"""What the agent remembers between audits, in SQLite.

Two things: explanations a reviewer has accepted for this repository, and the state it was in when it
was last audited. The second makes the reviewer a witness: history that changes after an audit shows.
"""
import sqlite3
from datetime import datetime

from .config import DATA
from .ledger import UTC, iso

DB = DATA / "memory.db"


def _db():
    d = sqlite3.connect(DB, timeout=10)
    d.execute("CREATE TABLE IF NOT EXISTS notes(root TEXT, signal TEXT, note TEXT, reviewer TEXT, at TEXT)")
    d.execute("CREATE TABLE IF NOT EXISTS seen(root TEXT, head TEXT, at TEXT, audit TEXT)")
    return d


def notes(root: str) -> list:
    with _db() as d:
        return [dict(zip(("signal", "note", "reviewer", "at"), r)) for r in d.execute("SELECT signal,note,reviewer,at FROM notes WHERE root=? ORDER BY at", (root,))]


def remember_note(root, signal, note, reviewer):
    with _db() as d:
        d.execute("DELETE FROM notes WHERE root=? AND signal=?", (root, signal))
        if note:
            d.execute("INSERT INTO notes VALUES(?,?,?,?,?)", (root, signal, note, reviewer, iso(datetime.now(UTC))))


def seen(root: str) -> list:
    with _db() as d:
        return [dict(zip(("head", "at", "audit"), r)) for r in d.execute("SELECT head,at,audit FROM seen WHERE root=? ORDER BY at", (root,))]


def remember_seen(root, head, audit):
    with _db() as d:
        if not d.execute("SELECT 1 FROM seen WHERE root=? AND head=?", (root, head)).fetchone():
            d.execute("INSERT INTO seen VALUES(?,?,?,?)", (root, head, iso(datetime.now(UTC)), audit))

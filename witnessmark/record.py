"""The build record: PoE as the place where a team's evidence lives, from the first day.

A photo, a video or a CAD file proves nothing any more, because a model can make one in a minute.
What nobody can make afterwards is the past. So a team logs its work here while it happens:

  * every entry holds the hash of the one before it, so nothing can be slipped in, changed or removed
  * every entry holds the hash of the newest Bitcoin block, so it was not written earlier than it says
  * this server signs each entry as it arrives, and OpenTimestamps anchors it in Bitcoin, so it was not
    written later than it says
  * photos can carry a live code that is made from the newest block. The code could not be known in
    advance, so the picture that shows it was finished after that block and before the entry

An entry is never edited. A mistake is corrected by a new entry, and both stay.
"""
import base64
import json
import math
import re
import secrets
import shutil
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from . import files, ots, seal
from .forensics import INSTRUCTION
from .config import DATA
from .ledger import UTC, canonical, day, iso, parse_time, sha256
from .net import get_json

DB, STORE = DATA / "records.db", DATA / "files"
KINDS = {"design": "Designed", "build": "Built", "test": "Tested", "decision": "Decided", "setback": "Went wrong"}
ORGANISER = {"request": "Spot check", "confirm": "Seen in person"}
NEEDS = {"photo": "a photo", "live": "a photo with the live code", "video": "a video", "cad": "a CAD file", "log": "a test log"}
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"          # no 0, O, 1 or I, because people write these on tape
LATE = 7                                               # days between doing and logging before it is called late
_lock = threading.Lock()


def _db():
    d = sqlite3.connect(DB, timeout=15)
    d.row_factory = sqlite3.Row
    d.executescript("""
      CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, name TEXT, organiser TEXT, key TEXT, milestones TEXT, sample INT, created_at TEXT);
      CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, event TEXT, name TEXT, team TEXT, members TEXT, repo TEXT, key TEXT, view TEXT, sample INT, imported INT, created_at TEXT, signer TEXT);
      CREATE TABLE IF NOT EXISTS entries(record TEXT, n INT, body TEXT, hash TEXT, sig TEXT, ots BLOB, height INT, anchored_at TEXT, PRIMARY KEY(record, n));
      CREATE TABLE IF NOT EXISTS codes(record TEXT, code TEXT, height INT, hash TEXT, mined TEXT, PRIMARY KEY(record, code));
      CREATE TABLE IF NOT EXISTS looks(event TEXT, record TEXT, n INT, name TEXT, sha TEXT, at TEXT, thumb BLOB);
      CREATE TABLE IF NOT EXISTS origins(record TEXT PRIMARY KEY, about TEXT, whole TEXT);
      CREATE TABLE IF NOT EXISTS twins(record TEXT, n INT, name TEXT, other TEXT, other_n INT, likeness REAL);""")
    return d


# ---------- events and records ----------

def slug(text: str) -> str:
    return (re.sub(r"[^a-z0-9]", "", text.lower())[:8] or "r") + secrets.token_hex(3)


def new_event(name, organiser, milestones, *, eid=None, sample=False, now=None) -> dict:
    eid, key = eid or slug(name), secrets.token_urlsafe(12)
    clean = []
    for i, m in enumerate(milestones[:20]):
        date.fromisoformat(m["due"])
        clean.append({"key": f"m{i + 1}", "title": m["title"].strip()[:80], "due": m["due"], "needs": [n for n in m.get("needs", []) if n in NEEDS]})
    if not name.strip() or not clean:
        raise ValueError("Give the event a name and at least one milestone.")
    with _db() as d:
        d.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)", (eid, name.strip()[:80], organiser.strip()[:80], key, json.dumps(clean), int(sample), iso(now or datetime.now(UTC))))
    return event(eid)


def event(eid: str) -> dict | None:
    with _db() as d:
        r = d.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
        if not r:
            return None
        teams = [x["id"] for x in d.execute("SELECT id FROM records WHERE event=? ORDER BY created_at, id", (eid,))]
    return {**dict(r), "milestones": json.loads(r["milestones"]), "records": teams}


def new_record(name, team, members, repo="", event_id=None, *, rid=None, sample=False, now=None) -> dict:
    members = list(dict.fromkeys(m.strip()[:60] for m in members if m.strip()))
    if not name.strip() or not members:
        raise ValueError("Give the project a name and list at least one member.")
    if event_id and not event(event_id):
        raise ValueError("There is no such event.")
    rid = rid or slug(name)
    with _db() as d:
        d.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (rid, event_id, name.strip()[:80], team.strip()[:80] or name.strip()[:80], json.dumps(members), repo.strip()[:200],
                                                                           secrets.token_urlsafe(12), secrets.token_urlsafe(12), int(sample), 0, iso(now or datetime.now(UTC)), seal.public_key()))
    return load(rid)


def load(rid: str) -> dict | None:
    with _db() as d:
        r = d.execute("SELECT * FROM records WHERE id=?", (rid or "",)).fetchone()
        if not r:
            return None
        rows = d.execute("SELECT * FROM entries WHERE record=? ORDER BY n", (rid,)).fetchall()
    return {**dict(r), "members": json.loads(r["members"]),
            "entries": [{"n": e["n"], "body": json.loads(e["body"]), "hash": e["hash"], "sig": e["sig"], "stamped": e["ots"] is not None, "height": e["height"], "anchored_at": e["anchored_at"]} for e in rows]}


def listing() -> dict:
    with _db() as d:
        events = [dict(r) for r in d.execute("SELECT id,name,organiser,sample FROM events ORDER BY sample, created_at DESC")]
        records = [dict(r) for r in d.execute("SELECT r.id,r.name,r.team,r.event,r.sample,r.imported,COUNT(CASE WHEN json_extract(e.body,'$.kind') NOT IN ('request','confirm') THEN 1 END) AS entries,MAX(json_extract(e.body,'$.at')) AS last "
                                              "FROM records r LEFT JOIN entries e ON e.record=r.id GROUP BY r.id ORDER BY r.sample, last DESC")]
    return {"events": events, "records": records}


def add_member(rid: str, name: str):
    r = load(rid)
    if name.strip() and name.strip() not in r["members"]:
        with _db() as d:
            d.execute("UPDATE records SET members=? WHERE id=?", (json.dumps(r["members"] + [name.strip()[:60]]), rid))


# ---------- live codes ----------

def code_for(rid: str, block_hash: str) -> str:
    """Anyone can work this out again from the block, and nobody could before the block was mined."""
    return "".join(ALPHABET[b % 32] for b in sha256(f"poe:live:{rid}:{block_hash}".encode())[:6])


def newest_block() -> dict | None:
    rows = get_json("https://blockstream.info/api/blocks/tip", max_age=60) or []
    return {"height": rows[0]["height"], "hash": rows[0]["id"], "mined": iso(datetime.fromtimestamp(rows[0]["timestamp"], UTC))} if rows else None


def live_code(rid: str) -> dict | None:
    b = newest_block()
    if not b:
        return None
    code = code_for(rid, b["hash"])
    remember_code(rid, b)
    return {"code": code, "qr": f"POE:{rid.upper()}:{code}", **b}


def remember_code(rid: str, b: dict):
    with _db() as d:
        d.execute("INSERT OR IGNORE INTO codes VALUES(?,?,?,?,?)", (rid, code_for(rid, b["hash"]), b["height"], b["hash"], b["mined"]))


def _issued(rid: str, code: str) -> dict | None:
    with _db() as d:
        r = d.execute("SELECT height,hash,mined FROM codes WHERE record=? AND code=?", (rid, code.upper())).fetchone()
    return dict(r) if r else None


# ---------- writing an entry ----------

def keep(source, name: str) -> dict:
    """Store an upload under its own hash and read what it says about itself."""
    STORE.mkdir(exist_ok=True)
    tmp = STORE / f"tmp-{secrets.token_hex(8)}"
    with open(tmp, "wb") as out:
        shutil.copyfileobj(source, out)
    raw = tmp.read_bytes()
    sha = sha256(raw).hex()
    dest = STORE / sha
    if dest.exists():
        tmp.unlink()
    else:
        tmp.replace(dest)
    name = Path(name).name[-80:]
    return {"name": name, "sha256": sha, "bytes": len(raw), "type": files.kind_of(name), "says": files.inspect(dest, name)}


def append(rid, kind, text, by, *, who=(), attached=(), milestone=None, work_date=None, written_code="", answers=None, about=None, due=None,
           now=None, block=None, anchor=True) -> dict:
    """Add one entry to the chain. `answers` names the spot check it replies to, `about` the entry an
    organiser confirms. `now` and `block` are only given by the sample builder."""
    if kind not in KINDS and kind not in ORGANISER:
        raise ValueError("Choose what kind of work this was.")
    if len(text.strip()) < 3:
        raise ValueError("Write one sentence about what was done.")
    block = block or newest_block()
    for f in attached:
        read = f["says"].pop("codes", None)
        if read:            # a QR code was in the picture: does it belong here, and when was it made?
            mine = [(x, b) for x in read if x[0] == rid and (b := _issued(rid, x[1]))]
            said, b = max(mine, key=lambda x: x[1]["height"]) if mine else (read[0], None)
            f["says"]["live"] = {"code": said[1], "height": b["height"], "hash": b["hash"], "after": b["mined"], "read_by": "machine"} if b else {"code": said[1], "read_by": "machine", "foreign": True}
    if written_code.strip():
        code = re.sub(r"[^A-Z0-9]", "", written_code.upper())
        b = _issued(rid, code)
        if not b:
            raise ValueError("That is not a code from this record. Copy the six characters as they were shown.")
        for f in attached:
            if f["type"] in ("photo", "video") and "live" not in f["says"]:
                f["says"]["live"] = {"code": code, "height": b["height"], "hash": b["hash"], "after": b["mined"], "read_by": "person"}
    with _lock:
        r = load(rid)
        if not r or r["imported"]:
            raise ValueError("This record cannot take new entries here.")
        if answers and not any(e["n"] == answers and e["body"]["kind"] == "request" for e in r["entries"]):
            answers = None              # nobody can answer a question that was not asked yet
        at = now or datetime.now(UTC)
        if r["entries"]:            # a computer clock that was set back must not break the order of the record
            at = max(at, parse_time(r["entries"][-1]["body"]["at"]))
        if work_date:
            work_date = date.fromisoformat(work_date).isoformat()       # it also reads "2026-W38-7", which a page cannot
            behind = (at.date() - date.fromisoformat(work_date)).days
            if behind < -1:
                raise ValueError("The work cannot be in the future.")
            work_date = None if behind < 1 else work_date
        if milestone and milestone not in {m["key"] for m in (event(r["event"]) or {}).get("milestones", [])}:
            milestone = None
        older = [(e["n"], STORE / f["sha256"]) for e in r["entries"] for f in e["body"]["files"] if f["type"] == "cad" and f["says"].get("points")]
        for f in attached:
            if f["says"].get("points") and older:
                percent, n = max((files.shared_points(STORE / f["sha256"], p), n) for n, p in older if p.exists())
                f["says"]["kept"] = {"percent": percent, "entry": n}
        body = {"record": rid, "n": len(r["entries"]) + 1, "prev": r["entries"][-1]["hash"] if r["entries"] else genesis(r), "at": iso(at), "block": block,
                "kind": kind, "text": text.strip()[:2000], "by": by.strip()[:60], "who": list(dict.fromkeys(who)) or [by.strip()[:60]], "milestone": milestone, "work_date": work_date,
                "answers": answers, "about": about, "due": due, "files": plain(list(attached))}
        h = sha256(canonical(body))
        with _db() as d:
            d.execute("INSERT INTO entries(record,n,body,hash,sig) VALUES(?,?,?,?,?)", (rid, body["n"], json.dumps(body, ensure_ascii=False), h.hex(), seal.sign(h)))
    if anchor:
        threading.Thread(target=lambda: (_stamp(rid, body["n"], h), _compare(r["event"], body)), daemon=True).start()
    else:
        _compare(r["event"], body)
    return {"n": body["n"], "body": body, "hash": h.hex()}


def plain(v):
    """Numbers that Python and a browser write the same way, so that both get the same fingerprint."""
    if isinstance(v, float):
        v = round(v, 4)
        v = int(v) if v.is_integer() else v
    if isinstance(v, (int, float)) and abs(v) > 2 ** 53:
        return str(v)               # a browser would round it
    return {k: plain(x) for k, x in v.items()} if isinstance(v, dict) else [plain(x) for x in v] if isinstance(v, (list, tuple)) else v


def _compare(event_id, body):
    """Look for each new picture in the records of the other teams in the same event."""
    if not event_id:
        return
    for f in body["files"]:
        if f["type"] != "photo" or "unread" in f["says"]:
            continue
        mine = files.thumb(STORE / f["sha256"])
        with _db() as d:
            older = d.execute("SELECT record,n,sha,thumb FROM looks WHERE event=? AND record<>? AND at<?", (event_id, body["record"], body["at"])).fetchall()
            d.execute("INSERT INTO looks VALUES(?,?,?,?,?,?,?)", (event_id, body["record"], body["n"], f["name"], f["sha256"], body["at"], mine))
        o = next((o for o in older if o["sha"] == f["sha256"]), None)
        same = 1.0 if o else 0.0
        if not o and older:
            same, o = max(((files.likeness(mine, o["thumb"]), o) for o in older), key=lambda x: x[0])
            if same >= files.SAME and not files.repeated(STORE / f["sha256"], STORE / o["sha"]):
                same = files.SAME - .01         # alike, and a person has to look
        if same >= files.ALIKE:
            with _db() as d:
                d.execute("INSERT INTO twins VALUES(?,?,?,?,?,?)", (body["record"], body["n"], f["name"], o["record"], o["n"], same))


def genesis(r: dict) -> str:
    """The first entry builds on the record's own description, so two records never share a chain."""
    return sha256(canonical({"record": r["id"], "name": r["name"], "team": r["team"], "created_at": r["created_at"]})).hex()


def _stamp(rid, n, digest):
    try:
        proof = ots.stamp(digest)
    except Exception:
        return              # offline: refresh() tries again, and every later entry covers this one
    with _db() as d:
        d.execute("UPDATE entries SET ots=? WHERE record=? AND n=? AND ots IS NULL", (proof, rid, n))


def refresh(rid: str, most=12):
    """Ask the calendars again for entries that are not yet in Bitcoin, newest first. A stamp on one
    entry covers every entry before it, so the newest ones are all that is needed."""
    r = load(rid)
    if not r or r["sample"]:
        return
    with _db() as d:
        rows = d.execute("SELECT n,hash,ots FROM entries WHERE record=? AND height IS NULL ORDER BY n DESC LIMIT ?", (rid, most)).fetchall()
    for e in rows:
        digest = bytes.fromhex(e["hash"])
        try:
            proof = ots.upgrade(e["ots"]) if e["ots"] else ots.stamp(digest)
            st = ots.check(proof, digest)
        except Exception:
            continue
        with _db() as d:
            d.execute("UPDATE entries SET ots=?, height=?, anchored_at=? WHERE record=? AND n=?", (proof, st["height"], st["time"], rid, e["n"]))


# ---------- carrying a record somewhere else ----------

def export(rid: str) -> dict:
    """Everything a stranger needs to check the chain without this server. Files travel as fingerprints.
    The server signs how long the record was on the day of the export, so a copy with its end cut off shows."""
    r = load(rid)
    whole = {"type": "poe/whole/v1", "record": r["id"], "entries": len(r["entries"]), "last": r["entries"][-1]["hash"] if r["entries"] else genesis(r), "at": iso(datetime.now(UTC)),
             "sample": bool(r["sample"]), "members": r["members"], "repo": r["repo"]}
    whole["sig"] = seal.sign(sha256(canonical(whole)))
    about = {"record": r["id"], "name": r["name"], "team": r["team"], "created_at": r["created_at"]}
    if r["imported"]:               # the server that kept it signed this, and we pass it on unchanged
        with _db() as d:
            o = d.execute("SELECT about,whole FROM origins WHERE record=?", (rid,)).fetchone()
        if not o:
            raise ValueError("This record was brought in by an old version of PoE. Use the file that it came from.")
        about, whole = json.loads(o["about"]), json.loads(o["whole"])
    with _db() as d:
        proofs = {e["n"]: e["ots"] for e in d.execute("SELECT n,ots FROM entries WHERE record=?", (rid,))}
    return {"type": "poe/record/v1", "about": about, "members": r["members"], "repo": r["repo"],
            "sample": bool(r["sample"]), "public_key": r["signer"], "whole": whole,
            "entries": [{"body": e["body"], "hash": e["hash"], "sig": e["sig"], "ots": base64.b64encode(proofs[e["n"]]).decode() if proofs[e["n"]] else None} for e in r["entries"]]}


def verify(b: dict) -> dict:
    """The checks the browser page also runs: one unbroken chain, signed by one server, codes that fit."""
    out = {"chain": True, "signed": True, "codes": True, "order": True, "entries": len(b["entries"]), "broken_at": None}
    prev = sha256(canonical(b["about"])).hex()
    for i, e in enumerate(b["entries"]):
        body, h = e["body"], sha256(canonical(e["body"]))
        if h.hex() != e["hash"] or body["prev"] != prev or body["n"] != i + 1 or body["record"] != b["about"]["record"]:
            out["chain"], out["broken_at"] = False, i + 1
            break
        out["signed"] &= seal.signed_by(b["public_key"], h, e["sig"])
        out["codes"] &= all(f["says"]["live"]["code"] == code_for(body["record"], f["says"]["live"]["hash"]) for f in body["files"] if "hash" in (f["says"].get("live") or {}))
        out["order"] &= in_order(body, b["entries"][i - 1]["body"] if i else None)
        prev = e["hash"]
    w = {k: v for k, v in (b.get("whole") or {}).items() if k != "sig"}
    out["whole"] = bool(w) and w.get("type") == "poe/whole/v1" and w.get("record") == b["about"]["record"] and w.get("entries") == len(b["entries"]) and w.get("last") == prev \
        and all(w.get(k) == b.get(k) for k in ("sample", "members", "repo")) \
        and seal.signed_by(b["public_key"], sha256(canonical(w)), b["whole"].get("sig") or "")
    out["ok"] = out["chain"] and out["order"] and out["signed"] and out["codes"] and out["whole"]
    return out


def in_order(body: dict, before: dict | None) -> bool:
    """An entry cannot be older than the Bitcoin block it holds, than the codes in its pictures, or than the entry
    before it. Miners set their clocks by hand, so a block may run up to two hours ahead."""
    at, skew = parse_time(body["at"]), timedelta(hours=2)
    known = ([body["block"]["mined"]] if body["block"] else []) + [f["says"]["live"]["after"] for f in body["files"] if "after" in (f["says"].get("live") or {})]
    return all(parse_time(t) - skew <= at for t in known) and (not before or parse_time(before["at"]) <= at)


FIELDS = {"file": {"type", "about", "members", "repo", "sample", "public_key", "whole", "entries"}, "about": {"record", "name", "team", "created_at"}, "row": {"body", "hash", "sig", "ots"},
          "body": {"record", "n", "prev", "at", "block", "kind", "text", "by", "who", "milestone", "work_date", "answers", "about", "due", "files"}, "block": {"height", "hash", "mined"},
          "upload": {"name", "sha256", "bytes", "type", "says"}, "live": {"code", "height", "hash", "after", "read_by", "foreign"}, "kept": {"percent", "entry"},
          "says": {"size", "taken", "camera", "ai", "edited", "live", "unread", "seconds", "points", "part", "made_with", "kept", "samples", "minutes", "backwards", "repeats", "columns", "peaks"}}


def sound(b: dict) -> bool:
    """A file from elsewhere may hold anything, so every field must be one that this server writes, and of its kind."""
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    only = lambda v, what: isinstance(v, dict) and set(v) <= FIELDS[what]
    whole, text = lambda v: num(v) and v == int(v), lambda v, most=2000: isinstance(v, str) and len(v) <= most
    hexa, when = lambda v: isinstance(v, str) and bool(re.fullmatch(r"[0-9a-f]{64}", v)), lambda v: text(v, 40) and bool(parse_time(v))
    flat = lambda v: v is None or isinstance(v, (str, int, float, bool))

    def says(s):
        live, kept = s.get("live"), s.get("kept")
        return only(s, "says") and (not live or only(live, "live")) and (not kept or only(kept, "kept")) and all(num(v) for v in (s.get("peaks") or {}).values()) and all(map(text, s.get("peaks") or {})) \
            and (s.get("samples") is None or {"minutes", "repeats", "backwards", "columns"} <= set(s)) and all(whole(s[k]) for k in ("points", "samples", "minutes", "repeats", "backwards", "columns", "seconds") if k in s) and all(when(s[k]) for k in ("taken",) if s.get(k)) \
            and all(flat(v) or (k in ("live", "kept", "peaks") and isinstance(v, dict) and all(map(flat, v.values()))) or (k == "size" and isinstance(v, list) and all(map(num, v))) for k, v in s.items()) \
            and (not live or (text(live.get("code"), 6) and (live.get("foreign") is True and "after" not in live or hexa(live.get("hash")) and whole(live.get("height")) and when(live.get("after"))))) \
            and (not kept or (whole(kept.get("percent")) and whole(kept.get("entry"))))

    def entry(x):
        k = x["block"]
        return only(x, "body") and (k is None or only(k, "block")) and all(only(f, "upload") for f in x["files"]) and bool(x["who"]) and (x["kind"] != "request" or bool(x["due"])) \
            and x["kind"] in (*KINDS, *ORGANISER) and text(x["text"]) and text(x["by"], 60) and when(x["at"]) and hexa(x["prev"]) and whole(x["n"]) and all(text(w, 60) for w in x["who"]) \
            and all(x[f] is None or whole(x[f]) for f in ("answers", "about")) and all(x[f] is None or (text(x[f], 10) and re.fullmatch(r"\d{4}-\d\d-\d\d", x[f]) and date.fromisoformat(x[f])) for f in ("work_date", "due")) \
            and (x["milestone"] is None or text(x["milestone"], 10)) and (k is None or (hexa(k["hash"]) and whole(k["height"]) and when(k["mined"]))) \
            and all(text(f["name"], 80) and hexa(f["sha256"]) and whole(f["bytes"]) and f["type"] in ("photo", "video", "cad", "log", "file") and says(f["says"]) for f in x["files"])
    try:
        return only(b, "file") and only(b["about"], "about") and all(only(e, "row") for e in b["entries"]) and when(b["about"]["created_at"]) and all(text(b["about"][k], 200) for k in ("record", "name", "team", "created_at")) and bool(b["members"]) and all(text(m, 60) for m in b["members"]) and all(hexa(e["hash"]) and entry(e["body"]) for e in b["entries"])
    except (KeyError, TypeError, AttributeError, ValueError, OverflowError, RecursionError):
        return False


def shows_live(body: dict, f: dict) -> bool:
    """A picture in which this server read the code by itself, of a block no more than four days older than the
    entry, so that Friday's picture can be logged on Monday.
    A code that somebody typed in says nothing about the picture."""
    l = f["says"].get("live") or {}
    return f["type"] in ("photo", "video") and bool(l.get("hash")) and l.get("read_by") == "machine" and parse_time(body["at"]) - parse_time(l["after"]) <= timedelta(days=4)


def solid(f: dict) -> bool:
    """A file that holds what its name promises. An empty or unreadable one backs nothing."""
    if "unread" in f["says"] or not f["bytes"]:
        return False
    if f["type"] == "log":
        return bool(f["says"].get("samples"))
    return bool(f["says"].get("points")) if f["type"] == "cad" and f["name"].lower().endswith(files.CAD) else True


def blocks_named(b: dict) -> dict:
    """Every Bitcoin block a record leans on. -> {hash: (height, mined)}"""
    out = {}
    for e in b["entries"]:
        if e["body"].get("block"):
            out[e["body"]["block"]["hash"]] = (e["body"]["block"]["height"], e["body"]["block"]["mined"])
        for f in e["body"]["files"]:
            if "hash" in (f["says"].get("live") or {}):
                out[f["says"]["live"]["hash"]] = (f["says"]["live"]["height"], f["says"]["live"]["after"])
    return out


def invented_block(b: dict) -> int | None:
    """Whoever runs their own server could make up a block and its date. The public chain settles it."""
    for h, (height, mined) in blocks_named(b).items():
        real = get_json(f"https://blockstream.info/api/block/{h}") if re.fullmatch(r"[0-9a-f]{64}", str(h)) else None
        if not real or real["height"] != height or iso(datetime.fromtimestamp(real["timestamp"], UTC)) != mined:
            return height
    return None


def bring_in(b: dict) -> str:
    """Take in a record that was kept on another server. Its own server's word then counts for nothing
    here: only Bitcoin can vouch for its dates."""
    if not isinstance(b, dict) or b.get("type") != "poe/record/v1":
        raise ValueError("That file is not a build record from PoE.")
    if not sound(b):
        raise ValueError("That file is damaged, or it was not made by PoE.")
    try:
        v = verify(b)
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ValueError("That file is damaged. Parts of the record are missing.")
    if not v["chain"]:
        raise ValueError(f"The chain in that file is broken at entry {v['broken_at']}. Something was changed after it was logged.")
    if not v["order"]:
        raise ValueError("The dates in that file contradict each other. An entry claims to be older than something it contains.")
    if not v["signed"] or not v["codes"]:
        raise ValueError("A signature or a live code in that file does not fit. Do not rely on it.")
    if not v["whole"]:
        raise ValueError("Entries are missing from the end of that file. Ask for a new download of the record.")
    if (height := invented_block(b)) is not None:
        raise ValueError(f"The file names Bitcoin block {height}, which the public chain does not confirm. If you are offline, try again later.")
    rid = "in" + secrets.token_hex(5)
    a = b["about"]
    with _db() as d:
        d.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (rid, None, str(a["name"])[:80], str(a["team"])[:80], json.dumps(b["members"]), str(b.get("repo") or "")[:200], secrets.token_urlsafe(12),
                                                                           secrets.token_urlsafe(12), int(bool(b.get("sample"))), 1, a["created_at"], b["public_key"]))
        d.execute("INSERT INTO origins VALUES(?,?,?)", (rid, json.dumps(a, ensure_ascii=False), json.dumps(b["whole"])))
        for e in b["entries"]:
            proof = base64.b64decode(e["ots"]) if e["ots"] else None
            d.execute("INSERT INTO entries(record,n,body,hash,sig,ots) VALUES(?,?,?,?,?,?)", (rid, e["body"]["n"], json.dumps(e["body"], ensure_ascii=False), e["hash"], e["sig"], proof))
    refresh(rid, most=400)          # each entry's own stamp counts here, not only the newest
    return rid


# ---------- what the organiser sees ----------

def has(e: dict, need: str) -> bool:
    fs = e["body"]["files"]
    return any(f["type"] == "photo" and shows_live(e["body"], f) for f in fs) if need == "live" else any(f["type"] == need and solid(f) for f in fs)


def standing(r: dict, m: dict, today: date) -> dict:
    """Where a team stands on one milestone. Worked out from the log, never typed in by anyone."""
    due, mine = date.fromisoformat(m["due"]), [e for e in r["entries"] if e["body"]["milestone"] == m["key"]]
    lacks, done = list(m["needs"]), None
    for e in mine:
        lacks = [n for n in lacks if not has(e, n)]
        if not lacks:
            done = e
            break
    out = {"key": m["key"], "entries": [e["n"] for e in mine], "lacks": lacks, "confirmed": any(e["body"]["kind"] == "confirm" and e["body"]["about"] in {x["n"] for x in mine} for e in r["entries"])}
    if done:
        late = (parse_time(done["body"]["at"]).date() - due).days
        return {**out, "state": "late" if late > 0 else "met", "days": max(0, late), "at": done["body"]["at"]}
    if due >= today:
        return {**out, "state": "started" if mine else "upcoming", "days": (due - today).days}
    return {**out, "state": "partial" if mine else "missing", "days": (today - due).days}


def copies(r: dict) -> list:
    """Pictures that another team of the same event logged first. -> [{n, name, team, at, sure}]"""
    with _db() as d:
        return [{**dict(x), "sure": x["likeness"] >= files.SAME} for x in d.execute("SELECT t.n,t.name,t.likeness,r.team,json_extract(e.body,'$.at') AS at FROM twins t JOIN records r ON r.id=t.other JOIN entries e ON e.record=t.other AND e.n=t.other_n WHERE t.record=? ORDER BY t.n", (r["id"],))]


def signs(r: dict, others=True) -> list:
    """What a careful person would ask about. Only facts, each with its ordinary explanation.
    A team that reads its own record is not told which other team it matches (`others`).
    -> [{signal, hard, title, detail, innocent, entries}]"""
    team = [e for e in r["entries"] if e["body"]["kind"] in KINDS]
    out = []

    def add(signal, hard, title, detail, innocent, entries):
        out.append({"signal": signal, "hard": hard, "title": title, "detail": detail, "innocent": innocent, "entries": sorted(set(entries))})

    shots = [(e, f) for e in team for f in e["body"]["files"]]
    made = [(e, f) for e, f in shots if f["says"].get("ai")]
    if made:
        e, f = made[0]
        add("ai_label", True, f"{_n(len(made), 'file')} {'says' if len(made) == 1 else 'say'} that AI made {'it' if len(made) == 1 else 'them'}", f"{f['name']} in entry {e['n']}: {f['says']['ai']}",
            "Concept art or a poster may be made this way quite openly.", [e["n"] for e, _ in made])
    twins, near = [t for t in copies(r) if t["sure"]], [t for t in copies(r) if not t["sure"]]
    if near:
        t = near[0]
        add("alike_photo", False, f"{_n(len(near), 'picture')} {'looks' if len(near) == 1 else 'look'} much like one that another team logged earlier",
            f"{t['name']} in entry {t['n']} resembles a picture that {t['team'] if others else 'another team'} logged on {day(parse_time(t['at']))}. Compare the two by eye", "Screenshots of the same program look alike, and so do two pictures of one bench.", [t["n"] for t in near])
    if twins:
        t = twins[0]
        add("reused_photo", True, f"{_n(len(twins), 'picture')} {'was' if len(twins) == 1 else 'were'} logged earlier by another team",
            f"{t['name']} in entry {t['n']} matches a picture that {t['team'] if others else 'another team'} logged on {day(parse_time(t['at']))}", "Two teams that share a workshop may have photographed the same thing.", [t["n"] for t in twins])
    foreign = [e for e, f in shots if (f["says"].get("live") or {}).get("foreign")]
    if foreign:
        add("foreign_code", True, "A photo shows a live code that this record never issued", f"See entry {foreign[0]['n']}", "Someone scanned the code of another project by mistake.", [e["n"] for e in foreign])
    orders = [e for e in team if INSTRUCTION.search(e["body"]["text"])]
    if orders:
        add("instruction", True, "An entry gives orders to an AI reviewer", f"Entry {orders[0]['n']} tries to instruct whoever checks this record. The agent treats it as text and nothing more", "A project about AI prompts may contain such text.", [e["n"] for e in orders])
    part = [(e, f) for e, f in shots if "AI tool" in str(f["says"].get("edited"))]
    if part:
        e, f = part[0]
        add("edited_photo", False, f"{_n(len(part), 'picture')} {'was' if len(part) == 1 else 'were'} changed with an AI tool", f"The metadata of {f['name']} in entry {e['n']} says that AI made a part of it. Ask for the picture as it left the camera", "Someone removed a passer-by or a messy background.", [e["n"] for e, _ in part])
    closed = [(e, f) for e, f in shots if f["type"] == "photo" and "unread" in f["says"]]
    if closed:
        e, f = closed[0]
        add("unread_photo", False, f"{_n(len(closed), 'picture')} cannot be opened", f"PoE could not read {f['name']} in entry {e['n']}, so nothing in it was checked", "The upload broke off, or the phone saved another format under this name.", [e["n"] for e, _ in closed])
    late = [(e, (parse_time(e["body"]["at"]).date() - date.fromisoformat(e["body"]["work_date"])).days) for e in team if e["body"]["work_date"]]
    late = [(e, d) for e, d in late if d > LATE]

    def within(seconds):            # the most entries that were logged in one stretch of this length
        return max(([x for x in team if 0 <= (parse_time(x["body"]["at"]) - parse_time(e["body"]["at"])).total_seconds() <= seconds] for e in team), key=len, default=[])
    burst, rush = within(172800), within(43200)
    if len(burst) >= 6 and len(burst) > 0.5 * len(team) and sum(1 for e, _ in late if e in burst) > 0.5 * len(burst):
        first, last = min(e["body"]["work_date"] or e["body"]["at"][:10] for e in burst), burst[-1]["body"]["at"][:10]
        add("burst", False, f"{len(burst)} of {len(team)} entries were written within two days", f"They describe work from {_day(first)} to {_day(last)}, but all of them were logged around {_day(last)}",
            "A team that kept its notes elsewhere and moved them over at the end. Ask to see those notes.", [e["n"] for e in burst])
    elif late:
        e, d = max(late, key=lambda x: x[1])
        add("late", False, f"{len(late)} of {len(team)} entries {'was' if len(late) == 1 else 'were'} logged more than a week after the work", f"Entry {e['n']} describes work that was {d} days old when it was logged", "Exams, travel, or a busy week in the workshop.", [e["n"] for e, _ in late])
    elif len(rush) >= 8 and len(rush) > 0.5 * len(team):
        add("rush", False, f"{len(rush)} of {len(team)} entries were written on one day", f"Entries {rush[0]['n']} to {rush[-1]['n']}, on {day(parse_time(rush[0]['body']['at']))}", "One person typed up the notes of a long day, or the whole project took one day.", [e["n"] for e in rush])
    times = [parse_time(e["body"]["at"]) for e in team]
    gaps = [(b - a, i) for i, (a, b) in enumerate(zip(times, times[1:]))]
    if gaps and max(gaps)[0] > timedelta(days=24):
        g, i = max(gaps)
        add("silence", False, f"Nothing was logged for {g.days} days", f"Between {day(times[i])} and {day(times[i + 1])}", "Exams, holidays, or parts that were late.", [team[i]["n"], team[i + 1]["n"]])
    cad = [(e, f) for e, f in shots if f["says"].get("points")]
    changed = [f for _, f in cad[1:] if f["says"]["points"] != cad[0][1]["says"]["points"] or (f["says"].get("kept") or {"percent": 100})["percent"] < 100]
    if cad and not changed and cad[0][1]["says"]["points"] >= 200 and len(team) >= 6:
        e, f = cad[0]
        add("cad_finished", False, "The CAD model arrived finished", f"{f['name']} in entry {e['n']} has {f['says']['points']} points and there is no earlier version of it", "Earlier versions may live in the team's CAD tool. Ask to see its history there.", [e["n"]])
    used = {}
    for e, f in shots:
        if f["type"] in ("photo", "video"):
            used.setdefault(f["sha256"], []).append((e, f))
    twice = [v for v in used.values() if len({e["n"] for e, _ in v}) > 1]
    if twice:
        v = max(twice, key=len)
        add("same_photo", False, f"{'One file backs' if len(twice) == 1 else f'{len(twice)} files back'} more than one entry", f"{v[0][1]['name']} was logged with entries {' and '.join(str(e['n']) for e, _ in v[:4])}", "One picture can show two finished parts.", [e["n"] for e, _ in v])
    old = [(e, f) for e, f in shots if f["type"] in ("photo", "video") and f["says"].get("taken") and abs((parse_time(f["says"]["taken"]).date() - _worked(e)).days) > LATE]
    if old:
        e, f = old[0]
        add("photo_date", False, f"{_n(len(old), 'picture')} {'was' if len(old) == 1 else 'were'} taken at another time than the entry says", f"The camera wrote {_day(f['says']['taken'][:10])} into {f['name']}, and entry {e['n']} is about {_worked(e).day} {_worked(e):%b %Y}",
            "A camera with a wrong clock, or an older picture used to explain something.", [e["n"] for e, _ in old])
    logs = [(e, f) for e, f in shots if f["type"] == "log" and f["says"].get("samples")]
    odd = [(e, f) for e, f in logs if f["says"].get("taken") and abs((parse_time(f["says"]["taken"]).date() - _worked(e)).days) > 2]
    if odd:
        e, f = odd[0]
        add("log_date", False, "A test log is from another day than its entry", f"{f['name']} starts on {_day(f['says']['taken'][:10])}, and entry {e['n']} is about {_worked(e).day} {_worked(e):%b %Y}", "A logger with a clock that was never set.", [e["n"] for e, _ in odd])
    loops = [(e, f) for e, f in logs if f["says"].get("repeats") or f["says"].get("backwards")]
    if loops:
        e, f = loops[0]
        add("log_repeats", False, f"Test log {f['name']} has irregularities", f"{f['says']['repeats']} blocks of readings repeat exactly" if f["says"]["repeats"] else f"The clock runs backwards {f['says']['backwards']} times",
            "A logger that restarts, or a sensor that freezes.", [e["n"] for e, _ in loops])
    wrong = [(e, f, *d) for e, f in logs for d in [over_log(e["body"]["text"], f["says"].get("peaks") or {})] if d]
    if wrong:
        e, f, said, peak, unit = wrong[0]
        add("log_disagrees", False, "A number in the text is higher than anything in its own test log", f"Entry {e['n']} says {said:g} {unit}. The highest reading in {f['name']} is {peak:g} {unit}",
            "The number came from another run, or the logger was set to another range.", [e["n"] for e, *_ in wrong])
    answered = {e["body"]["answers"] for e in r["entries"]}
    gone = [e for e in r["entries"] if e["body"]["kind"] == "request" and e["n"] not in answered and date.fromisoformat(e["body"]["due"]) < datetime.now(UTC).date()]
    if gone:
        add("unanswered", False, f"{_n(len(gone), 'spot check')} went unanswered", f"Entry {gone[0]['n']} asked for something by {_day(gone[0]['body']['due'])}", "The message was missed. Ask again.", [e["n"] for e in gone])
    reply = {e["n"]: [x for x in team if x["body"]["answers"] == e["n"]] for e in r["entries"] if e["body"]["kind"] == "request"}
    thin = [n for n, xs in reply.items() if xs and not any(shows_live(x["body"], f) for x in xs for f in x["body"]["files"])]
    if thin:
        add("thin_answer", False, f"{_n(len(thin), 'spot check')} {'was' if len(thin) == 1 else 'were'} answered without a live code", f"Entry {reply[thin[0]][0]['n']} answers entry {thin[0]}, and no picture in it shows a live code", "The question could be answered without a picture.", [x["n"] for n in thin for x in reply[n]])
    return out


UNITS = {"A": r"(current|amps?|_a$|[(\[]a[)\]])", "V": r"(volt|_v$|[(\[]v[)\]])", "W": r"(power|watt|_w$|[(\[]w[)\]])", "m/s": r"(speed|_ms$|m/s)"}


# "Rated for 100 A" and "a 60 A fuse" are not readings. The word has to stand right beside the number.
LIMIT = re.compile(r"\b(rated|rating|limit\w*|allow\w*|fuses?|capacity|budget|target|plan(ned)?|predicted|calculated|simulated|should|datasheet|spec)\b(\s+(?!drew|draws|pull|took|reach|hit|measur|read|peak|got|saw|held)\w+){0,4}\s*$", re.I)
OF_A_PART = re.compile(r"^\s*(\w+\s+)?(fuse|limit|rating|rated|breaker|esc|supply|target|budget|capacity|connector)\b", re.I)


def over_log(text: str, peaks: dict) -> tuple | None:
    """A figure in the text that the attached log never reached. -> (said, highest reading, unit)"""
    for unit, column in UNITS.items():
        read = [v for k, v in peaks.items() if re.search(column, k, re.I)]
        said = [float(m[1]) for m in re.finditer(rf"(\d+(?:\.\d+)?)\s?{re.escape(unit)}(?![\w/])", text) if not LIMIT.search(re.split(r"[.!?;,]\s", text[:m.start()])[-1]) and not OF_A_PART.match(text[m.end():])]
        if read and said and max(said) > 1.1 * max(read):
            return max(said), max(read), unit
    return None


def _worked(e) -> date:
    return date.fromisoformat(e["body"]["work_date"] or e["body"]["at"][:10])


def _day(s: str) -> str:
    return day(parse_time(s))


def _n(k: int, what: str) -> str:
    return f"{'One' if k == 1 else k} {what}{'' if k == 1 else 's'}"


def board(eid: str, today: date | None = None) -> dict:
    ev, today = event(eid), today or datetime.now(UTC).date()
    teams = []
    for rid in ev["records"]:
        r = load(rid)
        work = [e for e in r["entries"] if e["body"]["kind"] in KINDS]
        photos = [f for e in work for f in e["body"]["files"] if f["type"] == "photo"]
        teams.append({"id": rid, "name": r["name"], "team": r["team"], "members": len(r["members"]), "repo": r["repo"], "entries": len(work), "first": work[0]["body"]["at"] if work else None, "last": work[-1]["body"]["at"] if work else None,
                      "weeks": weeks(work, ev["created_at"], today), "photos": len(photos), "live": sum(shows_live(e["body"], f) for e in work for f in e["body"]["files"] if f["type"] == "photo"),
                      "milestones": [standing(r, m, today) for m in ev["milestones"]], "signs": signs(r),
                      "requests": [{"n": e["n"], "text": e["body"]["text"], "due": e["body"]["due"], "answered": next((x["n"] for x in r["entries"] if x["body"]["answers"] == e["n"]), None)} for e in r["entries"] if e["body"]["kind"] == "request"]})
    return {"id": eid, "name": ev["name"], "organiser": ev["organiser"], "sample": bool(ev["sample"]), "created_at": ev["created_at"], "milestones": ev["milestones"], "teams": teams, "rule": rule_text(ev)}


def weeks(work: list, start: str, today: date) -> list:
    """Entries per week since the event opened: the shape of a season."""
    a = parse_time(start).date()
    out = [0] * max(1, min(60, (today - a).days // 7 + 1))
    for e in work:
        i = (parse_time(e["body"]["at"]).date() - a).days // 7
        if 0 <= i < len(out):
            out[i] += 1
    return out


def rule_text(ev: dict) -> str:
    """A clause an organiser can paste into a rulebook."""
    lines = [f"Build record. Each team shall open a Proof of Engineering (PoE) record for {ev['name']} when it registers, and shall log its work in that record while the work is being done.",
             f"Work logged more than {LATE} days after it was done is accepted, and is shown to the judges as logged late.", "The record shall contain, by the dates given:"]
    for m in ev["milestones"]:
        d = date.fromisoformat(m["due"])
        lines.append(f"  {m['title']}, by {d.day} {d:%B %Y}" + (f", with {' and '.join(NEEDS[n] for n in m['needs'])}" if m["needs"] else "") + ".")
    return "\n".join(lines + ["A live code is the code PoE shows on the day. It must be visible in the photo.", "The organiser may ask a team for a photo of a named part with the live code in it. The team answers within the time given.",
                              "Setbacks and failed tests belong in the record and are not held against a team.", "A gap or a warning sign in a record is a reason to ask a question. It is not, by itself, a reason to penalise a team. People decide."])


TEMPLATES = [
    {"id": "aircraft", "name": "Student aircraft competition", "milestones": [["Concept and sizing", 3, []], ["CAD of the wing", 6, ["cad"]], ["Structure built", 10, ["live"]], ["Motor test", 10, ["log"]], ["Aircraft assembled", 14, ["live"]], ["First flight", 18, ["live", "log"]], ["Design report", 22, []]]},
    {"id": "vehicle", "name": "Student vehicle or robot competition", "milestones": [["Concept and targets", 3, []], ["CAD of the frame", 6, ["cad"]], ["Frame built", 12, ["live"]], ["Drivetrain test", 15, ["log"]], ["Rolling vehicle", 18, ["live"]], ["First full run", 22, ["live", "log"]]]},
    {"id": "grant", "name": "Grant or accelerator", "milestones": [["Plan and targets", 2, []], ["First working prototype", 10, ["live"]], ["Test results", 16, ["log"]], ["Second prototype", 22, ["live"]], ["Final demonstration", 26, ["live", "video"]]]},
    {"id": "course", "name": "Capstone course", "milestones": [["Problem and requirements", 2, []], ["Design review", 6, ["cad"]], ["Prototype", 10, ["live"]], ["Test results", 13, ["log"]], ["Final build", 16, ["live"]]]},
]


# ---------- where a spot check would tell the organiser most ----------

def gaps(r: dict, milestones: list) -> list:
    """The weakest places in a record, worst first. -> [{why, entries}]"""
    team, out = [e for e in r["entries"] if e["body"]["kind"] in KINDS], []
    for s in signs(r):
        if s["signal"] in ("ai_label", "reused_photo", "foreign_code"):
            out.append({"why": s["detail"], "entries": s["entries"][:1]})
    for e in team:
        b = e["body"]
        if b["kind"] == "build" and not any(has(e, n) for n in ("live", "video")):
            out.append({"why": f"Entry {e['n']} reports something built, without a photo that shows a live code", "entries": [e["n"]]})
    for m in milestones:
        if not any(e["body"]["milestone"] == m["key"] for e in team) and date.fromisoformat(m["due"]) < datetime.now(UTC).date():
            out.append({"why": f"Nothing was logged for the milestone '{m['title']}'", "entries": [], "milestone": m["title"]})
    shown = [e for e in team if e["body"]["kind"] == "build" and has(e, "live")]
    for e in reversed(shown):       # a record with no weak spots is still asked something, about a part it has already shown
        out.append({"why": f"Entry {e['n']} shows this part. A new photo from another side would confirm that it exists", "entries": [e["n"]]})
    return out

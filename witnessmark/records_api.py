"""The build-record side of the app: events, teams, entries, live codes and spot checks.

On this machine the app is open to whoever sits at it. On a public host every record has two keys, one to
write and one to read, and every event has one for its organiser. Only their holders get in. The sample
event is open to read for everyone."""
import asyncio
import io
import json
import re
from datetime import date, datetime

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from . import agent, files, llm, record
from .config import PUBLIC
from .ledger import UTC

api = APIRouter(prefix="/api")
MOST_BYTES, MOST_FILES = 60_000_000, 8
PICTURES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def _at_home(request: Request) -> bool:
    """The host name is checked too, so that a web page that points its own name at this machine gets nothing."""
    return not PUBLIC and bool(request.client) and request.client.host in ("127.0.0.1", "::1", "testclient") and request.url.hostname in ("127.0.0.1", "localhost", "::1", "testserver")


def rights(request: Request, r: dict) -> dict:
    """What this visitor may do with a record."""
    key, ev = request.headers.get("x-poe-key") or request.query_params.get("key") or "", record.event(r["event"]) if r["event"] else None
    home, organiser = _at_home(request), bool(ev and key and key == ev["key"])
    write = (home or bool(key and key == r["key"])) and not r["imported"]
    return {"view": home or bool(r["sample"]) or write or organiser or bool(key and key == r["view"]), "write": write, "organise": (home or organiser) and not r["imported"]}


def open_record(request: Request, rid: str, need="view") -> dict:
    r = record.load(rid)
    if not r or not rights(request, r)["view"]:
        raise HTTPException(404, "There is no such record, or the link is missing its key.")
    if not rights(request, r)[need]:
        raise HTTPException(403, "This link can only read the record." if need == "write" else "Only the organiser of the event can do this.")
    return r


def _ask(fn, *a, **k):
    try:
        return fn(*a, **k)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e) if isinstance(e, ValueError) else "Something is missing in that request.")


@api.get("/records")
def listing(request: Request):
    d = record.listing()
    if not _at_home(request):
        d = {k: [x for x in v if x["sample"]] for k, v in d.items()}
    return {**d, "templates": record.TEMPLATES, "kinds": record.KINDS, "needs": record.NEEDS}


@api.post("/events")
async def new_event(request: Request):
    b = await request.json()
    ev = _ask(record.new_event, b.get("name", ""), b.get("organiser", ""), b.get("milestones") or [])
    return {"id": ev["id"], "key": ev["key"]}


@api.get("/events/{eid}")
def board(request: Request, eid: str):
    ev = record.event(eid)
    key = request.headers.get("x-poe-key") or ""
    if not ev or not (_at_home(request) or ev["sample"] or (key and key == ev["key"])):
        raise HTTPException(404, "There is no such event, or the link is missing its key.")
    return record.board(eid)


@api.get("/events/{eid}/invitation")
def invitation(eid: str):
    """What a team sees before it joins. Whoever has the address of an event may join it and see nothing else."""
    ev = record.event(eid)
    if not ev:
        raise HTTPException(404, "There is no such event. Ask the organiser for a new link.")
    return {"id": eid, "name": ev["name"], "organiser": ev["organiser"], "milestones": [{"title": m["title"], "due": m["due"]} for m in ev["milestones"]], "open": not (PUBLIC and ev["sample"])}


@api.post("/records")
async def new_record(request: Request):
    b = await request.json()
    if b.get("event") and (record.event(b["event"]) or {}).get("sample") and not _at_home(request):
        raise HTTPException(403, "The sample event takes no new teams. Start a record without an event, or set up your own.")
    r = _ask(record.new_record, b.get("name", ""), b.get("team", ""), b.get("members") or [], b.get("repo", ""), b.get("event") or None)
    return {"id": r["id"], "key": r["key"], "view": r["view"]}


@api.get("/records/{rid}")
def one(request: Request, rid: str):
    r = open_record(request, rid)
    may, ev = rights(request, r), record.event(r["event"]) if r["event"] else None
    today, others = datetime.now(UTC).date(), may["organise"] or bool(r["sample"])
    work = [e for e in r["entries"] if e["body"]["kind"] in record.KINDS]
    marks = [record.standing(r, m, today) for m in ev["milestones"]] if ev else []
    return {"id": rid, "name": r["name"], "team": r["team"], "members": r["members"], "repo": r["repo"], "sample": bool(r["sample"]), "imported": bool(r["imported"]), "created_at": r["created_at"],
            "event": {k: ev[k] for k in ("id", "name", "organiser", "milestones")} if ev else None, "standing": marks, "signs": record.signs(r, others), "copies": record.copies(r) if others else [{**c, "team": "Another team"} for c in record.copies(r)], "weeks": record.weeks(work, r["created_at"], today),
            "entries": [{**e["body"], "hash": e["hash"], "stamped": e["stamped"], "bitcoin": e["height"], "anchored_at": e["anchored_at"]} for e in r["entries"]],
            "kinds": record.KINDS, "organiser_kinds": record.ORGANISER, "may": may, **({"keys": {"read": r["view"], "write": r["key"]}} if may["write"] else {})}


@api.get("/records/{rid}/code")
async def code(request: Request, rid: str):
    open_record(request, rid, "write")
    c = await asyncio.to_thread(record.live_code, rid)
    if not c:
        raise HTTPException(503, "The newest Bitcoin block could not be read, so there is no live code right now. Entries still work without one.")
    import qrcode
    import qrcode.image.svg
    buf = io.BytesIO()
    qrcode.make(c["qr"], image_factory=qrcode.image.svg.SvgPathImage, border=2).save(buf)
    return {**c, "svg": buf.getvalue().decode()}


@api.post("/records/{rid}/entries")
async def entry(request: Request, rid: str, kind: str = Form(...), text: str = Form(...), by: str = Form(...), who: str = Form("[]"), milestone: str = Form(""), work_date: str = Form(""),
                code: str = Form(""), answers: str = Form(""), files: list[UploadFile] = []):
    r = open_record(request, rid, "write")
    if kind not in record.KINDS:
        raise HTTPException(400, "Choose what kind of work this was.")
    sent = [f for f in files if f.filename]
    if len(sent) > MOST_FILES or any((f.size or 0) > MOST_BYTES for f in sent):
        raise HTTPException(400, f"Send up to {MOST_FILES} files of up to {MOST_BYTES // 1_000_000} MB each.")
    if any(f.filename.lower().endswith((".heic", ".heif")) for f in sent):
        raise HTTPException(400, "PoE cannot read HEIC pictures. Save the photo as JPEG, which keeps its date, and add it again.")
    names = [str(n)[:60] for n in _ask(json.loads, who)][:20]
    if not by.strip():
        raise HTTPException(400, "Say who is writing this entry.")

    def work():
        kept = [record.keep(f.file, f.filename) for f in sent]
        for n in [by, *names]:
            record.add_member(rid, n)
        return record.append(rid, kind, text, by, who=names, attached=kept, milestone=milestone or None, work_date=work_date or None, written_code=code, answers=int(answers) if answers.isdigit() else None)
    e = await asyncio.to_thread(lambda: _ask(work))
    return {"n": e["n"], "hash": e["hash"], "files": e["body"]["files"], "block": e["body"]["block"], "record": r["id"]}


@api.post("/records/{rid}/requests")
async def spot_check(request: Request, rid: str):
    """The organiser asks for proof of one part. The question goes into the team's record, where it stays."""
    r, b = open_record(request, rid, "organise"), await request.json()
    due = _ask(date.fromisoformat, b.get("due") or "")
    if due < datetime.now(UTC).date():
        raise HTTPException(400, "Give the team a date that is still to come.")
    by = (record.event(r["event"]) or {}).get("organiser") or (b.get("by") or "Organiser")
    return await asyncio.to_thread(lambda: {"n": _ask(record.append, rid, "request", b.get("text", ""), by, due=due.isoformat())["n"]})


@api.post("/records/{rid}/confirm")
async def confirm(request: Request, rid: str):
    r, b = open_record(request, rid, "organise"), await request.json()
    if not r["event"]:
        raise HTTPException(400, "Only the organiser of an event can confirm work, and this record is not part of one.")
    if b.get("about") not in {e["n"] for e in r["entries"] if e["body"]["kind"] in record.KINDS}:
        raise HTTPException(400, "Choose the entry that you saw in person.")
    by = (record.event(r["event"]) or {}).get("organiser") or (b.get("by") or "Organiser")
    return await asyncio.to_thread(lambda: {"n": _ask(record.append, rid, "confirm", b.get("text", ""), by, about=b["about"])["n"]})


@api.post("/records/{rid}/suggest")
async def suggest(request: Request, rid: str):
    """The agent finds the weakest places and words a request for each. Nothing is sent from here."""
    r = open_record(request, rid, "organise")
    try:
        return await asyncio.to_thread(agent.suggest_checks, r, (record.event(r["event"]) or {}).get("milestones", []))
    except Exception as e:
        if not llm.is_down(e):
            raise
        raise HTTPException(503, llm.UNREACHABLE)


@api.get("/records/{rid}/export")
def export(request: Request, rid: str):
    open_record(request, rid)
    return Response(json.dumps(_ask(record.export, rid), ensure_ascii=False, indent=1), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="poe-record-{rid}.json"'})


@api.post("/records/{rid}/refresh")
async def refresh(request: Request, rid: str):
    open_record(request, rid)
    await asyncio.to_thread(record.refresh, rid)
    return {"anchored": sum(1 for e in record.load(rid)["entries"] if e["height"])}


@api.post("/import")
async def bring_in(request: Request):
    if not _at_home(request):
        raise HTTPException(403, "Records can only be brought in on your own copy of PoE.")
    raw = await request.body()
    if len(raw) > 30_000_000:
        raise HTTPException(400, "That file is too large for a build record.")
    try:
        b = json.loads(raw)
    except (ValueError, RecursionError):
        raise HTTPException(400, "That file is not a build record from PoE.")
    return {"id": await asyncio.to_thread(lambda: _ask(record.bring_in, b))}


@api.get("/records/{rid}/files/{sha}")
def a_file(request: Request, rid: str, sha: str, small: int = 0):
    """Only files that belong to the record, and nothing that a browser would run."""
    r = open_record(request, rid)
    f = next((f for e in r["entries"] for f in e["body"]["files"] if f["sha256"] == sha), None)
    path = record.STORE / sha
    if not f or not re.fullmatch(r"[0-9a-f]{64}", sha) or not path.exists():
        raise HTTPException(404, "That file is not on this server.")
    safe = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox", "Cache-Control": "private, max-age=31536000, immutable"}
    kind = PICTURES.get("." + f["name"].rsplit(".", 1)[-1].lower())
    if kind and small:
        data = files.small(path)
        if data:
            return Response(data, media_type="image/jpeg", headers=safe)
    return FileResponse(path, media_type=kind or "application/octet-stream", filename=f["name"], content_disposition_type="inline" if kind else "attachment", headers=safe)


def refused(request: Request, rid: str) -> JSONResponse | None:
    r = record.load(rid)
    return None if r and rights(request, r)["view"] else JSONResponse({"detail": "There is no such record."}, 404)

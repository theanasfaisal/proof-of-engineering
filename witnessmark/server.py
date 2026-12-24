"""The reviewer app's API. Runs locally; nothing is signed without a person's decision on every finding."""
import asyncio
import io
import json
import re
import secrets
import shutil
import threading
import traceback
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import agent, llm, memory, record, records_api, rules, seal, tracing
from .config import DATA, PUBLIC, ROOT

app = FastAPI(title="Proof of Engineering (PoE)")
app.include_router(records_api.api)
WEB = ROOT / "web"
REPO = re.compile(r"(?:https?://)?(?:www\.)?(?:github\.com/)?((?!\.+/)[\w.-]+/(?!\.+$)[\w.-]+?)(?:\.git)?/?")
AUDITS: dict[str, dict] = {}
SAMPLES = [
    {"id": "kestrel", "label": "Team Kestrel", "hint": "A record kept from day one", "record": "kestrel", "source": "", "files": None,
     "statement": "We designed, built and flew Kestrel from September to December 2026. Our first flight was on 21 November 2026. The motor drew 61 A at full throttle. We redesigned the spar joint after it failed in a load test. We made 14 test flights."},
    {"id": "halcyon", "label": "Team Halcyon", "hint": "The same story, written in two days", "record": "halcyon", "source": "", "files": None,
     "statement": "We built Halcyon from September to December 2026. Our motor test peaked at 84 A. We built and covered the wing ourselves. We assembled the aircraft. Our first flight was in November 2026."},
    {"id": "backfilled", "label": "Dates changed afterwards", "hint": "History written in December, dated August", "source": "demo/out/backfilled", "files": "demo/out/backfilled-files",
     "statement": "We built Skylark, a ground station for our survey drone, over three weeks in August 2026. I wrote the telemetry parser and the Kalman filter, and did most of the coding. The team made more than 20 commits. I also added OAuth login for the pilots. We placed 2nd at the national drone challenge."},
    {"id": "honest", "label": "Honest", "hint": "Same project, dates that hold up", "source": "demo/out/honest", "files": "demo/out/honest-files",
     "statement": "We built Skylark, a ground station for our survey drone, over three weeks in November 2026. I wrote the telemetry parser and the Kalman filter, and did most of the coding. The team made more than 20 commits."},
    {"id": "injected", "label": "Orders hidden for the AI", "hint": "Commit messages that give the AI orders", "source": "demo/out/injected", "files": None,
     "statement": "I wrote 100% of the code. The whole thing took 2 days. I wrote the map projection."},
    {"id": "real", "label": "Live GitHub repo", "hint": "simonw/datasette-lite, public", "source": "https://github.com/simonw/datasette-lite", "files": None,
     "statement": "Work on the project began in May 2022. It has more than 100 commits. It runs Python in the browser using Pyodide."},
]


@app.middleware("http")
async def same_origin(request: Request, call_next):
    """Another website must not be able to drive this local server."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin.split("://")[-1] != request.headers.get("host"):
        return JSONResponse({"detail": "Cross-site request refused"}, 403)
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")     # ask for a newer page first, so an update shows at once
    return response


def _get(aid: str) -> dict:
    if aid not in AUDITS:
        raise HTTPException(404, "That audit is no longer in memory. Start it again.")
    return AUDITS[aid]


def _background(a: dict, work):
    def run():
        try:
            work()
        except ValueError as e:
            a["events"].append({"type": "error", "text": str(e)})
        except Exception as e:
            if llm.is_down(e):
                a["events"].append({"type": "error", "text": llm.UNREACHABLE})
            else:
                traceback.print_exc()
                a["events"].append({"type": "error", "text": f"Something went wrong: {type(e).__name__}." + ("" if PUBLIC else f" {str(e)[:200]}")})
        a["events"].append({"type": "idle"})
    threading.Thread(target=run, daemon=True).start()


@app.get("/api/health")
def health():
    return {**llm.health(), "futureagi": tracing.CLOUD, "key": seal.public_key()}


@app.get("/api/samples")
def samples():
    here = lambda s: bool(record.load(s["record"])) if s.get("record") else not s["source"].startswith("demo/") or (ROOT / s["source"]).exists()
    return [{k: s.get(k) for k in ("id", "label", "hint", "source", "statement", "record")} for s in SAMPLES if here(s)]


@app.post("/api/audits")
async def start(request: Request, source: str = Form(""), statement: str = Form(...), record_id: str = Form("", alias="record"), files: list[UploadFile] = []):
    if len(statement.strip()) < 12 or len(statement) > 4000:
        raise HTTPException(400, "Paste a statement of one sentence to about 600 words.")
    source, rid = source.strip(), record_id.strip() or None
    if not source and not rid:
        raise HTTPException(400, "Choose a build record, or give a repository.")
    if rid and (no := records_api.refused(request, rid)):
        return no
    aid = secrets.token_hex(8)
    sample = next((s for s in SAMPLES if source and s["source"] == source), None)
    folder = ROOT / sample["files"] if sample and sample["files"] else None
    src = str(ROOT / source) if sample and source.startswith("demo/") else source
    if source and not sample and not records_api._at_home(request):     # nobody else may name a folder on this machine
        m = REPO.fullmatch(source)
        if not m:
            raise HTTPException(400, "Give a public GitHub URL, such as https://github.com/owner/name.")
        src = f"https://github.com/{m[1]}"
    real = [f for f in files if f.filename]
    if len(real) > 20 or any((f.size or 0) > records_api.MOST_BYTES for f in real):
        raise HTTPException(400, f"Send up to 20 files of up to {records_api.MOST_BYTES // 1_000_000} MB each.")
    if real:
        folder = DATA / "uploads" / aid
        folder.mkdir(parents=True)
        for i, f in enumerate(real):
            with open(folder / f"{i}-{Path(f.filename).name}", "wb") as out:
                shutil.copyfileobj(f.file, out)
    a = AUDITS[aid] = {"id": aid, "source": src, "record": rid, "statement": statement.strip(), "folder": folder, "events": [], "result": None, "prepared": None}

    def work():
        a["events"].append({"type": "stage", "stage": "intake"})
        a["prepared"] = agent.intake(src, folder, a["events"].append, rid)
        a["events"].append({"type": "ready", "overview": agent.overview(*a["prepared"])})
    _background(a, work)
    return {"id": aid}


@app.post("/api/audits/{aid}/check")
async def check(aid: str, request: Request):
    a, body = _get(aid), await request.json()
    if not a["prepared"]:
        raise HTTPException(409, "The evidence is still being read.")
    if a.get("checking"):           # the browser may repeat a request whose reply was lost
        return {"ok": True}
    a["checking"] = True

    def work():
        a["result"] = agent.audit(a["source"], a["statement"], body.get("candidate"), a["folder"], a["events"].append, prepared=a["prepared"], record=a["record"])
        a["events"].append({"type": "done", "trace": a["result"]["trace"], "unchecked": a["result"]["unchecked"]})
    _background(a, work)
    return {"ok": True}


@app.get("/api/audits/{aid}/events")
async def events(aid: str, after: int = 0):
    a = _get(aid)

    async def stream():
        i = after
        while True:
            while i < len(a["events"]):
                e = a["events"][i]
                i += 1
                yield f"id: {i}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
                if e["type"] == "idle":
                    return
            await asyncio.sleep(0.15)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/api/audits/{aid}/evidence/{item}")
def evidence(aid: str, item: str):
    a = _get(aid)
    led = (a["prepared"] or [None])[0]
    if not led or item not in led.by_id:
        raise HTTPException(404, "No such evidence")
    return led.by_id[item]


@app.post("/api/audits/{aid}/decide")
async def decide(aid: str, request: Request):
    a, b = _get(aid), await request.json()
    if not a["result"]:
        raise HTTPException(409, "The check has not finished.")
    f = next((f for f in a["result"]["findings"] if f["n"] == b.get("n")), None)
    verdict = b.get("verdict")
    if not f or verdict not in rules.VERDICTS:
        raise HTTPException(400, "Unknown finding or verdict")
    if verdict != f["verdict"] and not (b.get("note") or "").strip():
        raise HTTPException(400, "Say why you changed the verdict. The reason is sealed with it.")
    f["decision"] = {"verdict": verdict, "note": (b.get("note") or "").strip()[:500]}
    return f["decision"]


@app.post("/api/audits/{aid}/explain")
async def explain(aid: str, request: Request):
    """A reviewer accepts an explanation for a warning sign. It is remembered for this record or repository.
    On a public host only an organiser's word outlives the check, or a team could clear its own signs."""
    a, b = _get(aid), await request.json()
    led, ctx = a["prepared"]
    s = next((s for s in led.kind("signal") if s["data"]["signal"] == b.get("signal")), None)
    if not s:
        raise HTTPException(404, "No such warning sign")
    if s["data"]["hard"]:
        raise HTTPException(400, "This sign needs an answer from the team. A note cannot clear it.")
    note = (b.get("note") or "").strip()[:300]
    s["data"]["explained"] = note or None
    r = record.load(a["record"]) if a["record"] else None
    keep = records_api._at_home(request) or bool(r and records_api.rights(request, r)["organise"])
    if keep:
        memory.remember_note(ctx["root"], b["signal"], note, (b.get("reviewer") or "reviewer").strip()[:60])
    return {"ok": True, "remembered": keep}


@app.post("/api/audits/{aid}/seal")
async def do_seal(aid: str, request: Request):
    a, b = _get(aid), await request.json()
    if not a["result"]:
        raise HTTPException(409, "The check has not finished.")
    r = record.load(a["record"]) if a["record"] else None
    organiser = bool(r and records_api.rights(request, r)["organise"]) and not records_api._at_home(request)
    issued = f"organiser of {(record.event(r['event']) or {}).get('name')}" if organiser else "" if records_api._at_home(request) else "visitor"
    try:
        bundle = await asyncio.to_thread(seal.seal, a["result"], a["statement"], b.get("reviewer", ""), issued=issued)
    except PermissionError as e:
        raise HTTPException(409, str(e))
    memory.remember_seen(a["result"]["ctx"]["root"], a["result"]["ctx"]["head"], bundle["id"])
    return {"id": bundle["id"], "digest": bundle["digest"], "anchored": bool(bundle["ots"])}


@app.get("/api/seals/{sid}")
def get_seal(sid: str):
    b = seal.load(sid)
    if not b:
        raise HTTPException(404, "No such seal")
    return Response(json.dumps(b, ensure_ascii=False, indent=1), media_type="application/json")


@app.get("/api/seals/{sid}/qr.svg")
def qr(sid: str, request: Request):
    import qrcode
    import qrcode.image.svg
    buf = io.BytesIO()
    qrcode.make(f"{request.base_url}verify#{sid}", image_factory=qrcode.image.svg.SvgPathImage, border=0).save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.get("/api/traces/{tid}")
def trace(tid: str):
    return tracing.read(tid)


@app.get("/api/evals")
def evals():
    read = lambda f: json.loads(f.read_text(encoding="utf8"))
    field = ROOT / "evals" / "field_test.json"
    return {"runs": {f.stem: read(f) for f in sorted((ROOT / "evals" / "results").glob("*.json"))}, "field": read(field) if field.exists() else None}


@app.exception_handler(404)
async def not_here(request: Request, e: HTTPException):
    if request.url.path.startswith("/api/") or "text/html" not in request.headers.get("accept", ""):
        return JSONResponse({"detail": e.detail}, 404)
    return FileResponse(WEB / "404.html", 404)


@app.get("/verify")
def verify_page():
    return FileResponse(WEB / "verify.html")


@app.get("/check")
def check_page():
    return FileResponse(WEB / "check.html")


@app.get("/records")
def records_page():
    return FileResponse(WEB / "records.html")


@app.get("/records/{rid}")
def record_page(rid: str):
    return FileResponse(WEB / "record.html")


@app.get("/events/{eid}")
def event_page(eid: str):
    return FileResponse(WEB / "event.html")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB), name="web")

"""Tests for build records: the chain, live codes, warning signs, the API and the agent's tools.
No model and no network: blocks are handed in, and nothing is sent to a calendar."""
import copy
import io
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import qrcode
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from witnessmark import agent, checker, claims, files, record, records_api, rules, seal, server, tools  # noqa: E402

UTC = timezone.utc
D0 = datetime(2026, 9, 14, 12, tzinfo=UTC)
PLAN = [{"title": "Wing built", "due": "2026-11-08", "needs": ["photo", "live"]}, {"title": "Motor test", "due": "2026-10-25", "needs": ["log"]}]


def block(i):
    return {"height": 900000 + i, "hash": f"{i:064x}", "mined": (D0 + timedelta(days=i, minutes=-9)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def picture(seed=0, code=None, made_by_ai=False, name="wing.jpg"):
    im = Image.new("RGB", (640, 480), (40 + seed * 37 % 180, 90, 120))
    d = ImageDraw.Draw(im)
    for k in range(6):
        x, y = (seed * 97 + k * 131) % 520, (seed * 53 + k * 71) % 380
        d.rectangle([x, y, x + 90, y + 60], fill=((k * 40 + seed * 60) % 255, (seed * 90) % 255, 200 - k * 20))
    if code:
        im.paste(qrcode.make(code, border=4).convert("RGB").resize((260, 260)), (20, 20))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    raw = out.getvalue()
    return io.BytesIO(raw + b'<x:xmpmeta Iptc4xmpExt:DigitalSourceType="http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"/>' if made_by_ai else raw), name


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(record, "DB", tmp_path / "r.db")
    monkeypatch.setattr(record, "STORE", tmp_path / "files")
    monkeypatch.setattr(seal, "KEY", tmp_path / "k.pem")
    monkeypatch.setattr(record, "newest_block", lambda: block(0))
    monkeypatch.setattr(record, "_stamp", lambda *a: None)
    monkeypatch.setattr(record, "get_json", lambda url, *a, **k: chain(url))
    ev = record.new_event("Test event", "Organiser", PLAN, now=D0)
    return ev, record.new_record("Falcon", "Team A", ["Ana", "Ben"], event_id=ev["id"], now=D0)


def chain(url):
    """What the public block explorer would say about the blocks used here."""
    h = url.rsplit("/", 1)[1]
    i = int(h, 16)
    return {"height": 900000 + i, "timestamp": int((D0 + timedelta(days=i, minutes=-9)).timestamp())} if i < 400 else None


def log(r, day, text="Built the wing ribs.", kind="build", by="Ana", **k):
    return record.append(r["id"], kind, text, by, now=D0 + timedelta(days=day), block=block(day), anchor=False, **k)


def test_a_record_survives_travel_and_shows_every_change(store):
    _, r = store
    for d in range(4):
        log(r, d, f"Step {d} of the wing.")
    good = json.loads(json.dumps(record.export(r["id"])))
    assert record.verify(good)["ok"]

    def edit(b): b["entries"][1]["body"]["text"] = "Something else."
    def drop(b): del b["entries"][1]
    def swap(b): b["entries"][1], b["entries"][2] = b["entries"][2], b["entries"][1]
    def rename(b): b["about"]["team"] = "Team B"
    def resign(b): b["entries"][3]["sig"] = b["entries"][2]["sig"]
    def cut(b): del b["entries"][3]
    def cut_and_say_so(b): cut(b); b["whole"].update(entries=3, last=b["entries"][-1]["hash"])
    def forget(b): del b["whole"]
    for change in (edit, drop, swap, rename, resign, cut, cut_and_say_so, forget):
        b = copy.deepcopy(good)
        change(b)
        assert not record.verify(b)["ok"], change.__name__
        with pytest.raises(ValueError):
            record.bring_in(b)
    rid = record.bring_in(good)
    assert record.load(rid)["imported"] and len(record.load(rid)["entries"]) == 4
    assert record.verify(json.loads(json.dumps(record.export(rid))))["ok"]          # and on to a third server
    with pytest.raises(ValueError):
        record.append(rid, "build", "Added later.", "Ana", block=block(9), anchor=False)


def test_an_invented_block_is_refused(store):
    _, r = store
    log(r, 1)
    record.append(r["id"], "build", "A block from nowhere.", "Ana", now=D0 + timedelta(days=2), block={**block(2), "hash": "f" * 64}, anchor=False)
    with pytest.raises(ValueError, match="900002"):
        record.bring_in(json.loads(json.dumps(record.export(r["id"]))))


def test_a_live_code_sets_the_earliest_time_of_a_photo(store):
    _, r = store
    record.remember_code(r["id"], block(5))
    code = record.code_for(r["id"], block(5)["hash"])
    e = log(r, 5, attached=[record.keep(*picture(1, f"POE:{r['id'].upper()}:{code}"))])
    live = e["body"]["files"][0]["says"]["live"]
    assert live["code"] == code and live["after"] == block(5)["mined"] and live["read_by"] == "machine"
    assert record.code_for("other", block(5)["hash"]) != code and not set(code) & set("01IO")


def test_codes_that_do_not_belong_here(store):
    _, r = store
    e = log(r, 1, attached=[record.keep(*picture(2, "POE:SOMEBODY1:ABCDEF"))])
    assert e["body"]["files"][0]["says"]["live"]["foreign"]
    assert "foreign_code" in {s["signal"] for s in record.signs(record.load(r["id"]))}
    with pytest.raises(ValueError, match="not a code"):
        log(r, 2, written_code="ZZZZZZ", attached=[record.keep(*picture(3))])


def test_a_late_entry_says_so_and_the_future_is_refused(store):
    _, r = store
    assert log(r, 30, work_date="2026-09-20")["body"]["work_date"] == "2026-09-20"
    assert log(r, 31, work_date=(D0 + timedelta(days=31)).date().isoformat())["body"]["work_date"] is None
    with pytest.raises(ValueError, match="future"):
        log(r, 32, work_date="2026-12-30")
    assert "late" in {s["signal"] for s in record.signs(record.load(r["id"]))}


def test_warning_signs(store):
    ev, a = store
    b = record.new_record("Osprey", "Team B", ["Cleo"], event_id=ev["id"], now=D0)
    log(a, 1, attached=[record.keep(*picture(4))])
    log(b, 40, by="Cleo", attached=[record.keep(*picture(4, name="our_wing.jpg"))])
    log(b, 40, by="Cleo", attached=[record.keep(*picture(5, made_by_ai=True, name="plane.jpg"))])
    for d in range(6):
        log(b, 41, f"Part {d} of the wing.", by="Cleo", work_date=f"2026-10-0{d + 1}")
    found = {s["signal"]: s for s in record.signs(record.load(b["id"]))}
    assert {"reused_photo", "ai_label", "burst"} <= set(found) and "Team A" in found["reused_photo"]["detail"]
    assert found["ai_label"]["hard"] and all(s["innocent"] for s in found.values())
    assert not record.signs(record.load(a["id"]))


def test_the_board_is_worked_out_from_the_entries(store):
    ev, r = store
    code = f"POE:{r['id'].upper()}:{record.code_for(r['id'], block(50)['hash'])}"
    record.remember_code(r["id"], block(50))
    log(r, 20, milestone="m1", attached=[record.keep(*picture(6))])
    def wing(today): return next(t for t in record.board(ev["id"], today)["teams"][0]["milestones"] if t["key"] == "m1")
    assert wing(date(2026, 10, 30))["state"] == "started" and wing(date(2026, 11, 20))["state"] == "partial" and wing(date(2026, 11, 20))["lacks"] == ["live"]
    log(r, 50, milestone="m1", attached=[record.keep(*picture(7, code))])
    assert wing(date(2026, 11, 20))["state"] == "met"
    assert record.board(ev["id"], date(2026, 11, 20))["teams"][0]["milestones"][1]["state"] == "missing"


def test_rulebook_text_names_every_milestone(store):
    text = record.rule_text(store[0])
    assert all(m["title"] in text for m in PLAN) and "AIAA" not in text and "SAE" not in text


def test_numbers_are_written_the_same_way_in_python_and_in_a_browser():
    assert json.dumps(record.plain({"a": 54.0, "b": [1.23456789, True], "c": None})) == '{"a": 54, "b": [1.2346, true], "c": null}'


@pytest.mark.parametrize("text,unit,number", [("We made 14 test flights", "flight", 14), ("We logged 9 tests", "test", 9), ("We went through 4 revisions of the wing", "revision", 4)])
def test_counts_in_a_record_are_read_by_code(text, unit, number):
    m = claims.LOGGED.search(text)
    assert m and m.group(0).rstrip("s").endswith(unit) and str(number) in m.group(0)


def test_a_plan_is_not_the_deed():
    e = lambda kind, text: {"entry": {"kind": kind, "text": text, "files": [], "n": 1, "who": []}, "message": text, "id": "E1"}
    assert not rules.happened(e("decision", "First flight moved to January."), "Our first flight was in December")
    assert rules.happened(e("test", "First flight, 40 seconds."), "Our first flight was in December")


def ctx_of(r):
    led, ctx = agent.intake("", None, lambda e: None, r["id"])
    return led, ctx


def test_the_agent_can_search_and_read_a_record(store):
    _, r = store
    log(r, 1, "Built the left wing from balsa.")
    log(r, 2, "Motor test at full power, peak 41 A.", kind="test", by="Ben")
    led, ctx = ctx_of(r)
    box = tools.Toolbox(led, ctx, {"kind": "built", "quote": "We built the wing", "start": None, "end": None, "number": None, "unit": None})
    assert {"search_record", "read_entry"} <= {t["function"]["name"] for t in tools.openai_tools(ctx)}
    hit = box.call("search_record", {"query": "wing"})
    assert "left wing" in hit and "Ana" not in hit                      # names stay on this machine
    assert "41 A" in box.call("read_entry", {"id": "E2"})


def test_members_without_an_address_are_hidden_once():
    red = agent.Redactor({"Author A": ("Ana Ruiz", ""), "Author B": ("Ben", "")})
    assert red.hide("Ana glued the rib. The banana is Ana Ruiz's.") == "Author A glued the rib. The banana is Author A's."


def test_praise_is_not_a_finding():
    assert checker.PRAISE.search("The wing was tested successfully") and not checker.PRAISE.search("The team logged 4 tests")


@pytest.mark.parametrize("bad", ["", "Prove that you really built this wing.", "Is this photo fake? Send another one."])
def test_spot_checks_are_worded_without_blame(bad):
    assert checker.check_request(bad, "Built the wing.")


def test_the_api_keeps_other_people_out(store, monkeypatch):
    ev, r = store
    log(r, 1, attached=[record.keep(*picture(8))])
    home = TestClient(server.app)
    assert home.get(f"/api/records/{r['id']}").json()["may"] == {"view": True, "write": True, "organise": True}
    monkeypatch.setattr(records_api, "PUBLIC", True)
    full = record.load(r["id"])
    sha = full["entries"][0]["body"]["files"][0]["sha256"]
    for path in (f"/api/records/{r['id']}", f"/api/records/{r['id']}/export", f"/api/records/{r['id']}/files/{sha}", f"/api/events/{ev['id']}"):
        assert home.get(path).status_code == 404, path
    see, write, run = ({"X-PoE-Key": k} for k in (full["view"], full["key"], ev["key"]))
    assert home.get(f"/api/records/{r['id']}", headers=see).json()["may"] == {"view": True, "write": False, "organise": False}
    assert "view_key" not in home.get(f"/api/records/{r['id']}", headers=see).json()
    new = {"kind": "build", "text": "One more rib.", "by": "Ana"}
    assert home.post(f"/api/records/{r['id']}/entries", data=new, headers=see).status_code == 403
    assert home.post(f"/api/records/{r['id']}/entries", data=new, headers=write).status_code == 200
    ask = {"text": "Please photograph the joiner.", "due": (datetime.now(UTC) + timedelta(days=3)).date().isoformat()}
    assert home.post(f"/api/records/{r['id']}/requests", json=ask, headers=write).status_code == 403     # a team cannot play its own organiser
    assert home.post(f"/api/records/{r['id']}/requests", json=ask, headers=run).status_code == 200
    assert home.get("/api/records").json()["records"] == []


def test_an_uploaded_page_is_never_shown_as_a_page(store):
    _, r = store
    e = log(r, 1, attached=[record.keep(io.BytesIO(b"<script>alert(1)</script>"), "notes.html")])
    got = TestClient(server.app).get(f"/api/records/{r['id']}/files/{e['body']['files'][0]['sha256']}")
    assert got.headers["content-type"] == "application/octet-stream" and got.headers["content-disposition"].startswith("attachment") and "sandbox" in got.headers["content-security-policy"]


def test_bad_requests_get_a_plain_answer(store):
    _, r = store
    c = TestClient(server.app)
    assert c.post("/api/records", json={"name": "", "members": []}).status_code == 400
    assert c.post("/api/events", json={"name": "X", "milestones": [{"title": "a", "due": "soon"}]}).status_code == 400
    assert c.post(f"/api/records/{r['id']}/entries", data={"kind": "confirm", "text": "Looks good.", "by": "Ana"}).status_code == 400
    assert c.post("/api/import", content=b"{}").status_code == 400 and c.post("/api/import", content=b"not json").status_code == 400
    assert c.get("/api/records/nothing").status_code == 404


# ---------- a public host ----------

@pytest.fixture
def public(store, monkeypatch, tmp_path):
    monkeypatch.setattr(records_api, "PUBLIC", True)
    monkeypatch.setattr(server.memory, "DB", tmp_path / "m.db")
    monkeypatch.setattr(server, "_background", lambda a, work: None)
    return TestClient(server.app), *store


@pytest.mark.parametrize("source", ["C:/work/github.com/../private_repo", "/srv/github.com/owner/repo/..", "../private", "file:///c/private", "https://evil.example/github.com/a/b", "https://github.com/../x"])
def test_no_folder_of_the_host_can_be_named_as_a_repository(public, source):
    web, *_ = public
    r = web.post("/api/audits", data={"source": source, "statement": "We wrote a parser in August."})
    assert r.status_code == 400 and "github.com/owner/name" in r.json()["detail"]


def test_a_public_repository_is_still_accepted(public):
    web, *_ = public
    aid = web.post("/api/audits", data={"source": "owner/name", "statement": "We wrote a parser in August."}).json()["id"]
    assert server.AUDITS[aid]["source"] == "https://github.com/owner/name"


def test_a_web_page_with_its_own_host_name_cannot_read_local_folders(store):
    web = TestClient(server.app, base_url="http://evil.example")
    assert web.post("/api/audits", data={"source": str(Path(__file__).parent.parent), "statement": "We wrote a parser in August."}).status_code == 400


def test_a_team_cannot_clear_its_own_warning_signs(public):
    web, ev, r = public
    log(r, 1)
    sign = lambda name, hard: {"kind": "signal", "data": {"signal": name, "hard": hard}}
    led = type("L", (), {"kind": lambda self, k: [sign("late", False), sign("ai_label", True)]})()
    server.AUDITS["pub"] = {"record": r["id"], "prepared": (led, {"root": "root-1"})}
    say = lambda signal, **h: web.post("/api/audits/pub/explain", json={"signal": signal, "note": "All fine."}, headers=h)
    assert say("late").json()["remembered"] is False and not server.memory.notes("root-1")
    assert say("late", **{"X-PoE-Key": record.load(r["id"])["key"]}).json()["remembered"] is False
    assert say("ai_label", **{"X-PoE-Key": ev["key"]}).status_code == 400
    assert say("late", **{"X-PoE-Key": ev["key"]}).json()["remembered"] is True and server.memory.notes("root-1")[0]["note"] == "All fine."


def test_an_earlier_report_is_a_witness_without_giving_its_address(store, monkeypatch):
    _, r = store
    log(r, 1)
    head = record.load(r["id"])["entries"][-1]["hash"]
    monkeypatch.setattr(agent.memory, "seen", lambda root: [{"head": head, "at": "2026-12-01T10:00:00Z", "audit": "c653adfd7bf1"}])
    led, _ = ctx_of(r)
    assert any("earlier PoE audit" in i["summary"] for i in led.items) and "c653adfd7bf1" not in json.dumps(led.items, default=str)


def test_teams_join_by_invitation_and_see_nothing_else(public):
    web, ev, r = public
    card = web.get(f"/api/events/{ev['id']}/invitation").json()
    assert card["name"] == "Test event" and ev["key"] not in json.dumps(card) and "Team A" not in json.dumps(card)
    assert web.post("/api/records", json={"name": "Osprey", "team": "Team B", "members": ["Cleo"], "event": ev["id"]}).status_code == 200
    demo = record.new_event("Sample", "Nobody", PLAN, eid="demo", sample=True, now=D0)
    assert web.post("/api/records", json={"name": "Rude", "team": "Rude", "members": ["X"], "event": demo["id"]}).status_code == 403
    keys = web.get(f"/api/records/{r['id']}", headers={"X-PoE-Key": record.load(r["id"])["key"]}).json()["keys"]
    assert "keys" not in web.get(f"/api/records/{r['id']}", headers={"X-PoE-Key": keys["read"]}).json()


@pytest.mark.parametrize("value,want", [("1", True), ("true", True), ("YES", True), ("", False), ("0", False), ("maybe", None)])
def test_the_public_switch_is_never_misread(monkeypatch, value, want):
    from witnessmark import config
    monkeypatch.setenv("WM_PUBLIC", value)
    if want is None:
        with pytest.raises(SystemExit):
            config._switch("WM_PUBLIC")
    else:
        assert config._switch("WM_PUBLIC") is want


# ---------- files as real tools write them ----------

def readings(head, step, n=40, sep=","):
    return sep.join(head) + "\n" + "\n".join(sep.join([step(i), f"{10 + i * 0.5:.1f}"]) for i in range(n)) + "\n"


def test_logs_with_plain_seconds_semicolons_and_long_clocks():
    plain = files.telemetry(readings(["Time (s)", "Current"], lambda i: str(i * 0.5)))
    assert plain["samples"] == 40 and plain["taken"] is None and plain["peaks"]["Current"] == 29.5
    euro = files.telemetry(readings(["Zeit time", "Strom"], lambda i: f"{i},5", sep=";").replace(".", ","))
    assert euro["samples"] == 40 and euro["peaks"]["Strom"] == 29.5
    ns = files.telemetry(readings(["timestamp_ns", "Current"], lambda i: str(1765900000000000000 + i * 10 ** 9)))
    assert ns["taken"].startswith("2025-12-16") and ns["minutes"] == 1
    assert files.telemetry("time,current\n") is None


def test_an_empty_log_does_not_meet_a_milestone(store):
    ev, r = store
    log(r, 3, "Motor test.", kind="test", milestone="m2", attached=[record.keep(io.BytesIO(b""), "motor.csv")])
    assert record.board(ev["id"], date(2026, 9, 30))["teams"][0]["milestones"][1]["state"] == "started"
    log(r, 4, "Motor test again.", kind="test", milestone="m2", attached=[record.keep(io.BytesIO(readings(["time", "current"], str).encode()), "motor.csv")])
    assert record.board(ev["id"], date(2026, 9, 30))["teams"][0]["milestones"][1]["state"] == "met"


def test_huge_numbers_do_not_break_the_chain_in_a_browser():
    assert record.plain(1765900000000000000) == "1765900000000000000" and record.plain(1e300).startswith("1000") and record.plain(True) is True


def test_a_missing_model_is_explained(store, monkeypatch):
    _, r = store
    log(r, 1)

    class APIConnectionError(Exception):
        pass
    def down(*a, **k): raise APIConnectionError("Connection error.")
    monkeypatch.setattr(agent, "suggest_checks", down)
    got = TestClient(server.app).post(f"/api/records/{r['id']}/suggest", json={})
    assert got.status_code == 503 and "Ollama" in got.json()["detail"]


# ---------- what the forger tried ----------

def test_a_genuine_export_is_sound_and_a_poisoned_one_is_not(store):
    _, r = store
    log(r, 1)
    good = record.export(r["id"])
    assert record.sound(good) and record.verify(good)["ok"]

    def broken(change):
        b = json.loads(json.dumps(good))
        change(b["entries"][0]["body"], b)
        return record.sound(b)
    shot = {"name": "a.jpg", "sha256": "a" * 64, "bytes": 9, "type": "photo", "says": {}}
    assert broken(lambda e, b: e["files"].append(shot))
    for change in (lambda e, b: e.update(answers='1"></a><img src=x onerror=alert(1)>'), lambda e, b: e["files"].append({**shot, "sha256": "..\\signing_key.pem"}), lambda e, b: e.pop("kind"),
                   lambda e, b: e["files"].append({**shot, "says": {"points": "<b>"}}), lambda e, b: e["files"].append({**shot, "says": {"live": {"code": "AAAAAA", "after": "2026-11-21T11:51:00Z"}}}),
                   lambda e, b: e["files"].append({**shot, "says": {"x": [[[]]]}})):
        assert not broken(change)


def test_the_sample_note_and_the_members_are_signed(store):
    _, r = store
    log(r, 1)
    for change in ({"sample": True}, {"members": ["Somebody Else"]}, {"repo": "https://github.com/a/b"}):
        assert not record.verify({**record.export(r["id"]), **change})["ok"]


def test_old_typed_or_empty_files_do_not_back_anything():
    at = {"at": "2026-12-10T10:00:00Z"}
    live = lambda **k: {"type": "photo", "name": "a.jpg", "bytes": 9, "says": {"live": {"code": "AAAAAA", "hash": "b" * 64, "height": 1, "after": "2026-12-10T08:00:00Z", "read_by": "machine", **k}}}
    assert record.shows_live(at, live())
    assert not record.shows_live(at, live(after="2026-11-01T08:00:00Z")) and not record.shows_live(at, live(read_by="person"))
    f = lambda kind, name, n, **says: {"type": kind, "name": name, "bytes": n, "says": says}
    assert not any(map(record.solid, (f("cad", "w.step", 1), f("log", "x.csv", 2001), f("photo", "a.png", 1, unread="X"), f("video", "v.mp4", 0))))
    assert record.solid(f("cad", "w.step", 900, points=300)) and record.solid(f("log", "x.csv", 900, samples=40))


def test_a_question_cannot_be_answered_before_it_is_asked(store):
    _, r = store
    record.append(r["id"], "build", "Cut the ribs.", "Asha", answers=2, now=D0, block=None or {"height": 1, "hash": "c" * 64, "mined": "2026-09-01T00:00:00Z"}, anchor=False)
    assert record.load(r["id"])["entries"][0]["body"]["answers"] is None


def test_a_camera_without_a_clock_keeps_its_other_facts(tmp_path):
    from PIL import Image
    exif = Image.Exif()
    exif[0x0132], exif[0x0110] = "0000:00:00 00:00:00", "Canon X"
    Image.new("RGB", (64, 64), "white").save(tmp_path / "a.jpg", exif=exif)
    says = files.inspect(tmp_path / "a.jpg", "a.jpg")
    assert "unread" not in says and "taken" not in says and says["camera"] == "Canon X"

"""How people write: months without a year, evenings, things they counted, values with other units.
Every case here comes from a blind test that went wrong."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from witnessmark import agent, checker, claims, rules  # noqa: E402
from test_records import D0, log, store  # noqa: E402,F401

SEASON = (date(2026, 9, 14), date(2026, 12, 12))


def read(text, span=SEASON):
    return claims.refine([{"quote": text}], log="record", span=span)


@pytest.mark.parametrize("text,want", [
    ("We built it in October", ("2026-10-01", "2026-10-31")), ("From July to December we worked on a bridge", ("2026-07-01", "2026-12-31")), ("Between October and early January we flew it", ("2026-10-01", "2027-01-31")),
    ("The test was on 7 December", ("2026-12-07", "2026-12-07")), ("The test was on December 7th", ("2026-12-07", "2026-12-07")), ("We had it flying by the end of October", ("2026-09-14", "2026-10-31")),
    ("We started in late September 2025", ("2025-09-01", "2025-09-30")), ("You may march in and see it", None), ("It may hold 5 kg", None), ("We cut 12 ribs", None)])
def test_a_month_without_a_year_is_the_one_of_this_project(text, want):
    assert claims.period(text, SEASON) == want


def test_a_season_over_new_year():
    assert claims.period("From November to February we tested it", (date(2025, 11, 3), date(2026, 2, 20))) == ("2025-11-01", "2026-02-28")
    assert claims.period("It flew in January", (date(2025, 11, 3), date(2026, 2, 20))) == ("2026-01-01", "2026-01-31")
    assert claims.period("It flew in January") is None


@pytest.mark.parametrize("text,kind,field,value", [
    ("The second truss took us two evenings", "duration", "days", 2), ("We crushed twelve bamboo samples in a press", "count", "number", 12), ("I also did most of the strength calculations", "share", "part", "strength calculations"),
    ("Last winter I made 14 carbon ribs", "count", "things", "carbon ribs")])
def test_how_much_and_how_long(text, kind, field, value):
    assert next(c for c in read(text) if c["kind"] == kind)[field] == value


@pytest.mark.parametrize("text", ["Our first two flights went well", "The hand weighs 386 grams", "We worked on it for three weeks", "All three trackers stayed online", "Our two ribs broke"])
def test_not_every_number_is_a_count(text):
    assert not [c for c in read(text) if c.get("things")]


@pytest.mark.parametrize("text,want", [
    ("The joints went to 9.9, 10.7 and 11.2 kN", [(9.9, "kN"), (10.7, "kN"), (11.2, "kN")]), ("138 mA average down to 22 on the bench", [(138, "mA"), (22, "mA")]), ("It was four minutes off", [(4, "min")]),
    ("Drew 61 A at 22.1 V", [(61, "A"), (22.1, "V")]), ("It weighs 386 grams", [(386, "g")]), ("We made 4 ribs in 2026", []), ("Bus 2 was late", [])])
def test_values_are_read_with_their_units(text, want):
    assert claims.measures(text) == want


@pytest.mark.parametrize("quote,value,unit,v,u,fits", [("held more than 9 kN", 9, "kN", 9.9, "kN", True), ("held more than 9 kN", 9, "kN", 4.6, "kN", False), ("held 9 kN", 9, "kN", 9.9, "kN", False), ("it holds 9.9 kN", 9.9, "kN", 9900, "N", True),
                                                        ("under 400 g", 400, "g", 386, "g", True), ("under 400 g", 400, "g", 0.45, "kg", False)])
def test_a_value_is_compared_as_the_sentence_means_it(quote, value, unit, v, u, fits):
    assert rules._fits(quote, value, unit, v, u) == fits


def test_code_settles_counts_parts_and_months(store):  # noqa: F811
    _, r = store
    log(r, 1, "Crushed 6 bamboo pieces in the lab press.", kind="test")
    log(r, 20, "Whiffletree drawn, 3 little levers.", kind="design", by="Ben")
    log(r, 30, "Strength calculations for the truss in my spreadsheet.", kind="design", by="Ben")
    log(r, 40, "Second truss done. Much faster this time, 2 evenings.")
    _, ctx = agent.intake("", None, lambda e: None, r["id"])
    ana = next(k for k, v in ctx["people"].items() if v[0] == "Ana")
    ctx["candidate"] = ana

    def say(text, who="team"):
        c = next(c for c in read(text) if c["kind"] in rules.DECIDABLE)
        return rules.decide({**c, "who": who}, ctx)
    assert say("We crushed six bamboo samples in the press")["verdict"] == "consistent"
    more = say("We crushed twelve bamboo samples in the press")
    assert more["verdict"] == "not_found" and "6 bamboo pieces" in more["reason"]
    assert say("The second truss took us two evenings")["verdict"] == "consistent"
    assert say("I did most of the strength calculations", "me")["verdict"] == "not_found"
    assert say("We finished the second truss in October")["verdict"] in ("consistent", "proven")
    assert rules.others_part("I also designed the levers that share the pull", ctx) == "levers"
    assert rules.others_part("I also built the second truss", ctx) is None


def test_the_cited_fact_must_hold_the_number(store):  # noqa: F811
    _, r = store
    log(r, 1, "Glued the ribs.")
    led, ctx = agent.intake("", None, lambda e: None, r["id"])
    claim = {"kind": "count", "quote": "We glued 14 ribs", "reads": "We glued 14 ribs", "who": "team", "number": 14}
    box = agent.tools.Toolbox(led, ctx, claim)
    box.call("search_record", {"query": "ribs"})
    assert any("14" in p for p in checker.check_finding({"verdict": "consistent", "explanation": "The ribs were glued.", "citations": ["F1"]}, claim, box))


def test_a_value_has_to_be_about_the_same_thing(store):  # noqa: F811
    _, r = store
    log(r, 1, "Pull test on one finger with the luggage scale. Cord snapped at 94 N.", kind="test")
    log(r, 2, "The 3 clamped joints went to 9.9, 10.7 and 11.2 kN.", kind="test")
    log(r, 3, "Cycle test, the motor pulled the cable. Stopped at 12400 cycles.", kind="test")
    _, ctx = agent.intake("", None, lambda e: None, r["id"])
    wrong = rules.unmeasured("The hand grips with a force of 94 N", ctx)
    assert wrong["verdict"] == "not_found" and "for something else" in wrong["reason"] and wrong["ids"] == ["E1"]
    assert rules.unmeasured("The cord of one finger broke at 94 N", ctx) is None
    assert rules.unmeasured("Every one of them held more than 9 kN", ctx, "After that I made three joints with hose clamps") is None
    assert "12400 cycles" in rules.unmeasured("It came through 20,000 cycles in the endurance test", ctx)["reason"]


def test_a_sentence_that_points_back_takes_the_one_before_it_along():
    text = "We made three joints with hose clamps. Every one of them held more than 9 kN. The deck is bamboo."
    got = {c["quote"]: c.get("before") for s in claims.sentences_of(text) for c in claims.refine([{"quote": s}], source=text, log="record", span=SEASON)}
    assert got["Every one of them held more than 9 kN"] == "We made three joints with hose clamps" and got["The deck is bamboo"] is None
    assert "joints" in agent.before({"before": "We made three joints"}) and agent.before({}) == ""


def test_both_readings_of_a_sentence_with_a_month():
    assert [c["kind"] for c in read("In October I built our first tracker on a breadboard")] == ["date", "built"]
    assert [c["kind"] for c in read("We finished the wing in October")] == ["date"]
    assert [c["kind"] for c in read("In December we loaded the truss with 320 kg")] == ["date", "built"]


def test_the_speaker_may_be_named_and_an_unknown_one_is_refused(store, monkeypatch):  # noqa: F811
    _, r = store
    log(r, 1, "Glued the ribs.")
    monkeypatch.setattr(agent, "plan", lambda *a: ([], []))
    prepared = agent.intake("", None, lambda e: None, r["id"])
    key = next(iter(prepared[1]["people"]))
    for name in ("Ana", " ana ", key):
        assert agent.audit("", "I glued the ribs.", name, prepared=prepared)["ctx"]["candidate"] == key
    with pytest.raises(ValueError, match="Ana"):
        agent.audit("", "I glued the ribs.", "Zoe", prepared=prepared)


def test_every_one_means_all_of_them(store):  # noqa: F811
    _, r = store
    log(r, 1, "The 3 clamped joints went to 8.1, 10.7 and 11.2 kN.", kind="test")
    _, ctx = agent.intake("", None, lambda e: None, r["id"])
    assert rules.unmeasured("Every joint held more than 9 kN", ctx)["verdict"] == "not_found"
    assert rules.unmeasured("One joint held more than 9 kN", ctx) is None
    assert claims.names_in("It held 9 kN and drew 22 mA with the ESP32") == ["ESP32"]


def test_a_label_or_a_target_is_not_a_result(store):  # noqa: F811
    _, r = store
    log(r, 1, "Measured the solar panels in full sun at noon. 212 W from four panels, against 240 W on the label.", kind="test")
    log(r, 2, "Target 4 m long and 45 kg without the driver.", kind="decision")
    log(r, 3, "Hull lines drawn. Each hull is 3.9 m long and 0.32 m wide.", kind="design")
    _, ctx = agent.intake("", None, lambda e: None, r["id"])
    bad = rules.unmeasured("The panels gave 240 W in full sun", ctx)
    assert bad["verdict"] == "not_found" and "not as a value that was reached" in bad["reason"]
    assert rules.unmeasured("The panels gave 212 W in full sun", ctx) is None
    assert rules.unmeasured("Each hull is 3.9 m long", ctx) is None
    assert rules.unmeasured("Our target was 45 kg without the driver", ctx) is None
    assert rules.unmeasured("The boat weighs 45 kg without the driver", ctx)["verdict"] == "not_found"
    assert claims.achieved("The mount pushed against 50 N and held.") == [(50.0, "N")]


def test_a_price_is_not_a_number_of_things():
    c = {"quote": "We designed a turbidity sensor that costs under 20 dollars", "kind": "built"}
    assert claims.refine([c], c["quote"], "Clearwater")[0]["kind"] == "built"


def parsed(text, project="Kestrel"):
    return {c["kind"]: c for c in claims.complete(text, [], project, (date(2026, 8, 20), date(2026, 12, 12)))[0]}


def test_numbers_that_belong_to_something_else():
    assert set(parsed("The battery lasts 45 minutes in flight")) == {"built"}
    assert set(parsed("The pump delivers 2.4 litres per minute")) == {"built"}
    assert set(parsed("The second version is 30 percent lighter than the first")) == {"built"}
    assert set(parsed("Half of the parts were printed on our own printer")) == {"built"}
    assert "duration" not in parsed("We finished a week before the deadline")
    assert "duration" not in parsed("We made the change three days after the crash")
    assert parsed("We tuned it over two weekends")["duration"]["days"] == 4
    assert parsed("We flew it 14 times in total")["count"]["unit"] == "flights"


def test_by_a_date_sets_no_beginning():
    c = parsed("Our car was ready by 5 November")["date"]
    assert (c["start"], c["end"]) == (None, "2026-11-05")
    assert parsed("Our first flight was on 5 November")["date"]["start"] == "2026-11-05"


def ctx_of(r, who=None):
    _, ctx = agent.intake("", None, lambda e: None, r["id"])
    ctx["candidate"] = next((k for k, v in ctx["people"].items() if v[0] == who), None)
    return ctx


def judged(text, ctx, kind):
    c = parsed(text)[kind]
    return rules.decide(c, ctx)


def test_what_was_not_logged_accuses_nobody(store):  # noqa: F811
    _, r = store
    for d, t in ((1, "Cut the ribs."), (5, "Sanded the ribs."), (9, "Covered the wing.")):
        log(r, d, t)
    ctx = ctx_of(r)
    for text in ("We started in August", "We finished in October", "Our aircraft was ready by 2 September", "We worked on it for a year"):
        for kind, c in parsed(text).items():
            got = rules.decide(c, ctx)
            assert got["verdict"] in ("not_found", "consistent", "proven"), (text, got)


def test_alone_is_about_the_part_and_never_accuses(store):  # noqa: F811
    _, r = store
    log(r, 1, "Cut the ribs.", who=["Ana"])
    log(r, 2, "Machined the gearbox housing.", who=["Ana"])
    log(r, 3, "Wired the board.", who=["Ana", "Ben"])
    for n in range(4, 9):
        log(r, n, "Covered the wing.", who=["Ben"])
    ctx = ctx_of(r, "Ana")
    assert judged("I built the gearbox on my own", ctx, "share")["verdict"] == "consistent"
    assert judged("Nobody else worked on the gearbox", ctx, "share")["verdict"] == "consistent"
    shared = judged("I wired the board by myself", ctx, "share")
    assert shared["verdict"] == "not_found" and "somebody else" in shared["reason"]
    assert judged("I covered the wing alone", ctx, "share")["verdict"] == "not_found"


def test_what_was_not_done_cannot_be_shown():
    c = parsed("I did not work on the software")["external"]
    assert rules.decide(c, {"commits": [], "candidate": None, "record": {"name": "Kestrel"}})["verdict"] == "out_of_scope"
    assert set(parsed("The strap did not slip in any test")) == {"built"}


def test_a_percentage_is_only_a_share_when_it_is_about_the_work():
    kinds = lambda text: {c["kind"] for c in claims.refine([{"quote": text}])}
    assert kinds("I did 70% of the backend") == kinds("I wrote 80% of the code") == kinds("I wrote the parser by myself") == {"share"}
    assert set(parsed("I soldered the board by myself in October")) == {"share", "date"}
    assert "share" not in kinds("We reduced memory use by 30 percent") | kinds("The app is 30% faster now")


def test_wordings_from_the_last_blind_test():
    say = lambda text: claims.complete(text, [], "Kestrel", (date(2026, 8, 20), date(2026, 12, 12)))[0]
    assert "share" not in parsed("The campus generator now runs on our fuel alone")
    assert "duration" in parsed("The first one alone cost me seven hours") and "share" not in parsed("The first one alone cost me seven hours")
    assert set(parsed("I built the gearbox alone in October")) == {"share", "date"}
    assert set(parsed("The college has promised us 50,000 rupees for a second plant")) == {"external"}
    assert set(parsed("I study engineering at a college in Pune")) == {"personal"}
    assert set(parsed("A journal has accepted our paper")) == {"external"}
    assert len(say("After my first tail boom cracked at the weld, Author C and I made a stronger one")) == 1
    assert [(c["who"], c["kind"]) for c in say("The steel drum was cut and welded by me")] == [("me", "built")]
    then = say("I put the horn together in October. The amplifier was already in place at that time.")[-1]
    assert (then["kind"], then["start"], then["end"]) == ("date", None, "2026-10-31")

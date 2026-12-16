"""Verdicts that code can decide, decided by code.

The model reads language and code. Dates, durations, counts and shares are settled here, and the
sentence the reader sees is the one written here, so the model has no chance to get a number wrong.

proven       an outside party confirms it
consistent   the record agrees, but the record is the claimant's own word
contradicted the record or an outside party rules it out
not_found    the evidence should show it and does not
out_of_scope this evidence cannot speak to it
"""
import re
from datetime import datetime, timedelta

from . import brackets
from .forensics import authorship
from .ledger import UTC, day

VERDICTS = ["proven", "consistent", "contradicted", "not_found", "out_of_scope"]
DECIDABLE = ("duration", "date", "count", "share")
DAY = timedelta(days=1)
BEGAN = re.compile(r"\b(began|begun|started|starts?|starting|begins?|since|kicked off|dates? (?:back|from)|(?:first|initial|earliest) (?:commit|release|version|line|prototype)|born|founded)\b", re.I)
ENDED = re.compile(r"\b(finished|completed|ended|ends?|wrapped up|(?:last|latest|final) (?:commit|release|version))\b", re.I)


def scope(claim: dict, ctx: dict) -> list:
    cand = ctx.get("candidate")
    own = claim.get("who") == "me" and cand
    cs = [c for c in ctx["commits"] if not own or c["author"] == cand]
    if claim.get("feature"):        # "I added login in March" is about the login commits, not the project
        from .collect import topic_commits
        hits = topic_commits(ctx, claim.get("topic") or "")
        cs = [c for c in cs if c["sha"] in hits]
    return cs


def decide(claim: dict, ctx: dict) -> dict | None:
    """-> {verdict, reason} or None when the claim needs reading, not arithmetic. `working` is a count that
    no tool reports, so that the reader finds every number of the reason among the sources."""
    kind, cs = claim["kind"], scope(claim, ctx)
    if kind in ("external", "personal"):
        return {"verdict": "out_of_scope", "reason": "Build records cannot show this. Ask for the organiser's or issuer's own record."
                if kind == "external" else "Personal attributes are never assessed."}
    if kind not in DECIDABLE:
        return None
    if not cs:
        return {"verdict": "not_found", "reason": "No commits matching this claim were found in this repository."}
    if ctx.get("unread"):
        return {"verdict": "not_found", "reason": f"This history is longer than the {len(ctx['commits'])} newest commits that were read, so this claim was not checked."}
    bad = [c for c in cs if c["impossible"]]
    sp = brackets.span(cs)
    # "Began in May" speaks only about the first commit, "finished in May" only about the last.
    edge = None if kind != "date" else sp["first"] if BEGAN.search(claim["quote"]) else sp["last"] if ENDED.search(claim["quote"]) else None
    if kind in ("duration", "date") and (edge["impossible"] if edge else bad):
        return {"verdict": "contradicted", "reason":
                f"{len(bad)} of the {len(cs)} commits involved carry dates that outside evidence rules out, so the stated timeline cannot be right."}

    if kind == "duration":
        want = claim.get("days")
        if not want:
            return None
        slack = max(1.0, want * 0.25)
        got, lo, hi = sp["claimed_days"], sp["min_days"], sp["max_days"]
        rec = f"The record runs {_d(got)}, from {day(sp['first']['time'])} to {day(sp['last']['time'])}"
        if lo > want + slack:
            return {"verdict": "contradicted", "reason": f"{rec}. Outside evidence shows at least {_d(lo)}, more than the {_d(want)} claimed.",
                    "working": f"The outside limits on the first and the last commit are at least {_d(lo)} apart", "ids": [sp["first"]["id"], sp["last"]["id"]]}
        if got > want + slack or (want >= 4 and got < want * 0.5):
            return {"verdict": "contradicted", "reason": f"{rec}. That does not match the {_d(want)} claimed."}
        if hi is not None and hi <= want + slack:
            return {"verdict": "proven", "reason": f"{rec}. Outside evidence confirms it took no more than {_d(hi)}.",
                    "working": f"The outside limits on the first and the last commit are at most {_d(hi)} apart", "ids": [sp["first"]["id"], sp["last"]["id"]]}
        return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but no outside party confirms both ends."}

    if kind == "date":
        lo, hi = _date(claim.get("start")), _date(claim.get("end"))
        if not lo and not hi:
            return None
        lo, hi = lo or datetime.min.replace(tzinfo=UTC), (hi or datetime.max.replace(tzinfo=UTC) - 2 * DAY) + DAY
        pad = DAY
        a, b = sp["first"], sp["last"]
        if edge:
            word = "first" if edge is a else "last"
            rec = f"The {word} commit is dated {day(edge['time'])}"
            if not lo - pad <= edge["time"] <= hi + pad:
                return {"verdict": "contradicted", "reason": f"{rec}, outside the stated period."}
            nb, na = edge["not_before"], edge["not_after"]
            if nb and na and nb[0] >= lo - pad * 3 and na[0] <= hi + pad * 3:
                return {"verdict": "proven", "reason": f"{rec}. Outside evidence confirms it."}
            return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but no outside party confirms it."}
        rec = f"The record runs from {day(a['time'])} to {day(b['time'])}"
        if a["time"] < lo - pad or b["time"] > hi + pad:
            inside = [c for c in cs if lo - pad <= c["time"] <= hi + pad]
            if not inside:
                return {"verdict": "contradicted", "reason": f"{rec}. No commit falls inside the stated period."}
            if len(inside) < 0.8 * len(cs):
                return {"verdict": "contradicted", "reason": f"{rec}. Only {len(inside)} of {len(cs)} commits fall inside the stated period.",
                        "working": f"{len(inside)} of {len(cs)} commits are dated from {day(lo)} to {day(hi - DAY)}", "ids": [c["id"] for c in (inside or cs)[:3]]}
        if a["not_before"] and b["not_after"] and a["not_before"][0] >= lo - pad * 3 and b["not_after"][0] <= hi + pad * 3:
            return {"verdict": "proven", "reason": f"{rec}. Outside evidence confirms both ends of that period."}
        return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but no outside party confirms both ends."}

    seen = [c for c in cs if c["not_after"]]
    witnessed = len(seen) >= 0.8 * len(cs) and not bad
    if kind == "count":
        want, unit = claim.get("number"), claim.get("unit")
        if not want or unit not in ("commits", "lines", "people", "days"):
            return None
        got = {"commits": len(cs), "lines": sum(c["code"] for c in cs), "people": len({c["author"] for c in ctx["commits"]}),
               "days": len({c["time"].date() for c in cs})}[unit]
        label = {"commits": "commits", "lines": "lines of code added", "people": "people who committed", "days": "days with commits"}[unit]
        rec = f"The record shows {got} {label}"
        who = sorted({c["author"] for c in ctx["commits"]}, key=lambda a: (len(a), a))
        shown = {"people": {"working": f"{got} different people committed: {', '.join(who[:8])}{' and others' if len(who) > 8 else ''}", "ids": [cs[0]["id"], cs[-1]["id"]]},
                 "lines": {"working": f"{got} lines of source code were added in {len(cs)} commits", "ids": [cs[0]["id"], cs[-1]["id"]]}}.get(unit, {})
        ok = got >= want * 0.9 if claim.get("at_least") else want * 0.8 <= got <= want * 1.25
        if unit == "people":
            if got < want:      # people can contribute without committing, so a shortfall accuses nobody
                return {"verdict": "not_found", "reason": f"{rec}, against {_n(want)} claimed. Others may have contributed without committing.", **shown}
            ok = got >= want if claim.get("at_least") else got == want
        if not ok:
            return {"verdict": "contradicted", "reason": f"{rec}, against {_n(want)} claimed.", **shown}
        note = f" {len(bad)} of these commits carry impossible dates, so ask when they were really made." if bad else ""
        return {"verdict": "proven" if witnessed else "consistent", "reason": rec + (
            ", and an outside party has seen them." if witnessed else ", but only the claimant's own record says so.") + note, **shown}

    if kind == "share":
        want = claim.get("number")
        if not ctx.get("candidate"):
            return {"verdict": "not_found", "reason": "This claim is about one person. Choose which author the candidate is, then check again."}
        by = authorship(ctx["commits"])
        n, l = by.get(ctx["candidate"], (0, 0))
        N, T = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
        pc, pl = round(100 * n / N), round(100 * l / T) if T else 0
        rec = f"The candidate made {n} of {N} commits ({pc}%) and {l} of {T} lines of code ({pl}%)"
        want = want or (100 if claim.get("solo") else 50)
        got = {"commits": pc, "lines": pl}.get(claim.get("unit")) or max(pc, pl)
        if got < want - 10:
            return {"verdict": "contradicted", "reason": f"{rec}, against about {_n(want)}% claimed."}
        return {"verdict": "consistent", "reason": f"{rec}. Author names in git are typed by the author, so this is not outside proof."}
    return None


def _d(x: float) -> str:
    if x < 2:
        h = round(x * 24)
        return f"{h} hour{'s' if h != 1 else ''}"
    return f"{round(x)} days"


def _n(x) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def _date(s):
    try:
        return datetime.fromisoformat(s).replace(tzinfo=UTC) if s else None
    except ValueError:
        return None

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
from .forensics import authorship, things
from .ledger import UTC, day

VERDICTS = ["proven", "consistent", "contradicted", "not_found", "out_of_scope"]
DECIDABLE = ("duration", "date", "count", "share")
DAY = timedelta(days=1)
BEGAN = re.compile(r"\b(began|begun|started|starts?|starting|begins?|since|kicked off|dates? (?:back|from)|(?:first|initial|earliest) (?:commit|release|version|line|prototype)|born|founded)\b", re.I)
ENDED = re.compile(r"\b(finished|completed|ended|ends?|ready|wrapped up|(?:last|latest|final) (?:commit|release|version))\b", re.I)


def did(c: dict, person: str) -> bool:
    """Did this person do this step? An entry of a build record may name several people."""
    return person in (c.get("who") or [c["author"]])


def steps(ctx: dict) -> list:
    """Everything the team did. Entries the organiser added are not the team's work."""
    return [c for c in ctx["commits"] if not c.get("organiser")]


def scope(claim: dict, ctx: dict) -> list:
    cand = ctx.get("candidate")
    own = claim.get("who") == "me" and cand
    cs = [c for c in steps(ctx) if not own or did(c, cand)]
    if claim.get("feature"):        # "I added login in March" is about the login commits, not the project
        from .collect import topic_commits
        hits = topic_commits(ctx, claim.get("topic") or "")
        all_ = cs
        cs = [c for c in cs if (about(c, claim["quote"], ctx["record"]["name"]) if c.get("entry") else c["sha"] in hits)]
        if not cs and claim["kind"] == "date" and ctx.get("record"):        # no entry has every word, so take the closest ones
            cs = closest(all_, f"{claim['quote']} {claim.get('before') or ''}", ctx["record"]["name"])
            claim["loose"] = bool(cs)
    return cs


def about(c: dict, quote: str, project: str = "") -> bool:
    """Does this entry speak about everything the sentence is about?"""
    from .tools import mentions
    words = subject_words(quote, project)
    return bool(words) and happened(c, quote) and all(mentions(c, w) for w in words)


def closest(cs: list, quote: str, project: str) -> list:
    """The entries that share the most words with a sentence, if they share at least half."""
    from .tools import mentions
    words = subject_words(quote, project)
    hits = [(sum(mentions(c, w) for w in words), c) for c in cs if c.get("entry") and happened(c, quote)]
    top = max((n for n, _ in hits), default=0)
    return [c for n, c in hits if n == top] if top and top >= len(words) / 2 else []


def others_part(quote: str, ctx: dict) -> str | None:
    """"I designed the levers", when only a teammate's entries speak of levers. -> the word, or None"""
    from .claims import VAGUE, VERB
    from .tools import mentions, stems
    cand = ctx.get("candidate")
    m = re.search(rf"\b{VERB}\s+(?:the|a|an|our|its|my|all|both|these|those)\s+((?:[\w-]+\s*)+)", quote, re.I)
    if not cand or not m:
        return None
    thing = re.split(r"\b(?:for|with|that|which|who|from|on|in|into|to|of|by|at|using|after|before|and|so|because|when|while|as|under|over)\b", m[1], maxsplit=1)[0].split()
    if not thing or thing[-1].lower() in VAGUE or not stems(thing[-1]):
        return None
    hits = [c for c in steps(ctx) if c.get("entry") and mentions(c, thing[-1].lower())]
    return thing[-1] if hits and not any(did(c, cand) for c in hits) else None


def subject_words(quote: str, project: str) -> list:
    """The boat itself is what the whole record is about, so no entry needs to name it."""
    from .claims import MADE, about_words
    names = set(re.findall(r"[a-z]+", project.lower()))
    rest = [w for w in about_words(quote) if w not in names]
    return [w for w in rest if w not in MADE] or rest


DECIDING = re.compile(r"\b(decid\w+|chose|chosen|choose|switch\w*|pick\w*|agreed|plan\w*|select\w*|went with|drop\w*|goal|target|start\w*|began|kick\w*|chang\w+|mov\w+|redesign\w*|want\w*)\b", re.I)


def happened(c: dict, quote: str) -> bool:
    """"First flight moved to January" is a plan. It does not show that anybody flew."""
    kind = c["entry"]["kind"]
    if FLEW.search(quote) and not DECIDING.search(quote):
        return kind in ("test", "setback")
    return kind != "decision" or bool(DECIDING.search(quote))


def nearest(quote: str, ctx: dict) -> dict | None:
    """The entry that shares the most words with a claim, for a reader who wants to look."""
    from .tools import mentions
    words = subject_words(quote, ctx["record"]["name"])
    n, c = max(((sum(mentions(c, w) for w in words), c) for c in steps(ctx) if c.get("entry")), key=lambda x: x[0], default=(0, None))
    return c if n else None


def said(c: dict, quote: str = "", most: int = 150) -> str:
    """The sentence of an entry that is closest to the claim, word for word."""
    from .tools import alike, found, stems
    parts = [p for p in re.split(r"(?<=[.!?])\s+", c["entry"]["text"]) if p]
    words = stems(alike(quote))
    best = max(parts, key=lambda p: len(found(words, alike(p)))).strip()
    return f"{c['id']} of {day(c['logged'])} says: \"{best[:most].rstrip('.')}{'...' if len(best) > most else '.'}\""


def decide(claim: dict, ctx: dict) -> dict | None:
    """-> {verdict, reason} or None when the claim needs reading, not arithmetic. `working` is a count that
    no tool reports, so that the reader finds every number of the reason among the sources."""
    kind, cs = claim["kind"], scope(claim, ctx)
    if kind in ("external", "personal"):
        if claim.get("undone"):
            return {"verdict": "out_of_scope", "reason": "Evidence shows what was done. It cannot show that something was not done."}
        return {"verdict": "out_of_scope", "reason": "Build records cannot show this. Ask for the organiser's or issuer's own record."
                if kind == "external" else "Personal attributes are never assessed."}
    if kind not in DECIDABLE:
        return None
    log = bool(ctx.get("record")) and all(c.get("entry") for c in cs)
    if not cs and not claim.get("alone"):
        return ({"verdict": "not_found", "reason": "No commits matching this claim were found in this repository." if not ctx.get("record") else "No entry of the build record says so."}
            | ({"reason": f"No entry of the build record says so. The closest one, {(q := said(near, claim['quote'])).replace(' says:', ', says:', 1)}", "working": q, "ids": [near["id"]]} if ctx.get("record") and (near := nearest(claim["quote"], ctx)) else {}))
    if log and kind == "count" and claim.get("unit") in ("commits", "lines"):
        return {"verdict": "not_found", "reason": "A build record holds no code. Add the repository to check this."}
    if ctx.get("record") and kind == "count" and (counted := _logged(claim, cs)):
        return counted
    if claim.get("things"):
        return _things(claim, cs)
    if claim.get("part"):
        return _part_share(claim, ctx)
    if claim.get("alone"):
        return _alone(claim, ctx)
    if log and kind == "duration" and claim.get("feature") and (told := _stated(claim, cs)):
        return told
    if log and kind == "date" and claim.get("feature"):
        return _entry_date(claim, cs)
    if ctx.get("unread"):
        return {"verdict": "not_found", "reason": f"This history is longer than the {len(ctx['commits'])} newest commits that were read, so this claim was not checked."}
    bad = [c for c in cs if c["impossible"]]
    sp = brackets.span(cs)
    # "Began in May" speaks only about the first commit, "finished in May" only about the last.
    edge = None if kind != "date" else sp["first"] if BEGAN.search(claim["quote"]) else sp["last"] if ENDED.search(claim["quote"]) or not claim.get("start") else None
    if kind in ("duration", "date") and (edge["impossible"] if edge else bad):
        return {"verdict": "contradicted", "reason":
                f"{len(bad)} of the {len(cs)} {things(cs)} involved carry dates that outside evidence rules out, so the stated timeline cannot be right."}

    if kind == "duration":
        want = claim.get("days")
        if not want:
            return None
        slack = max(1.0, want * 0.25)
        got, lo, hi = sp["claimed_days"], sp["min_days"], sp["max_days"]
        rec = f"The record runs {_d(got)}, from {day(sp['first']['time'])} to {day(sp['last']['time'])}"
        if claim.get("feature") and log and (got > want + slack or got < want * .5):     # entries about a part do not show when work on it stopped
            return {"verdict": "not_found", "reason": f"The entries about this run over {_d(got)}, from {day(sp['first']['time'])} to {day(sp['last']['time'])}. That does not settle how long it took."}
        if lo > want + slack:
            return {"verdict": "contradicted", "reason": f"{rec}. Outside evidence shows at least {_d(lo)}, more than the {_d(want)} claimed.",
                    "working": f"The outside limits on the first and the last {_one(cs)} are at least {_d(lo)} apart", "ids": [sp["first"]["id"], sp["last"]["id"]]}
        if log and got < want * 0.5:        # a record that covers less does not rule out more
            return {"verdict": "not_found", "reason": f"{rec}. Nothing shows the rest of the {_d(want)} claimed."}
        if got > want + slack or (want >= 4 and got < want * 0.5):
            return {"verdict": "contradicted", "reason": f"{rec}. That does not match the {_d(want)} claimed."}
        if told := _told_later(cs):
            return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but {told}.", "working": told, "ids": [c["id"] for c in cs if c.get("late")][:3]}
        if hi is not None and hi <= want + slack:
            return {"verdict": "proven", "reason": f"{rec}. Outside evidence confirms it took no more than {_d(hi)}.",
                    "working": f"The outside limits on the first and the last {_one(cs)} are at most {_d(hi)} apart", "ids": [sp["first"]["id"], sp["last"]["id"]]}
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
            rec = f"The {word} {_one([edge])} is dated {day(edge['time'])}"
            # Work goes on after something is finished, and a record can start late. Neither rules the claim out.
            if edge is b and edge["time"] > hi + pad:
                return {"verdict": "not_found", "reason": f"{rec}, after the stated period. Ask what was finished by then."}
            if log and (edge["time"] > hi + pad or edge is b and edge["time"] < lo - pad):
                return {"verdict": "not_found", "reason": f"{rec}. Nothing from the stated period was logged."}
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
                return {"verdict": "contradicted", "reason": f"{rec}. {'No commit' if not log else 'No entry'} falls inside the stated period."}
            if len(inside) < 0.8 * len(cs):
                return {"verdict": "contradicted", "reason": f"{rec}. Only {len(inside)} of {len(cs)} {things(cs)} fall inside the stated period.",
                        "working": f"{len(inside)} of {len(cs)} {things(cs)} are dated from {day(lo)} to {day(hi - DAY)}", "ids": [c["id"] for c in (inside or cs)[:3]]}
        if told := _told_later(cs):
            return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but {told}.", "working": told, "ids": [c["id"] for c in cs if c.get("late")][:3]}
        if a["not_before"] and b["not_after"] and a["not_before"][0] >= lo - pad * 3 and b["not_after"][0] <= hi + pad * 3:
            return {"verdict": "proven", "reason": f"{rec}. Outside evidence confirms both ends of that period."}
        return {"verdict": "consistent", "reason": f"{rec}. That matches the claim, but no outside party confirms both ends."}

    seen = [c for c in cs if c["not_after"]]
    witnessed = len(seen) >= 0.8 * len(cs) and not bad and all(_prompt(c) for c in seen if c.get("entry"))
    if kind == "count" and claim.get("unit") == "people" and ctx.get("record"):
        witnessed = False               # the team types these names itself
    if kind == "count" and claim.get("unit") == "days" and ctx.get("record"):      # nor do typed dates make a day
        witnessed = witnessed and len({c["logged"].date() for c in cs}) >= (claim.get("number") or 0)
    if kind == "count":
        commits = [c for c in cs if not c.get("entry")]
        want, unit = claim.get("number"), claim.get("unit")
        if not want or unit not in ("commits", "lines", "people", "days"):
            return None
        team = {w for c in steps(ctx) for w in c.get("who") or [c["author"]]}
        got = {"commits": len(commits), "lines": sum(c["code"] for c in cs), "people": len(team),
               "days": len({c["time"].date() for c in cs})}[unit]
        label = {"commits": "commits", "lines": "lines of code added", "people": "people who committed" if not ctx.get("record") else "people who did the work", "days": f"days with {things(cs)}"}[unit]
        rec = f"The record shows {got} {label}"
        who = sorted(team, key=lambda a: (len(a), a))
        shown = {"people": {"working": f"{got} different people {'committed' if not ctx.get('record') else 'are named'}: {', '.join(who[:8])}{' and others' if len(who) > 8 else ''}", "ids": [cs[0]["id"], cs[-1]["id"]]},
                 "lines": {"working": f"{got} lines of source code were added in {len(commits)} commits", "ids": [cs[0]["id"], cs[-1]["id"]]}}.get(unit, {})
        ok = got >= want * 0.9 if claim.get("at_least") else want * 0.8 <= got <= want * 1.25
        if unit == "people":
            if got < want:      # people can contribute without committing, so a shortfall accuses nobody
                return {"verdict": "not_found", "reason": f"{rec}, against {_n(want)} claimed. Others may have contributed without {'committing' if not ctx.get('record') else 'being named'}.", **shown}
            ok = got >= want if claim.get("at_least") else got == want
        if not ok and log and got < want:
            return {"verdict": "not_found", "reason": f"{rec}, against {_n(want)} claimed. The others were not logged, so ask about them.", **shown}
        if not ok:
            return {"verdict": "contradicted", "reason": f"{rec}, against {_n(want)} claimed.", **shown}
        note = f" {len(bad)} of these {things(cs)} carry impossible dates, so ask when they were really made." if bad else ""
        return {"verdict": "proven" if witnessed else "consistent", "reason": rec + (
            ", and an outside party has seen them." if witnessed else ", but only the claimant's own record says so.") + note, **shown}

    if kind == "share":
        want = claim.get("number")
        if not ctx.get("candidate"):
            return {"verdict": "not_found", "reason": "This claim is about one person. Choose which author the candidate is, then check again."}
        by = authorship([c for c in ctx["commits"] if not c.get("entry")] or ctx["commits"])
        n, l = by.get(ctx["candidate"], (0, 0))
        N, T = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
        pc, pl = round(100 * n / N), round(100 * l / T) if T else 0
        if not any(not c.get("entry") for c in ctx["commits"]):
            return _entry_share(claim, ctx)
        rec = f"The candidate made {n} of {N} commits ({pc}%) and {l} of {T} lines of code ({pl}%)"
        want = want or (100 if claim.get("solo") else 50)
        got = {"commits": pc, "lines": pl}.get(claim.get("unit")) or max(pc, pl)
        if got < want - 10:
            return {"verdict": "contradicted", "reason": f"{rec}, against about {_n(want)}% claimed."}
        return {"verdict": "consistent", "reason": f"{rec}. Author names in git are typed by the author, so this is not outside proof."}
    return None


# ---------- build records ----------

LATE = 7
FLEW = re.compile(r"\b(fl(?:ew|ights?|ying|own)|sorties?)\b", re.I)
COUNTED = {
    "flight": ("test flights", lambda c: c["entry"]["kind"] == "test" and bool(FLEW.search(c["message"]))),
    "test": ("tests", lambda c: c["entry"]["kind"] == "test"),
    "revision": ("CAD files", lambda c: sum(f["type"] == "cad" for f in c["entry"]["files"])),
    "version": ("CAD files", lambda c: sum(f["type"] == "cad" for f in c["entry"]["files"])),
    "entrie": ("entries", lambda c: 1),
    "photo": ("photos", lambda c: sum(f["type"] == "photo" for f in c["entry"]["files"])),
    "picture": ("photos", lambda c: sum(f["type"] == "photo" for f in c["entry"]["files"])),
    "video": ("videos", lambda c: sum(f["type"] == "video" for f in c["entry"]["files"])),
    "setback": ("setbacks", lambda c: c["entry"]["kind"] == "setback"), "failure": ("setbacks", lambda c: c["entry"]["kind"] == "setback"), "crashe": ("setbacks", lambda c: c["entry"]["kind"] == "setback"),
}


def _logged(claim, cs) -> dict | None:
    """"We made 14 test flights": counted in the record, by code."""
    unit = (claim.get("unit") or "").rstrip("s")
    if unit not in COUNTED or not claim.get("number"):
        return None
    label, size = COUNTED[unit]
    hits = [c for c in cs if c.get("entry") and size(c)]
    got, want = sum(int(size(c)) for c in hits), claim["number"]
    if not got:
        return {"verdict": "not_found", "reason": f"The build record holds no {label}, against {_n(want)} claimed."}
    rec = f"The build record holds {got} {label if got > 1 else label[:-1] if label != 'entries' else 'entry'}, dated from {day(hits[0]['time'])} to {day(hits[-1]['time'])}"
    shown = {"working": f"{rec}: {', '.join(c['id'] for c in hits[:10])}", "ids": [c["id"] for c in (hits if len(hits) < 7 else [*hits[:5], hits[-1]])]}
    if got < want:
        return {"verdict": "not_found", "reason": f"{rec}, against {_n(want)} claimed. The others were not logged, so ask about them.", **shown}
    told = _told_later(hits)
    return {"verdict": "consistent", "reason": f"{rec}" + (f", and {told}." if told else "." if got == want else f", more than the {_n(want)} claimed."), **shown}


def _things(claim, cs) -> dict | None:
    """"We crushed twelve bamboo samples": what the entries say about the number of those things."""
    from .claims import NUM, WORDS
    from .tools import alike, found, stems
    words, want, near = stems(alike(claim["things"])), claim["number"], []
    for c in cs:
        for m in re.finditer(rf"\b{NUM}((?:\s+[a-z][\w-]*){{1,3}})", c["entry"]["text"] if c.get("entry") else "", re.I):
            n = m[1].replace(",", "").lower()
            if found(words, alike(m[2])):
                near.append((int(n) if n.isdigit() else WORDS[n], c, m[0]))
    near = [x for x in near if happened(x[1], claim["quote"])]
    if not near:
        return None             # nothing to count, so the entries have to be read
    best = min(near, key=lambda x: abs(x[0] - want))
    n, c, phrase = best
    shown = {"working": said(c, f"{claim['quote']} {phrase}"), "ids": [c["id"]]}
    if n == want or claim.get("at_least") and n > want:
        return {"verdict": "consistent", "reason": shown["working"], **shown}
    return {"verdict": "not_found", "reason": f"No entry gives {_n(want)}. The closest one, {shown['working'].replace(' says:', ', says:', 1)}", **shown}


def _part_share(claim, ctx) -> dict:
    """"I did most of the wiring": whose names stand under the entries about it."""
    from .tools import mentions
    words = claim["part"].split()
    cs = [c for c in steps(ctx) if c.get("entry") and words and mentions(c, words[-1])]
    if not cs:
        return {"verdict": "not_found", "reason": f"No entry of the build record mentions {' '.join(words)!r}."}
    if claim.get("who") != "me" or not ctx.get("candidate"):
        return {"verdict": "not_found", "reason": "This claim is about one person. Choose which team member it is, then check again."}
    mine = [c for c in cs if did(c, ctx["candidate"])]
    rec = f"The candidate is named on {len(mine)} of the {len(cs)} entries that mention {words[-1]!r}"
    return {"verdict": "consistent" if 100 * len(mine) >= (claim["number"] - 5 if (claim.get("number") or 50) > 50 else 50) * len(cs) else "not_found", "reason": f"{rec}. Entries are not equal pieces of work, so ask how the work was split.", "working": rec, "ids": [c["id"] for c in (mine or cs)[:4]]}


def _alone(claim, ctx) -> dict:
    """"I built the gearbox on my own": who is named on the work about the gearbox. A name that is missing proves
    nothing, and a second name does not say how much that person did. So this never contradicts anybody."""
    from .claims import ALONE
    from .collect import topic_commits
    if not (me := ctx.get("candidate")):
        return {"verdict": "not_found", "reason": "This claim is about one person. Choose which team member it is, then check again."}
    quote = ALONE.sub(" ", claim["quote"])
    cs = [c for c in steps(ctx) if c.get("entry") and about(c, quote, ctx["record"]["name"])] or closest(steps(ctx), quote, ctx["record"]["name"]) if ctx.get("record") else []
    if ctx.get("repo"):
        hits = topic_commits(ctx, claim.get("topic") or "")
        cs += [c for c in steps(ctx) if not c.get("entry") and c["sha"] in hits]
    noun, one = ("commits", "commit") if cs and not any(c.get("entry") for c in cs) else ("entries", "entry")
    if not cs:
        return {"verdict": "not_found", "reason": "Nothing in the evidence is about this."}
    mine = [c for c in cs if did(c, me)]
    shared = [c for c in cs if any(w != me for w in c.get("who") or [c["author"]])]
    if not mine:
        text = said(cs[0], quote)
        return {"verdict": "not_found", "reason": f"No {one} about this names the candidate. {text}", "working": text, "ids": [cs[0]["id"]]}
    if shared:
        rec = f"{len(shared)} of the {len(cs)} {noun} about this {'names' if len(shared) == 1 else 'name'} somebody else"
        return {"verdict": "not_found", "reason": f"{rec}. Ask how the work was split.", "working": rec, "ids": [c["id"] for c in shared[:4]]}
    rec = f"The candidate is the only person named on the {len(cs)} {noun if len(cs) > 1 else one} about this"
    return {"verdict": "consistent", "reason": f"{rec}. Somebody who helped without being named would not show here.", "working": rec, "ids": [c["id"] for c in cs[:4]]}


def _stated(claim, cs) -> dict | None:
    """"The second truss took us two evenings", and an entry says so in words."""
    from .checker import duration_days
    for c in cs:
        for part in re.split(r"(?<=[.!?,;])\s+", c["entry"]["text"]):
            got = duration_days(part)
            if got and abs(got - claim["days"]) <= .25 * claim["days"]:
                text = said(c, f"{claim['quote']} {part}")
                return {"verdict": "consistent", "reason": text, "working": text, "ids": [c["id"]]}
    return None


def _entry_date(claim, cs) -> dict | None:
    """"Our first flight was on 21 November": the entries about it, against the stated period."""
    lo, hi = _date(claim.get("start")), _date(claim.get("end"))
    if not hi:
        return None
    lo = lo or datetime(2000, 1, 1, tzinfo=UTC)
    if re.search(r"\b(first|maiden|initial)\b", claim["quote"], re.I):
        cs = [min(cs, key=lambda c: c["time"])]
    elif re.search(r"\b(last|final|latest)\b", claim["quote"], re.I):
        cs = [max(cs, key=lambda c: c["time"])]
    hi += DAY
    inside = [c for c in cs if lo - DAY <= c["time"] <= hi + DAY]
    if not inside and claim.get("loose"):
        near = min(cs, key=lambda c: min(abs(c["time"] - lo), abs(c["time"] - hi)))
        text = said(near, claim["quote"])
        return {"verdict": "not_found", "reason": f"No entry from that time says so. The closest one, {text.replace(' says:', ', says:', 1)}", "working": text, "ids": [near["id"]]}
    if not inside:
        days = sorted({day(c["time"]) for c in cs}, key=lambda d: min(c["time"] for c in cs if day(c["time"]) == d))
        return {"verdict": "contradicted", "reason": f"The build record dates this {days[0]}{f' to {days[-1]}' if len(days) > 1 else ''}, outside the stated period.", "working": f"{cs[0]['id']} is dated {day(cs[0]['time'])}" + (f" and {cs[-1]['id']} is dated {day(cs[-1]['time'])}" if len(cs) > 1 else ""), "ids": [c["id"] for c in cs[:3]]}
    c = min(inside, key=lambda c: (c["late"] > LATE, _rank(c)))
    shown = {"working": f"{c['id']} is dated {day(c['time'])} and was logged on {day(c['logged'])}" + (f", with {_backing(c)}" if _backing(c) else ""), "ids": [c["id"]]}
    if c["late"] > LATE:
        return {"verdict": "consistent", "reason": f"The build record says {day(c['time'])}, but this was only written down on {day(c['logged'])}. The date rests on the team's word.", **shown}
    if c["not_after"] and c["marks"] and _backing(c) and _prompt(c) and not claim.get("loose"):
        return {"verdict": "proven", "reason": f"This was logged on {day(c['logged'])}, with {_backing(c)}. Bitcoin sets the earliest time and its arrival on this server the latest.", **shown}
    return {"verdict": "consistent", "reason": f"This was logged on {day(c['logged'])}. " + ("Nothing but a written note backs it." if not _backing(c) else "That matches the claim, but no outside party confirms the date."), **shown}


def _entry_share(claim, ctx) -> dict:
    mine, all_ = [c for c in steps(ctx) if did(c, ctx["candidate"])], steps(ctx)
    pc = round(100 * len(mine) / len(all_))
    want = claim.get("number") or (100 if claim.get("solo") else 50)
    rec = f"The candidate is named on {len(mine)} of {len(all_)} entries ({pc}%)"
    shown = {"working": rec, "ids": [c["id"] for c in mine[:4]]}
    if pc < want - 5:
        return {"verdict": "contradicted" if claim.get("solo") else "not_found", "reason": f"{rec}, " + (f"against about {_n(want)}% claimed" if re.search(r"\d|all|alone|solo|my", claim["quote"]) else "which is less than half") + ". Entries are not equal pieces of work, so ask how the work was split.", **shown}
    return {"verdict": "consistent", "reason": f"{rec}. The team names its own people, so this is not outside proof.", **shown}


def _prompt(c) -> bool:
    """Somebody outside the team had the entry within three days of the work it describes."""
    return c["late"] <= 2 and c["not_after"][0] - c["time"] <= 3 * DAY


def _told_later(cs) -> str | None:
    """A history that was mostly written down afterwards proves when it was written, not when it happened."""
    late = [c for c in cs if c.get("late", 0) > LATE]
    return f"{len(late)} of these {len(cs)} entries were written more than a week after the work, so the dates rest on the team's word" if len(late) > .3 * len(cs) else None


def _rank(c) -> int:
    """How much stands behind an entry: 0 a photo with a live code, 1 a log or CAD, 2 a photo, 3 words."""
    fs = c["entry"]["files"]
    from .record import shows_live, solid
    return 0 if any(shows_live(c["entry"], f) for f in fs) else 1 if any(f["type"] in ("log", "cad") and solid(f) and _of_that_day(c, f) for f in fs) else 2 if any(f["type"] in ("photo", "video") for f in fs) else 3


def _of_that_day(c, f) -> bool:
    """A log with the date of another month in it does not back this entry."""
    t = f["says"].get("taken") if f["type"] == "log" else None
    return not t or abs(datetime.fromisoformat(t.replace("Z", "+00:00")) - c["time"]) <= 3 * DAY


def _backing(c) -> str:
    fs = c["entry"]["files"]
    from .record import shows_live, solid
    parts = ["a photo that shows a live code"] * any(shows_live(c["entry"], f) for f in fs) + ["a test log"] * any(f["type"] == "log" and solid(f) and _of_that_day(c, f) for f in fs) + ["a CAD file"] * any(f["type"] == "cad" and solid(f) for f in fs)
    return " and ".join(parts)


SPOILED = ("ai_label", "reused_photo", "foreign_code")


def weigh(ids: list, ctx: dict) -> dict | None:
    """The model found entries that speak for a claim. Code says what those entries are worth.
    -> {verdict, reason, working, ids}"""
    cs = [c for c in steps(ctx) if c["id"] in ids and c.get("entry")]
    if not cs:
        return None
    spoiled = {f"E{n}": s for s in ctx.get("record_signs", []) if s["signal"] in SPOILED for n in s["entries"]}
    if all(c["id"] in spoiled for c in cs):
        s = spoiled[cs[0]["id"]]
        return {"verdict": "not_found", "reason": f"The record says so, but the picture behind it does not hold up: {s['detail']}. Nothing else shows this work.", "working": s["detail"], "ids": [c["id"] for c in cs]}
    cs = [c for c in cs if c["id"] not in spoiled]
    seen = None if ctx["record"]["imported"] else next((x for x in ctx["commits"] if x.get("organiser") and x["entry"]["kind"] == "confirm" and f"E{x['entry']['about']}" in {c["id"] for c in cs}), None)
    if seen:
        return {"verdict": "proven", "reason": f"The organiser, {seen['entry']['by']}, saw it in person on {day(seen['time'])}.", "working": f"{seen['id']}: the organiser confirmed E{seen['entry']['about']} on {day(seen['time'])}: {seen['message'][:160]}", "ids": [seen["id"], f"E{seen['entry']['about']}"]}
    best = min(cs, key=_rank)
    worth = ["The picture shows a live code from the days before the entry.", "A test log backs it." if any(f["type"] == "log" and _of_that_day(best, f) for f in best["entry"]["files"]) else "A CAD file backs it.", "There is a photo, but without a live code, so it could be from any day.", "Only a written note backs this. There is no photo, file or log."][_rank(best)]
    late = " It was written down more than a week after the work." if all(c["late"] > LATE for c in cs) else ""
    return {"verdict": None, "reason": worth + late, "working": None, "ids": [best["id"]]}


def unmeasured(quote: str, ctx: dict, before="") -> dict | None:
    """A claim that states a measured value needs that value in the record, in an entry about the same thing,
    and the team's own log must not say otherwise. `before` is the sentence that "them" or "it" points to.
    -> {verdict, reason, working, ids, value} if it fails"""
    from .claims import in_base, measures
    from .record import over_log
    from .tools import entry_text, found, stems
    es = [c for c in steps(ctx) if c.get("entry")]
    words = stems(" ".join(subject_words(quote, ctx["record"]["name"])))
    near = sorted(es, key=lambda c: -len(found(words, entry_text(c))))
    for value, unit in measures(quote):
        read = [(c, v, u) for c in near for v, u in measures(entry_text(c)) if in_base(v, u)[1] == in_base(value, unit)[1]]
        if hits := [c for c in near if _agrees(quote, value, unit, c)]:
            for c in hits[:1]:
                over = next((o for f in c["entry"]["files"] if (o := over_log(c["message"], f["says"].get("peaks") or {}))), None)
                if over and over[0] == value and over[2] == unit:
                    text = f"Entry {c['entry']['n']} gives {value:g} {unit}, but the highest reading in its own test log is {over[1]:g} {unit}"
                    return {"verdict": "contradicted", "reason": text + ".", "working": text, "ids": [c["id"]], "value": value}
            if not measured(quote, ctx, before):        # "grips with 94 N", and 94 N is what a cord broke at
                text = said(hits[0], f"{value:g} {unit}")
                return {"verdict": "not_found", "reason": f"The build record gives {value:g} {unit} for something else. {text}", "working": text, "ids": [hits[0]["id"]], "value": value}
            continue
        if aimed := next((c for c, v, u in read if _fits(quote, value, unit, v, u)), None):     # "212 W, against 240 W on the label"
            text = said(aimed, f"{value:g} {unit}")
            return {"verdict": "not_found", "reason": f"The build record names {value:g} {unit}, but not as a value that was reached. {text}", "working": text, "ids": [aimed["id"]], "value": value}
        close = next(((c, v, u) for c, v, u in read if found(words, entry_text(c))), None)
        unit, other = ("percent" if u == "%" else u for u in (unit, close[2] if close else unit))
        return {"verdict": "not_found", "reason": f"Nothing in the build record gives {value:g} {unit}." + (f" The closest entry gives {close[1]:g} {other}." if close else ""),
                "value": value, "working": f"{close[0]['id']} on {day(close[0]['time'])}: {close[0]['message'][:200]}" if close else None, "ids": [close[0]["id"]] if close else []}
    return None


OVER, UNDER = re.compile(r"\b(?:more than|over|above|at least|upwards of)\s+(?:about\s+)?$", re.I), re.compile(r"\b(?:less than|under|below|at most|up to|no more than)\s+(?:about\s+)?$", re.I)


def _ahead(quote: str, value: float) -> str:
    """The words in front of a value."""
    m = re.search(rf"(?<![\d.]){re.escape(f'{value:g}')}(?![\d.])", quote)
    return quote[:m.start()] if m else ""


def _fits(quote: str, value: float, unit: str, v: float, u: str) -> bool:
    """Does a logged value agree with a claimed one? "More than 9 kN" is met by 9.9."""
    from .claims import in_base
    want, got = in_base(value, unit)[0], in_base(v, u)[0]
    before = _ahead(quote, value)
    if OVER.search(before):
        return want * .98 <= got <= want * 2
    if UNDER.search(before):
        return want * .5 <= got <= want * 1.02
    return abs(got - want) <= .02 * max(abs(want), 1e-9)


def measured(quote: str, ctx: dict, before="") -> list:
    """The entries that hold the values a claim states and speak about the same thing, the closest first."""
    from .claims import UNIT, measures
    from .tools import alike, entry_text, found, stems
    words = stems(alike(" ".join(w for w in subject_words(f"{quote} {before}", ctx["record"]["name"]) if not re.fullmatch(UNIT, w))))
    hits = [c for c in steps(ctx) if c.get("entry") and (not words or found(words, entry_text(c))) and any(_agrees(quote, value, unit, c) for value, unit in measures(quote))]
    return sorted(hits, key=lambda c: -len(found(words, entry_text(c))))[:3]


def _agrees(quote: str, value: float, unit: str, c: dict) -> bool:
    """Does this entry say that the value was reached? "Every one held more than 9 kN" needs all of its values to fit."""
    from .claims import AIMED, achieved, in_base, measures
    from .tools import entry_text
    values = (measures if AIMED.search(quote) else achieved)(entry_text(c))
    fits = [_fits(quote, value, unit, v, u) for v, u in values if in_base(1, u)[1] == in_base(1, unit)[1]]
    every = re.search(r"\b(every|all|each|always|both|none|never)\b", quote, re.I) and (OVER.search(_ahead(quote, value)) or UNDER.search(_ahead(quote, value)))
    return bool(fits) and (all(fits) if every else any(fits))


def unsaid(quote: str, facts: list, ctx: dict) -> list:
    """The words of a claim that no entry uses, when they are at least half of what it says: "moulded the
    wing skins" against "Built and covered the wing"."""
    from .claims import UNIT
    from .tools import found, mentions, stems
    text = " ".join(x["text"] for x in facts)
    words = [w for w in subject_words(quote, ctx["record"]["name"]) if stems(w) and not re.fullmatch(UNIT, w)]
    lost = [w for w in words if not found(stems(w), text) and not any(mentions(c, w) for c in steps(ctx) if c.get("entry"))]
    return lost if lost and len(lost) >= len(words) / 2 else []


def _one(cs: list) -> str:
    return {"commits": "commit", "entries": "entry"}.get(things(cs), "step")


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

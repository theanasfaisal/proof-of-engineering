"""Turns the model's rough claims into ones that can each be judged on their own.

The first version let the model decide where one claim ended. It merged "I wrote the parser and did
most of the coding" into one claim, proved the first half, and approved both. Now the model only
proposes. Code splits compounds, and reads durations, periods, counts and shares itself.
"""
import calendar
import re
from datetime import date

from .checker import MONTHS, WORDS, duration_days

VERB = r"(?:wrote|built|did|made|added|implemented|designed|created|developed|led|handled|ran|fixed|set up|integrated|trained|deployed|shipped|finished|launched|placed|won|optimi[sz]ed|architected|managed|configured|migrated|contributed|tested|maintained|reviewed|drew|modell?ed|simulated|printed|machined|assembled|soldered|tuned|calibrated|refactored|rewrote|automated|documented|debugged|prototyped|researched|analy[sz]ed|improved|reduced|increased|co-?founded|delivered|flew|flown|welded|milled|mou?lded|laminated|glued|wired|crashed|repaired|rebuilt|weighed|sized|covered|balanced|switched|chose|fitted|moved)"
CLAUSE = re.compile(rf"(?:\s*[,;]\s*(?:and|but|then|while)?\s*|(?<!\bAuthor [A-Z])\s+(?:and|but|then|while)\s+|(?<=\bAuthor [A-Z])\s+(?:and|but|then|while)\s+(?!(?:i|we)\b))(?=(?:(?:i|we|also|the team|then)\s+)*(?!(?:made|built|printed) (?:of|from|out of)\b|{VERB} by\b){VERB}\b)", re.I)
OBJECT = re.compile(rf"^(.*?\b{VERB}\s+(?:the|a|an|our|its|my)\s+[^,]+?)((?:,\s+(?:the|a|an|our|its|my)\s+[^,]+?)*),?\s+and\s+((?:the|a|an|our|its|my)\s+.+)$", re.I)
NUM = r"(\d[\d,]*|" + "|".join(sorted((w for w in WORDS if w not in ("a", "an", "single", "couple", "zero")), key=len, reverse=True)) + r")\+?"
DOES = r"(?:can|runs?|supports?|includes?|uses?|has|have|offers?|provides?|lets?|allows?|handles?|shows?|stores?|stored|keeps?|sends?|reads?|writes?|logs?|records?|detects?|tracks?|plays?|replays?|works?|scores?|connects?|converts?|generates?|computes?|calculates?|instruments?|comes? with|(?:is|are) (?:built|based|written|stored|included|done|handled))"
UNITS = {"commit": "commits", "line": "lines", "people": "people", "person": "people", "developer": "people", "engineer": "people", "contributor": "people", "member": "people", "of us": "people"}
NUM = r"(?<![\d.,])" + NUM
GAP = r"(?:(?!(?:percent|minutes?|hours?|seconds?|days?|nights?|weeks?|weekends?|months?|years?|evenings?|times|met(?:re|er)s?|kg|km|mm|cm|[a-z]*grams?|per)\b)\w+\s+){0,2}?"          # "45 minutes in flight" is not 45 flights
COUNT = re.compile(rf"\b{NUM}\s+{GAP}(commits?|lines?|people|persons?|developers?|engineers?|contributors?|members?|of us)\b", re.I)
# Things that can be counted in a build record.
LOGGED = re.compile(rf"\b{NUM}\s+{GAP}(flights?|tests?(?!\s+(?:flights?|photos?|videos?|failures?|entries))|revisions?|versions?|entries|photos?|pictures?|videos?|setbacks?|failures?|crashes)\b", re.I)
AT_LEAST = re.compile(r"\b(more than|over|at least|upwards of|north of)\b|\d\+", re.I)
SHARE = re.compile(r"\b(most of the (?:code|coding|work|project|development|programming)|the (?:majority|bulk) of|more than half|over half|half (?:of )?the|(?:a |one )?(?:third|quarter) of the (?:code|coding|work|commits)|all (?:of )?the (?:code|coding|work)|(?:by myself|single-handed(?:ly)?|entirely myself|on my own|alone|solo|(?:nobody|no one|no-one) else)\b|(\d{1,3})\s*(?:%|percent)(?: of)?)", re.I)
EXTERNAL = re.compile(r"\b(plac(?:ed|ing) (?:\d|first|second|third|in the top)|won\b|winner|winning|runner-up|finalists?|prize|award|ranked|(?:1st|2nd|3rd|\dth|first|second|third) (?:place|globally|worldwide|nationally|overall|position|at|in the)|users|customers|revenue|downloads|raised|funding|\$\s?\d|₹\s?\d|selected for|accepted (?:in)?to|accepted our|promised (?:us|me)|published in|featured|years? of experience)\b", re.I)
PERSONAL = re.compile(r"\b(?:i am|i'm|as|being)\s+(?:[\w-]+\s+){0,4}?(?:woman|man|girl|boy|female|male|mother|father|parent|immigrant|muslim|hindu|christian|sikh|jewish|gay|lesbian|trans|disabled|deaf|blind|dalit|brahmin)\b|\b(years?[ -]old|i am (?:a )?(?:male|female|man|woman)|study(?:ing)? at|student at|graduate[d]? (?:of|from)|college|university|institute of|nationality|married|religion)\b"
                      r"|\b(?:i am|i'm)\s+(?:only\s+|now\s+)?(?:1[4-9]|[2-7]\d)(?=\s*(?:[.,;!]|and\b|$))|\b(?:i am|i'm|we are|we're)\s+(?:an?\s+|all\s+)?(?:indian|american|british|canadian|chinese|german|french|spanish|italian|"
                      r"pakistani|bangladeshi|nepali|sri lankan|nigerian|kenyan|brazilian|mexican|russian|ukrainian|turkish|japanese|korean|iranian|arab|african|asian|european)s?\b"
                      r"|\b(?:i am|i'm|we are|we're)\s+from\s+(?!the\b|a\b|an\b|our\b|team\b)", re.I)
THEN = re.compile(r"\b(?:at that time|by then|by that time|back then)\b", re.I)
ALONE = re.compile(r"\b(?:by myself|single-handed(?:ly)?|entirely myself|on my own|alone|solo|(?:nobody|no one|no-one) else)\b", re.I)
# "I did not work on the software": evidence shows what was done, and never what was not.
UNDONE = re.compile(r"^\W*(?:i|we|author [a-z]+)\b(?:\s+\w+)?\s+(?:did not|didn't|have not|haven't|never)\b|\b(?:we|i)\s+(?:have not|haven't|did not|didn't|never)\b", re.I)
# Words that mean the claim is about the project as a whole rather than one feature of it.
WHOLE = re.compile(r"\b(project|product|repositor(?:y|ies)|repo|code(?:base)?|whole|entire|everything|it|this|work|development|we (?:\w+ )?(?:built|made|shipped|launched|created|developed|finished|completed|delivered))\b", re.I)
MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"


# "Ready by 5 November" sets an end and no beginning.
UP_TO = re.compile(rf"\b(?:by|before|until|till|no later than)\s+(?:the\s+)?(?:(?:end|start|beginning|middle)\s+of\s+|early\s+|late\s+|mid[-\s]?)?(?:\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?)?{MONTH}\b", re.I)


def period(text: str, span=None) -> tuple[str, str] | None:
    """'March 2025', '3 to 9 March 2025', 'from May to July 2024', '2023' -> first and last day.
    People leave the year out. Then it is the one in which the work fits: `span` is its first and last day."""
    t = text.lower()
    mon = lambda s: MONTHS.index(s[:3]) + 1
    last = lambda y, m: calendar.monthrange(y, m)[1]
    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:-|–|to|and)\s*(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH}\.?,?\s+(\d{{4}})\b", t):
        y, mo = int(m[4]), mon(m[3])
        return _iso(y, mo, int(m[1])), _iso(y, mo, int(m[2]))
    if m := re.search(rf"\b{MONTH}\.?\s*(\d{{4}})?\s*(?:-|–|to|and|through|until)\s*{MONTH}\.?,?\s+(\d{{4}})\b", t):
        y2 = int(m[4])
        y1 = int(m[2]) if m[2] else y2
        return _iso(y1, mon(m[1]), 1), _iso(y2, mon(m[3]), last(y2, mon(m[3])))
    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTH}\.?,?\s+(\d{{4}})\b", t):
        d = _iso(int(m[3]), mon(m[2]), int(m[1]))
        return d, d
    if m := re.search(rf"\b{MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", t):
        d = _iso(int(m[3]), mon(m[1]), int(m[2]))
        return d, d
    if m := re.search(rf"\b{MONTH}\.?,?\s+(\d{{4}})\b", t):
        y, mo = int(m[2]), mon(m[1])
        return _iso(y, mo, 1), _iso(y, mo, last(y, mo))
    if m := re.search(r"\b(?:in|during|since|throughout|of|early|late|mid)[ -]((?:19|20)\d{2})\b", t):
        return f"{m[1]}-01-01", f"{m[1]}-12-31"
    return _yearless(text, *span) if span else None


WHEN = r"\b(?:(by|before|until|till)(?: the end of)?|in|on|during|since|from|of|early|late|mid|throughout|around|last|this|between|and|to|through)[ -](?:early |late |mid[ -]|the (?:start|beginning|middle|end) of )?"
NTH = r"(\d{1,2})(?:st|nd|rd|th)?"


def _yearless(text: str, first, last) -> tuple[str, str] | None:
    def year(month, day=None):         # the year that puts this month closest to the work
        def off(y):
            a, b = _iso(y, month, day or 1), _iso(y, month, day or 31)
            return max(0, (_day(a) - last).days, (first - _day(b)).days)
        return min(range(last.year + 1, first.year - 2, -1), key=off)
    # "may" and "march" are also verbs, so a month needs its capital letter.
    month = lambda s: MONTHS.index(s[:3].lower()) + 1 if s[0].isupper() else None
    end = lambda y, mo: _iso(y, mo, 31)
    if (m := re.search(rf"\b(?:from|between)?\s*{MONTH}\s*(?:-|–|to|and|through|until|till)\s*(?:the end of |early |late |mid[ -])?{MONTH}\b", text, re.I)) and (a := month(m[1])) and (b := month(m[2])):
        y = year(b)
        return _iso(y - (a > b), a, 1), end(y, b)
    if (m := re.search(rf"\b{NTH}\s+(?:of\s+)?{MONTH}\b", text, re.I)) and (b := month(m[2])) or (m := re.search(rf"\b{MONTH}\s+(?:the\s+)?{NTH}\b(?!\s*(?:%|[A-Za-z]))", text, re.I)) and (b := month(m[1])):
        n = int(m[1] if m[1].isdigit() else m[2])
        d = _iso(year(b, n), b, n)
        return d, d
    if (m := re.search(rf"{WHEN}{MONTH}\b", text, re.I)) and (b := month(m[2])):
        y = year(b)
        if m[1]:            # "by October": any day up to then
            return min(first.isoformat(), _iso(y, b, 1)), end(y, b) if "end of" in m[0].lower() or m[1].lower() != "before" else _iso(y, b, 1)
        return _iso(y, b, 1), end(y, b)
    return None


def _day(s):
    return date.fromisoformat(s)


def _iso(y, m, d):
    return f"{y:04d}-{m:02d}-{max(1, min(d, calendar.monthrange(y, m)[1])):02d}"


def pieces(quote: str) -> list[tuple[str, str]]:
    """Split a compound into clauses, and 'the X and the Y' into X and Y.
    -> [(verbatim piece, the same piece as a full sentence for the model to read)]"""
    out = []
    clauses = []
    for clause in CLAUSE.split(quote):
        m = SHARE.search(clause)        # "the parser and more than half of the code"
        cut = m and re.search(r"\s+and\s+(?:about\s+|roughly\s+|nearly\s+)?$", clause[:m.start()], re.I)
        clauses += [clause[:cut.start()], clause[cut.end():]] if cut else [clause]
    for clause in clauses:
        clause = clause.strip(" ,;")
        m = OBJECT.match(clause)
        # "the parser and the filter in 4 days" is one duration; only split plain lists of things built.
        if m and not (duration_days(clause) or period(clause) or COUNT.search(clause) or SHARE.search(clause) or EXTERNAL.search(clause)):
            lead = re.match(rf"^.*?\b{VERB}\b", clause, re.I)[0]
            out.append((m[1], m[1]))
            out += [(p, f"{lead} {p}") for p in [x.strip() for x in re.split(r",\s+", m[2]) if x.strip()] + [m[3]]]
        elif len(clause) > 5:
            out.append((clause, clause))
    return out


TIME = r"(?:days?|nights?|weeks?|weekends?|months?|years?|hours?|fortnights?|late|early|mid|part|share|took|taken|spent|about|around|roughly|nearly|less|commits?|lines?|time|just|only|under|within|straight|flat|evenings?|afternoons?|mornings?)$"


def topic_of(text: str, most=2) -> str:
    """The thing that was built, for searching the code, when the model gave no usable topic."""
    t = re.sub(rf"^.*?\b{VERB}\b", "", text, count=1, flags=re.I)
    words = [w for w in re.findall(r"[A-Za-z][\w/.-]{2,}", t) if w.lower() not in STOP]
    return " ".join(words[:most])


STOP = set("the and for with our its that this from into when then also whole entire ground all own new using use uses can will which while code project feature system support supports over more than i've we've".split())


def subject(part: str, sentence: str) -> str:
    """Who a piece of a sentence is about. A fragment such as "over 2 weeks" takes the subject before it."""
    if re.search(r"\b(i|my|me|myself|i've|i'm)\b", part, re.I):
        return "me"
    if re.search(r"\b(we|our team|the team|us)\b", part, re.I):
        return "team"
    if re.search(r"\b(solo|alone)\b", part, re.I) and not re.search(r"\bour\b", part, re.I):
        return "me"
    at = sentence.lower().find(part.lower())
    before = re.findall(r"\b(i|my|me|myself|i've|i'm|we|our|us|the team)\b", sentence[:max(at, 0)], re.I)
    if before:
        return "team" if before[-1].lower() in ("we", "our", "us", "the team") else "me"
    # Résumé style drops the subject: "Designed the PCB" means "I designed the PCB".
    return "me" if re.match(rf"(?:also\s+)?{VERB}\b", sentence.strip(), re.I) else "team"


POINTS_BACK = re.compile(r"\b(it|its|they|them|their|both|these|those|each|every one|all of it|this)\b", re.I)


def refine(claims: list, source: str = "", log: str = "", span=None) -> list:
    """[model's claims] -> [claims with one checkable statement each]. `log`: the name of the project whose build record is checked."""
    out, sentences = [], sentences_of(source)
    if log:         # the model hands over "built" and "flew it in May" apart; judge them as one
        whole = [p for s in sentences for p, _ in _joined(pieces(s), s)]
        claims = [{**c, "quote": next((p for p in whole if c["quote"].lower().strip(" .,;") in p.lower() and (BARE.fullmatch(c["quote"]) or re.match(rf"{VERB}\b.*?(?:,|\band\b).*?\b{VERB}\b", re.sub(r"^(?:i|we) ", "", p, flags=re.I), re.I))), c["quote"])} for c in claims]
    for c in claims:
        parts = pieces(c["quote"]) or [(c["quote"], c["quote"])]
        parts = _joined(parts, c["quote"]) if log else parts
        sentence = next((x for x in sentences if c["quote"].lower().rstrip(".!?") in x.lower()), c["quote"])
        for part, reads in parts:
            who = subject(part, sentence)
            if who == "me" and not re.search(r"\b(i|my|myself|i've)\b", reads, re.I):
                reads = f"I {reads[0].lower()}{reads[1:]}" if re.match(VERB, reads, re.I) else f"I wrote {reads}"
            base = {"quote": part, "reads": reads, "who": who, "start": None, "end": None, "days": None, "number": None, "unit": None, "at_least": False, "solo": False,
                    "topic": _topic(c.get("topic") or "", part, len(parts) == 1), **({"log": log} if log else {})}
            at = sentences.index(sentence) if sentence in sentences else 0
            if log and at and (POINTS_BACK.search(part) or THEN.search(part)):
                base["before"] = sentences[at - 1]
            found = _read(part, base, span)
            if not found:
                found = [{**base, "kind": "built", "topic": base["topic"] or topic_of(part)}]
            out += found
    return out


BARE = re.compile(rf"\s*(?:(?:i|we|also|then|the team)\s+)*{VERB}\s*", re.I)


def _joined(parts: list, quote: str) -> list:
    """"We designed, built and flew Kestrel": a verb without its own object belongs to the next piece."""
    out, start = [], None
    for part, reads in parts:
        at = quote.find(part, start or 0)
        if BARE.fullmatch(part) and at >= 0 and part != parts[-1][0]:
            start = at if start is None else start
        elif start is not None and at >= 0:
            out.append((quote[start:at + len(part)],) * 2)
            start = None
        else:
            out.append((part, reads))
    return out


def sentences_of(text: str) -> list:
    return [re.sub(r"\s+", " ", s).strip().rstrip(".!?") for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


# More verbs that people use about a build. Every other word in -ed counts, except feelings and needs.
WORKSHOP = re.compile(r"\b(?:broke|spent|cost|costs|cut|held|bent|lost|kept|took|gave|went|grew|blew|split|bought|sent|spun|drove|rode|lasts?|responsible for|in charge of|"
                      r"(?!(?:excited|interested|motivated|determined|dedicated|experienced|skilled|committed|inspired|need|indeed|named|called|supposed|allowed|honou?red|thrilled|pleased|convinced)\b)[a-z]{2,}ed)\b", re.I)


def complete(statement: str, have: list, log: str = "", span=None) -> tuple[list, list]:
    """Walk the statement clause by clause and find what the model left out.
    -> (claims to add, clauses with nothing to check, which the reader is told about)"""
    flat = lambda t: re.sub(r"\s+", " ", t).strip(" .,;!?").lower()
    add, skipped = [], []
    for sentence in sentences_of(statement):
        for c in refine([{"quote": sentence}], source=statement, log=log, span=span) if len(sentence) > 5 else []:
            q = flat(c["quote"])
            touching = [h for h in have + add if flat(h["quote"]) in q or q in flat(h["quote"])]
            if c["kind"] == "built":        # any claim about these words covers them
                if touching:
                    continue
                if not re.search(rf"\b(?:{VERB}|{DOES})\b", c["reads"], re.I) and not (log and (measures(c["quote"]) or WORKSHOP.search(c["quote"]))):
                    skipped.append(c["quote"])
                    continue
            elif any(h["kind"] == c["kind"] for h in touching):
                continue
            add.append(c)
    return add, skipped


GENERIC = set("i ui ux api cad ai ml cli sdk mvp pc id it qa os app web team author".split()) | {d + "day" for d in "mon tues wednes thurs fri satur sun".split()}


def names_in(quote: str) -> list:
    """Technologies and products a claim names: PostgreSQL, OAuth, HTTP/2, Stripe. Words that merely
    start the sentence do not count, unless they have a capital or a digit further in."""
    out, words = [], re.findall(r"[A-Za-z][\w+#./-]*", quote)
    for i, w in enumerate(words):
        w = w.rstrip("./-")
        inner = bool(re.search(r"[A-Z0-9#+]", w[1:]))
        if (inner or (w[0].isupper() and i)) and w.lower() not in GENERIC and w.lower()[:3] not in MONTHS and not re.match(r"[A-Z]$", w) and not re.fullmatch(UNIT, w):
            out.append(w)
    return list(dict.fromkeys(out))


def _topic(given: str, part: str, whole: bool) -> str:
    """Keep the model's search word when it really comes from this piece of the sentence."""
    given = re.sub(r"[^\w\s./+#-]", "", given).strip()
    if given and given.lower() not in ("null", "none") and (any(w in part.lower() for w in re.findall(r"[a-z0-9/.-]{3,}", given.lower())) or (whole and len(given) < 30)):
        return given
    return topic_of(part)


def _names_a_thing(q: str) -> bool:
    """'Built over a weekend' and 'my part took 9 days' are about all of the work. 'Added login in March' is not."""
    rest = [w for w in topic_of(q, 99).lower().split() if w[:3] not in MONTHS and w not in WORDS and not re.match(TIME, w)]
    return bool(rest)


def by_oneself(q: str) -> bool:
    """"I built it alone in May" is about the person. "It runs on our fuel alone" and "the first one alone took a day" are not."""
    if not (m := ALONE.search(q)):
        return False
    return m[0].lower() not in ("alone", "solo") or bool(re.search(r"\bi\b", q, re.I) and re.match(r"\s*(?:[.,;!]|$|(?:in|on|at|over|during|and|from|since|within|without|with)\b)", q[m.end():]))


def _is_a_share(m, q: str, base: dict) -> bool:
    """"I did 70% of the backend" is about who did the work. "It is 30% lighter" and "half of the parts broke" are not."""
    if ALONE.fullmatch(m[0]) and not by_oneself(q):
        return False
    rest = q[m.end():]
    work = re.match(r"\W*(?:the |our |all )*(?:work|entries|build|code|commits|lines)\b", rest, re.I)
    if base.get("log"):
        return bool(work) or base["who"] == "me" and not m[2] or by_oneself(q)
    return not m[2] or bool(work) or "of" in m[0] or not re.match(r"\s*\w", rest) and not re.search(r"\bby\s+(?:\w+\s+)?$", q[:m.start()], re.I)


def _read(q: str, base: dict, span=None) -> list:
    if PERSONAL.search(q) and not re.match(r"\W*(?:the|our)\s+(?:college|university|institute)\b", q, re.I):       # "The college has promised us money"
        return [{**base, "kind": "personal"}]
    if EXTERNAL.search(q):
        return [{**base, "kind": "external"}]
    if UNDONE.search(q):
        return [{**base, "kind": "external", "undone": True}]
    found = []
    log = base.get("log")
    feature = not WHOLE.search(q) and base["who"] == "me" and _names_a_thing(q) if not log else _about_a_part(q, log)
    if by_oneself(q) and (_about_a_part(q, log) if log else _names_a_thing(q) and not WHOLE.search(q)):     # "I built the gearbox on my own" is about the gearbox
        words = [w for w in about_words(ALONE.sub(" ", q)) if not re.fullmatch(VERB, w)]
        if words:
            one, p = {**base, "who": "me", "topic": " ".join(words[:2])}, period(q, span)
            return [{**one, "kind": "share", "solo": True, "alone": True}, *([{**one, "kind": "date", "start": None if UP_TO.search(q) else p[0], "end": p[1], "feature": True}] if p else [])]
    if (m := SHARE.search(q)) and _is_a_share(m, q, base):
        w, n = m[0].lower(), m[2]
        solo = bool(re.search(r"myself|single|own|alone|solo|\ball\b", w))
        found.append({**base, "kind": "share", "solo": solo, "number": int(n) if n else 100 if solo else 33 if "third" in w else 25 if "quarter" in w else 50,
                      "unit": "commits" if re.search(r"\bcommits\b", q, re.I) else "lines" if re.search(r"\blines\b", q, re.I) else None})
    if m := COUNT.search(q):
        n = m[1].replace(",", "").lower()
        unit = next(v for k, v in UNITS.items() if m[2].lower().startswith(k))
        found.append({**base, "kind": "count", "number": int(n) if n.isdigit() else WORDS[n], "unit": unit, "at_least": bool(AT_LEAST.search(q))})
    if log and (m := LOGGED.search(q)):
        n = m[1].replace(",", "").lower()
        found.append({**base, "kind": "count", "number": int(n) if n.isdigit() else WORDS[n], "unit": m[2].lower(), "at_least": bool(AT_LEAST.search(q))})
    elif log and (m := MOST.search(q)) and not found and (base["who"] == "me" or re.search(r"\bby me\b", q, re.I)):
        found.append({**base, "who": "me", "kind": "share", "solo": False, "number": int(m[1] or 50), "part": " ".join(about_words(m[2])[:3]), "unit": None})
    elif log and not found and (m := re.search(rf"\b(flew|flown)\b[^.;]*?\b{NUM}\s+times\b", q, re.I)):
        n = m[2].replace(",", "").lower()
        found.append({**base, "kind": "count", "number": int(n) if n.isdigit() else WORDS[n], "unit": "flights", "at_least": bool(AT_LEAST.search(q))})
    elif log and not found and (m := THINGS.search(q)) and not measures(q) and not re.search(r"\b(?:our|the|these|those|all|both|its|their|every)\s+$", q[:m.start()], re.I) and m[2].split()[-1].lower() not in NOT_THINGS:
        n = m[1].replace(",", "").lower()
        found.append({**base, "kind": "count", "number": int(n) if n.isdigit() else WORDS[n], "unit": "things", "things": m[2].lower(), "at_least": bool(AT_LEAST.search(q))})
    if log and THEN.search(q) and (p := period(base.get("before") or "", span)):       # "The amplifier was already in place at that time"
        return [{**base, "kind": "date", "start": None, "end": p[1], "feature": True}]
    if p := period(q, span):
        found.append({**base, "kind": "date", "start": None if UP_TO.search(q) else p[0], "end": p[1], "feature": feature})
    if (d := duration_days(q)) and not re.search(r"\bevery (?:\w+ )?(?:day|week|month|hour)|\byears? of experience\b", q, re.I):
        found.append({**base, "kind": "duration", "days": d, "feature": feature})
    if feature and any(f.get("feature") for f in found):
        topic = base["topic"] or topic_of(q)
        for f in found:
            f["topic"] = topic
        # The date rule for records looks for the work itself. Only a sentence that says more than that gets a second reading.
        # "Finished the wing in October" does not, and "built the tracker on a breadboard in October" does.
        said, enough = len(about_words(q)), 2 if any(f["kind"] == "date" for f in found) else 4
        if not (log and any(f["kind"] in ("date", "duration") for f in found) and said < enough and not measures(q)) and not any(f["kind"] in ("count", "share") for f in found if log):
            found.append({**base, "kind": "built", "topic": topic})
    return found


# ---------- for claims about hardware, checked against a build record ----------

# Workshop words that mean the same thing. An entry that says "cracked" is found by a claim that says "failed".
ALIKE = {w: group.split()[0] for group in ("flight flew fly flies flown flying flights airborne maiden", "failed fail fails failure broke broken cracked snapped melted crashed burnt",
                                           "redesigned redesign revised revision revisions reworked", "ride rides rode ridden riding", "drive drives drove driven driving", "draw draws drew drawn drawing drawings",
                                           "hold holds held holding", "spin spins spun spinning", "bend bends bent bending", "tear tears tore torn tearing", "wear wears wore worn wearing", "lose loses lost losing loss", "send sends sent sending",
                                           "freeze freezes froze frozen", "predict predicts predicted predicting prediction predictions forecast forecasts", "mount mounts mounted mounting install installs installed installing", "glue glued gluing glues bonded epoxied",
                                           "choose chooses chose chosen choosing picked select selected", "buy buys bought ordered", "solder solders soldered soldering", "sink sinks sank sunk sinking", "stick sticks stuck", "shake shakes shook shaken") for w in group.split()}
VAGUE = set("""first last final latest second third initial took place happened was were had has have been being did does done ourselves myself themselves own made make got get finished finish completed complete started start began begin ran run runs performed solved solve problem problems issue issues weigh weighs weighed
    ended end ready working worked work built build tested test tests testing successfully successful our the and with for from into onto over under about after before during between until since by on in at of to
    we us i my me it its they them their team whole entire all every each one two this that these those then than also just only aircraft plane project season
    alone own solo single-handed single-handedly entirely personally nobody else later earlier together again still both so far because which who where when while there here now then some any much more less most very even already finally nothing around same actually really as author together with""".split())


def _about_a_part(q: str, project: str) -> bool:
    """"We built Kestrel" and "we designed, built and flew it" are about the whole project."""
    if len(re.findall(rf"\b{VERB}\b", re.split(r"\b(?:from|in|between|over|during)\b", q)[0], re.I)) > 1 or re.search(r"\b(project|whole|entire|everything|season)\b", q, re.I):
        return False
    names = set(re.findall(r"[a-z]+", project.lower()))
    if re.search(r"\bwork(?:ed|ing)? on (?:a|an|our|this)\b", q, re.I):
        return False
    return bool([w for w in about_words(q) if w not in names and w not in MADE])


MOST = re.compile(r"\b(?:most|the majority|the bulk|half|(\d{1,3})\s*(?:%|percent)) of (?:the |our )?((?:[\w-]+\s+){0,2}[\w-]+)", re.I)
THINGS = re.compile(rf"\b{NUM}\s+((?:[a-z][\w-]*\s+){{0,2}}?[a-z][\w-]*s)\b", re.I)
NOT_THINGS = set("days weeks months years hours minutes seconds nights evenings mornings afternoons weekends times tries attempts percent was is has this us yes less across always dollars euros pounds rupees cents paise lakhs crores francs bucks degrees".split())


MADE = set("designed developed created assembled worked built aircraft plane car rover robot vehicle boat drone satellite rocket".split())


def about_words(quote: str) -> list:
    """What a sentence is about, without its dates, numbers and everyday verbs: "Our first flight was on
    21 November" is about the flight."""
    words = re.findall(r"[a-z][a-z-]{2,}", re.sub(r"\bAuthor [A-Z]+\b", "", quote).lower())
    return list(dict.fromkeys(w for w in words if w not in VAGUE and w not in WORDS and w[:3] + w[3:] not in MONTHS and not re.fullmatch(MONTH, w) and not re.match(TIME, w)))


UNIT = r"(lit(?:re|er)s?|m/s|km/h|mAh|Ah|rpm|kNm|Nm|kN|GPa|MPa|kPa|Pa|mW|kW|mV|kV|mA|kHz|MHz|Hz|km|kg|mg|mm|cm|ml|percent|°C|amps?|volts?|watts?|newtons?|grams?|kilograms?|kilos?|met(?:re|er)s?|millimet(?:re|er)s?|kilomet(?:re|er)s?|min(?:utes?)?|sec(?:onds?)?|cycles?|[AVWNgms%])"
WRITTEN = {"percent": "%", "amp": "A", "volt": "V", "watt": "W", "newton": "N", "gram": "g", "kilogram": "kg", "kilo": "kg", "metre": "m", "meter": "m", "millimetre": "mm", "millimeter": "mm", "kilometre": "km", "kilometer": "km",
           "min": "min", "minute": "min", "sec": "s", "second": "s", "cycle": "cycles", "litre": "l", "liter": "l"}
BASE = {"kN": ("N", 1000), "kNm": ("Nm", 1000), "GPa": ("Pa", 1e9), "MPa": ("Pa", 1e6), "kPa": ("Pa", 1e3), "mW": ("W", .001), "kW": ("W", 1000), "mV": ("V", .001), "kV": ("V", 1000), "mA": ("A", .001), "mAh": ("Ah", .001),
        "kHz": ("Hz", 1e3), "MHz": ("Hz", 1e6), "km": ("m", 1000), "cm": ("m", .01), "mm": ("m", .001), "kg": ("g", 1000), "mg": ("g", .001), "min": ("s", 60), "km/h": ("m/s", 1 / 3.6)}
_VALUE = r"\d+(?:\.\d+)?"
# "9.9, 10.7 and 11.2 kN" is three forces, and "138 mA average down to 22 on the bench" is two currents.
MEASURE = re.compile(rf"(?<![\w.])((?:{_VALUE}\s*(?:,\s*(?:and\s+)?|and\s+|or\s+|to\s+|-|–)\s*)*{_VALUE})\s?{UNIT}(?![\w/])(?:[^.,;\d]{{0,24}}?\b(?:down|up|back)?\s*to\s+({_VALUE})(?![\w.]|\s?{UNIT.replace('(', '(?:', 1)}(?![\w/])))?")
SPELLED = re.compile(r"\b(" + "|".join(sorted((w for w in WORDS if w not in ("a", "an", "single", "couple")), key=len, reverse=True)) + r")(?=\s+(?:amps?|volts?|watts?|newtons?|grams?|kilograms?|kilos?|met(?:re|er)s?|millimet(?:re|er)s?|kilomet(?:re|er)s?|minutes?|seconds?|percent|kg|mm|cm)\b)", re.I)


def measures(text: str) -> list:
    """Every measured value: "61 A at 22.1 V" -> [(61.0, "A"), (22.1, "V")]"""
    out = []
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)          # 20,000 cycles
    for m in MEASURE.finditer(SPELLED.sub(lambda m: str(WORDS[m[1].lower()]), text)):
        unit = WRITTEN.get(m[2].lower().rstrip("s") if len(m[2]) > 2 else m[2], m[2])
        out += [(float(n), unit) for n in re.findall(_VALUE, m[1]) + ([m[3]] if m[3] else [])]
    return out


_SIZE = rf"(?:about\s+|the\s+|only\s+)*{_VALUE}\s?{UNIT}(?![\w/])"
AIMED = re.compile(rf"\b(?:target|goal|aim|limit|rating|requirement|target(?:ed|ing)|aim(?:ed|ing)|rated|nominal|expected|needed|needs?|should be|wanted)(?:\s+(?:of|at|for|is|was|to be))*\s+{_SIZE}(?:(?:\s+\w+){{0,2}}\s+and\s+{_SIZE})?|"
                   rf"(?<![\w.]){_VALUE}\s?{UNIT}(?![\w/])\s+(?:on the label|on the data ?sheet|in the data ?sheet|by the data ?sheet|rated|nominal|expected|targeted|was the (?:target|goal|limit))\b", re.I)
BESIDE = re.compile(rf"\b(?:against|instead of|rather than|not)\s+{_SIZE}", re.I)


def achieved(text: str) -> list:
    """The values that somebody reached, without those they aimed at: "212 W, against 240 W on the label"."""
    own = AIMED.sub(" ", text)
    rest = measures(BESIDE.sub(" ", own))
    return rest or measures(own)


def in_base(value: float, unit: str) -> tuple[float, str]:
    """1.2 kN and 1200 N are the same force."""
    base, factor = BASE.get(unit, (unit, 1))
    return value * factor, base

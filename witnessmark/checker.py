"""The checker. It stands between the model and the report, and the model cannot talk its way past it.

A finding is returned to the model, with the reason, when it cites a fact it was never given, states a
number that is not in its sources, or credits the candidate with somebody else's code.
"""
import os
import re
import warnings

from . import config
from .tracing import span

warnings.filterwarnings("ignore", message=".*NLI model not available.*")

WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDS |= {"a": 1, "an": 1, "couple": 2, "single": 1, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
ACCUSING = re.compile(r"\b(fraud\w*|fak(e|ed|ing)|l(ie|ies|ied|ying|iars?)|cheat\w*|dishonest\w*|forg(ed|ery)|fabricat\w*|decei\w*)\b", re.I)
UNIT_DAYS = {"hour": 1 / 24, "day": 1, "night": 1, "week": 7, "fortnight": 14, "month": 30.4, "year": 365, "weekend": 2, "evening": 1, "afternoon": 1, "morning": 1}


def numbers(text: str) -> set:
    text = re.sub(r"\b[A-Z]\d+\b", " ", text)              # ids such as F3 are checked separately
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    out = {n.rstrip(".").lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)*", text)}
    return out | {str(WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS and w not in ("a", "an", "single", "one", "couple")}


def months(text: str) -> set:
    return {m for m in MONTHS if re.search(rf"\b{m}(\b|[a-z]*\b)", text.lower()) and
            re.search(rf"\b(january|february|march|april|may|june|july|august|september|october|november|december|{m})\b", text.lower())}


def duration_days(text: str):
    m = re.search(r"\b(\d+(?:\.\d+)?|" + "|".join(WORDS) + r")(?:[\s-]+(?:and a half|short|long|full|straight|of))?[\s-]+(hour|day|night|weekend|week|fortnight|month|year|evening|afternoon|morning)s?\b(?!\s*(?:before|after|later?|ago|early|earlier|ahead|old|behind)\b)", text.lower())
    if m:
        n = float(m[1]) if m[1][0].isdigit() else WORDS[m[1]]
        return n * UNIT_DAYS[m[2]]
    return 2.0 if re.search(r"\bweekend\b", text.lower()) else None


def check_plan(claims: list, source: str, log: str = "", span=None) -> tuple[list, list]:
    """Every planned claim must be a real quotation. Its numbers and dates are then read from that
    quotation by claims.refine, never taken from the model."""
    from .claims import refine
    good, problems = [], []
    flat = re.sub(r"\s+", " ", source).lower()
    for c in claims:
        q = re.sub(r"\s+", " ", c.get("quote", "")).strip().strip('"')
        at = flat.find(q.lower().rstrip("."))
        if len(q) < 6 or at < 0:
            problems.append(f'"{q[:80]}" is not in the text. Copy the words exactly.')
            continue
        c["quote"] = q
        good.append(c)
    # Quotations are real; now separate compounds and read every number and date in code.
    return refine(good, source, log, span), problems


def _missing(text: str, allowed: str) -> tuple[set, set]:
    return numbers(text) - numbers(allowed), months(text) - months(allowed)


def resolve(cites: list, box) -> list:
    """Small models cite "F3: the text", a bare "3", the text alone, or the commit behind it. Map each to the fact it names.
    Anything that matches no fact is kept as it is, and then refused."""
    out = []
    for c in cites:
        c = str(c).strip("[] .")
        m = re.match(r"F?(\d+)\b", c)
        hit = f"F{m[1]}" if m and (c[0] == "F" or f"F{m[1]}" in box.facts) else next((k for k, x in box.facts.items() if len(c) > 12 and (c in x["text"] or x["text"] in c)), None) \
            or next((k for k, x in box.facts.items() if c in x["evidence"]), None)
        out.append(hit or c)
    return list(dict.fromkeys(out))


def tidy(text: str) -> str:
    """Line numbers and fact ids mean nothing to a recruiter, and models muddle them."""
    text = re.sub(r"\s*[(\[]F\d+(?:(?:,| and|, and)\s*F\d+)*[)\]]", "", text)
    text = re.sub(r"\s*\(?\b(?:on |at |in )?lines? \d+(?:(?:,| and|, and| to|-|–)\s*\d+)*\)?", "", text)
    return re.sub(r"\s+([.,;])", r"\1", text).strip()


def complete_citations(f: dict, box) -> list:
    """The model often takes a date from one fact and cites a neighbour about the same commit. When a fact
    it was given holds the missing number, and is about the same commit as a cited fact or about a file that
    the explanation names, add that fact.
    -> ids added. A number found nowhere is still refused."""
    cites, added, record = [c for c in dict.fromkeys(f.get("citations") or []) if c in box.facts], [], box.ctx.get("record")
    ground = {e for c in cites for e in box.facts[c]["evidence"]}
    for k, x in box.facts.items():
        n, m = _missing(f.get("explanation", ""), " ".join(box.facts[c]["text"] for c in cites + added))
        if not n and not m:
            break
        named = (p := x["text"].split(" line ")[0]) and "/" in p and p in f.get("explanation", "")
        named = named or record and x["evidence"] and re.search(rf"\b{x['evidence'][0]}\b", f.get("explanation", ""))
        if k not in cites and (named or record and x["kind"] == "code" or ground & set(x["evidence"])) and (n & numbers(x["text"]) or m & months(x["text"])):
            added.append(k)
    f["citations"] = list(f.get("citations") or []) + added
    return added


def complete_story(f: dict, claim: dict, box) -> list:
    """"We cured the daylight leak with a new housing" rests on two entries: the leak and the housing. When
    the cited ones leave out a word of the claim that another entry has, add that entry. -> ids added"""
    from .rules import subject_words
    from .tools import alike, found, stems
    added, text = [], alike(" ".join(box.facts[c]["text"] for c in f["citations"] if c in box.facts))
    for w in subject_words(claim["quote"], box.ctx["record"]["name"]):
        s = stems(alike(w))
        if f["citations"] and s and not found(s, text) and len(added) < 2:
            k = next((k for k, x in box.facts.items() if x["kind"] == "code" and k not in f["citations"] and found(s, alike(x["text"]))), None)
            if k:
                added.append(k)
                f["citations"].append(k)
                text += " " + alike(box.facts[k]["text"])
    return added


def sources(text: str, box, most=4, kinds=("witness", "record")) -> list:
    """For a sentence written by code: the facts that show its numbers, fewest first."""
    facts = {k: x for k, x in box.facts.items() if x["kind"] in kinds}
    picked = []
    for _ in range(most):
        n, m = _missing(text, " ".join(facts[k]["text"] for k in picked))
        gain = lambda k: len(n & numbers(facts[k]["text"])) + len(m & months(facts[k]["text"]))
        best = max((k for k in facts if k not in picked), key=gain, default=None)
        if best is None or (picked and not gain(best)):
            break
        picked.append(best)
    # Claims about dates always show what outsiders know about them.
    return sorted(picked + [k for k in facts if facts[k]["kind"] == "witness" and k not in picked][:max(0, most - len(picked))], key=lambda k: int(k[1:]))


# A model likes a happy ending: "and later flights show improved performance without further issues".
PRAISE = re.compile(r"\b(improv\w+|success\w*|excellent\w*|smoothly|perfectly|better|robust\w*|reliab\w+|thorough\w*|effective\w*|without (?:any |further )?(?:issues?|problems?)|no (?:further )?(?:issues?|problems?)|resolved|demonstrat\w+)\b", re.I)


def check_question(q: str, allowed: str) -> str:
    """A follow-up question may not smuggle in a number, a month or an accusation."""
    n, m = _missing(q, allowed)
    return "" if n or m or ACCUSING.search(q) or not q.strip().endswith("?") else q.strip()


def check_request(text: str, entry: str) -> list:
    """A request to a team has to name something from its own entry, ask for the live code, and accuse nobody."""
    from .tools import found, stems
    probs = []
    if not 30 < len(text) < 420:
        probs.append("It is too short or too long.")
    if not re.search(r"\blive code\b", text, re.I):
        probs.append("It does not ask for the live code.")
    if ACCUSING.search(text) or re.search(r"\b(suspicious|suspect\w*|verify|confirm\w*|existence|exists?|prove|proof|authentic\w*|genuine\w*|AI)\b", text):
        probs.append("It hints that something is wrong.")
    if not found(stems(entry), text):
        probs.append("It names nothing from the entry.")
    if numbers(text) - numbers(entry):
        probs.append("It states a number that is not in the entry.")
    if re.search(r"\bAuthor [A-Z]\b", text):
        probs.append("It names a person.")
    return probs


def check_finding(f: dict, claim: dict, box) -> list:
    """Checks a finding the model wrote, which always says that something was built. Dates, counts and
    shares are settled in rules.py, and what may be said when nothing is found in agent.absent. -> list of problems, empty when the finding may stand."""
    probs, facts = [], box.facts
    cites = [c for c in dict.fromkeys(f.get("citations") or [])]
    ghosts = [c for c in cites if c not in facts]
    if ghosts:
        probs.append(f"You cited {', '.join(ghosts)}, which no tool returned. Cite only ids from the fact list.")
    cited = [facts[c] for c in cites if c in facts]
    text = f.get("explanation", "")
    if not cited:
        probs.append("This verdict needs at least one cited fact.")
    allowed = " ".join(x["text"] for x in cited) + " " + claim["quote"]
    extra = numbers(text) - numbers(allowed)
    if extra:
        probs.append(f"Your explanation states {', '.join(sorted(extra))}, which is not in the facts you cited.")
    if box.ctx.get("record") and claim["kind"] == "count" and claim.get("number") and str(int(claim["number"])) not in numbers(" ".join(x["text"] for x in cited)):
        probs.append(f"The claim gives the number {claim['number']:g}, and no cited fact does.")
    if months(text) - months(allowed):
        probs.append("Your explanation names a month that is not in the facts you cited.")
    if ACCUSING.search(text) or ACCUSING.search(f.get("question", "")):
        probs.append("Describe what the evidence shows. Do not accuse anyone.")
    if box.ctx.get("record") and (praise := [w for w in PRAISE.findall(text) if w.lower()[:6] not in allowed.lower()]):
        probs.append(f"No cited fact says {praise[0]!r}. Report what the entries say, without judging how well it went.")
    code = [x for x in cited if x["kind"] in ("code", "file")]
    if not code:
        probs.append("Cite at least one fact about code or files that shows this was built.")
    elif claim.get("who") == "me" and box.ctx.get("candidate") and not any("the candidate" in x["text"] for x in code):
        probs.append("None of the cited code was written by the candidate, and the claim says they did it.")
    if box.ctx.get("record") and code:
        from .rules import happened, others_part
        if claim.get("who") == "me" and (part := others_part(claim["quote"], box.ctx)):
            probs.append(f"No entry that names the candidate mentions {part!r}. Somebody else's entry does not show that the candidate did it.")
        if (names := named_in(claim["quote"])) and not any(n in x["text"] for x in code for n in names):
            probs.append(f"The claim says that {names[0]} did it, and no cited entry names them.")
        if swapped := swapped_date(text, code):
            probs.append(swapped)
        entries = [c for c in box.ctx["commits"] if c.get("entry") and any(c["id"] in x["evidence"] for x in code)]
        if entries and not any(happened(c, claim["quote"]) for c in entries):
            probs.append("The cited entries only report a plan or a decision. Cite one that reports the work itself, or use 'not_found'.")
    return probs


DATE = re.compile(r"\b(\d{1,2}) ([A-Z][a-z]{2})[a-z]*\.? (\d{4})\b|\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2}),? (\d{4})\b")


def dates(text: str) -> set:
    return {(int(m[1] or m[5]), (m[2] or m[4]).lower(), m[3] or m[6]) for m in DATE.finditer(text)}


def swapped_date(text: str, cited: list) -> str | None:
    """Every number can be real and the sentence still wrong: "the repeated bending test on 15 Oct", when
    the test was on 24 Oct and the 15th was something else. A clause with a date has to share a word with a
    fact from that date, if it shares one with any."""
    from .tools import found, stems
    for clause in re.split(r"[,;.]\s|\band\b", text):
        for d in dates(clause):
            words = [w for w in stems(DATE.sub(" ", clause)) if w not in ("test", "record", "entry", "log", "show", "claim", "candidate", "author", "documented", "evidence")]
            same = [x for x in cited if d in dates(x["text"])]
            others = [x for x in cited if x not in same and dates(x["text"]) and found(words, x["text"])]
            if same and others and not any(found(words, x["text"]) for x in same):
                return f"You wrote {clause.strip()!r}, but the fact from that date is about something else. Check which date belongs to which fact."
    return None


def named_in(text: str) -> list:
    return re.findall(r"\bAuthor [A-Z]+\b", text)


def _judge() -> str:
    """The judge model, in the naming scheme Future AGI's eval library expects. Set WM_FI_JUDGE to use
    another one, for example turing_flash (Future AGI's hosted judge, which needs the FI keys)."""
    if os.environ.get("WM_FI_JUDGE"):
        return os.environ["WM_FI_JUDGE"]
    if ":11434" in config.BASE_URL:
        from .llm import model
        os.environ.setdefault("OLLAMA_API_BASE", config.BASE_URL.replace("/v1", ""))
        return "ollama/" + model()      # the copy already in memory, so Ollama does not swap weights
    os.environ.setdefault("OPENAI_API_BASE", config.BASE_URL)
    os.environ.setdefault("OPENAI_API_KEY", config.API_KEY)
    return "openai/" + config.MODEL


def faithfulness(explanation: str, cited: list) -> float | None:
    """Future AGI's faithfulness eval: is the explanation supported by the facts it cites?

    The default local heuristic compares words and gave 0.4 to true and false summaries alike in our
    tests. augment=True has a model read both, and separates them."""
    from fi.evals import evaluate
    ctx = "\n".join(x["text"] for x in cited)
    if not ctx:
        return None
    with span("faithfulness", "EVALUATOR", {"output": explanation, "context": ctx}) as s:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                r = evaluate("faithfulness", output=explanation, context=ctx, model=_judge(), **({} if _judge().startswith("turing") else {"augment": True}))
            s.set_attribute("eval.score", float(r.score))
            s.out({"score": r.score, "reason": r.reason})
            return round(float(r.score), 2)
        except Exception as e:
            s.out(f"eval failed: {e}")
            return None

"""The checker. It stands between the model and the report, and the model cannot talk its way past it.

A finding is returned to the model, with the reason, when it cites a fact it was never given, states a
number that is not in its sources, or reaches a verdict that the arithmetic does not support.
"""
import os
import re
import warnings

from . import config, rules
from .tracing import span

warnings.filterwarnings("ignore", message=".*NLI model not available.*")

WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDS |= {"a": 1, "an": 1, "couple": 2, "single": 1, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
ACCUSING = re.compile(r"\b(fraud\w*|fak(e|ed|ing)|l(ied|ying|iar)|cheat\w*|dishonest\w*|forg(ed|ery)|fabricat\w*|decei\w*)\b", re.I)
UNIT_DAYS = {"hour": 1 / 24, "day": 1, "night": 1, "week": 7, "fortnight": 14, "month": 30.4, "year": 365, "weekend": 2}


def numbers(text: str) -> set:
    text = re.sub(r"\b[A-Z]\d+\b", " ", text)              # ids such as F3 are checked separately
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    out = {n.rstrip(".").lstrip("0") or "0" for n in re.findall(r"\d+(?:\.\d+)*", text)}
    return out | {str(WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS and w not in ("a", "an", "single", "one", "couple")}


def months(text: str) -> set:
    return {m for m in MONTHS if re.search(rf"\b{m}(\b|[a-z]*\b)", text.lower()) and
            re.search(rf"\b(january|february|march|april|may|june|july|august|september|october|november|december|{m})\b", text.lower())}


def duration_days(text: str):
    m = re.search(r"\b(\d+(?:\.\d+)?|" + "|".join(WORDS) + r")(?:[\s-]+(?:and a half|short|long|full|straight))?[\s-]+(hour|day|night|weekend|week|fortnight|month|year)s?\b", text.lower())
    if m:
        n = float(m[1]) if m[1][0].isdigit() else WORDS[m[1]]
        return n * UNIT_DAYS[m[2]]
    return 2.0 if re.search(r"\bweekend\b", text.lower()) else None


def check_plan(claims: list, source: str) -> tuple[list, list]:
    """Every planned claim must be a real quotation, and its parameters must come from that quotation."""
    good, problems = [], []
    flat = re.sub(r"\s+", " ", source).lower()
    for c in claims:
        q = re.sub(r"\s+", " ", c.get("quote", "")).strip().strip('"')
        at = flat.find(q.lower().rstrip("."))
        if len(q) < 6 or at < 0:
            problems.append(f'"{q[:80]}" is not in the text. Copy the words exactly.')
            continue
        c["quote"] = q
        if re.search(r"\b(\d+|" + "|".join(WORDS) + r")[\s-]+(years?[\s-]old)\b|\b(male|female|college|university|nationality)\b", q, re.I) and c["kind"] not in ("external", "date"):
            c["kind"] = "personal"
        if c["kind"] == "duration":
            c["days"] = duration_days(q)
            if not c["days"]:
                c["kind"] = "built"
        if c["kind"] == "date":
            for side in ("start", "end"):
                v = c.get(side) or ""
                ok = re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) and v[:4] in q and (not months(q) or MONTHS[min(int(v[5:7]), 12) - 1] in months(q))
                if v and not ok:
                    problems.append(f'The {side} date {v} is not stated in "{q[:60]}".')
                    c[side] = None
            if not c.get("start") and not c.get("end"):
                continue
        if c["kind"] in ("count", "share"):
            n = c.get("number")
            if n is not None and str(int(n) if float(n).is_integer() else n) not in numbers(q):
                problems.append(f'The number {n} is not in "{q[:60]}".')
                c["number"] = None
            if c["kind"] == "count" and not c.get("number"):
                c["kind"] = "built"
        c["who"] = "me" if re.search(r"\b(i|my|me|myself|i've|solo|single-handed\w*)\b", q, re.I) else c.get("who") or "team"
        good.append(c)
    return good, problems


def check_finding(f: dict, claim: dict, box, rule: dict | None) -> list:
    """-> list of problems, empty when the finding may stand."""
    probs, facts = [], box.facts
    cites = [c for c in dict.fromkeys(f.get("citations") or [])]
    ghosts = [c for c in cites if c not in facts]
    if ghosts:
        probs.append(f"You cited {', '.join(ghosts)}, which no tool returned. Cite only ids from the fact list.")
    cited = [facts[c] for c in cites if c in facts]
    text, v = f.get("explanation", ""), f.get("verdict")
    if v not in rules.VERDICTS:
        probs.append("Choose one of the listed verdicts.")
    if v in ("proven", "consistent", "contradicted") and not cited:
        probs.append("This verdict needs at least one cited fact.")
    allowed = " ".join(x["text"] for x in cited) + " " + claim["quote"]
    extra = numbers(text) - numbers(allowed)
    if extra:
        probs.append(f"Your explanation states {', '.join(sorted(extra))}, which is not in the facts you cited.")
    if months(text) - months(allowed):
        probs.append("Your explanation names a month that is not in the facts you cited.")
    if ACCUSING.search(text) or ACCUSING.search(f.get("question", "")):
        probs.append("Describe what the evidence shows. Do not accuse anyone.")
    if rule and v != rule["verdict"]:
        probs.append(f"The verdict must be '{rule['verdict']}': {rule['reason']}")
    if not rule and v in ("proven", "consistent"):
        code = [x for x in cited if x["kind"] in ("code", "file")]
        if not code:
            probs.append("Cite at least one fact about code or files that shows this was built.")
        elif claim.get("who") == "me" and box.ctx.get("candidate") and not any("the candidate" in x["text"] for x in code):
            probs.append("None of the cited code was written by the candidate, and the claim says they did it.")
        if v == "proven":
            ids = {e for x in code for e in x["evidence"]}
            if not any(c["id"] in ids and c.get("signed") for c in box.ctx["commits"]):
                probs.append("Use 'consistent', not 'proven': author names in git are typed by the author.")
    if not rule and v == "contradicted" and not any(x["kind"] in ("code", "record", "witness") for x in cited):
        probs.append("A contradiction needs a fact that conflicts with the claim. If you only failed to find it, use 'not_found'.")
    return probs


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

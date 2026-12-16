"""What the agent can do. Every tool answers in numbered facts (F1, F2...), and the agent may
only cite facts it was actually given."""
import re

from . import brackets
from .collect import CODE, NOT_AUTHORED, git
from .forensics import authorship
from .ledger import day
from .rules import scope

SCHEMAS = [
    ("timeline", "First and last commit, number of commits and active days, and what outside witnesses say about those dates. Use for claims about when, how long or how many.",
     {"path": {"type": "string", "description": "Optional: only commits touching paths containing this text"}}),
    ("authorship", "Who made how many commits and wrote how many lines. Use for claims about who did the work.",
     {"path": {"type": "string", "description": "Optional: only files whose path contains this text"}}),
    ("search_code", "Find source lines containing a word or phrase, and who wrote them. Use for claims that something was built.",
     {"query": {"type": "string", "description": "One distinctive word likely to appear in the code, for example 'kalman' or 'oauth'"}}),
    ("search_commits", "Find commits whose message or file names match some words.",
     {"query": {"type": "string"}}),
    ("read_commit", "See the files and the first changed lines of one commit.",
     {"id": {"type": "string", "description": "A commit id such as C12"}}),
    ("search_files", "Search team chat messages, CAD files and telemetry logs supplied with the repository.",
     {"query": {"type": "string"}}),
    ("warning_signs", "List signs that the history was altered, with ordinary explanations for each.", {}),
]


def openai_tools():
    return [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": p}}} for n, d, p in SCHEMAS]


class Toolbox:
    def __init__(self, led, ctx, claim):
        self.led, self.ctx, self.claim = led, ctx, claim
        self.facts = {}

    def fact(self, text: str, evidence: list, kind: str = "record") -> str:
        text = text.replace("\n", " ")
        for k, f in self.facts.items():
            if f["text"] == text:
                return f"[{k}] {text}"
        k = f"F{len(self.facts) + 1}"
        self.facts[k] = {"id": k, "text": text, "evidence": [e for e in evidence if e], "kind": kind}
        return f"[{k}] {text}"

    def call(self, name: str, args: dict) -> str:
        fn = getattr(self, "t_" + name, None)
        if not fn:
            return f"There is no tool called {name}."
        try:
            out = fn(**{k: v for k, v in (args or {}).items() if isinstance(v, (str, int)) and k in ("path", "query", "id")})
        except TypeError:
            return "Those arguments do not fit this tool."
        return "\n".join(out) if out else "Nothing found."

    # ---- tools ----
    def _who(self, c):
        return "the candidate" if c["author"] == self.ctx.get("candidate") else c["author"]

    def t_timeline(self, path=""):
        cs = [c for c in scope(self.claim, self.ctx) if not path or any(path.lower() in f[0].lower() for f in c["files"])]
        if not cs:
            return []
        sp = brackets.span(cs)
        a, b = sp["first"], sp["last"]
        days = len({c["time"].date() for c in cs})
        out = [self.fact(f"{len(cs)} commits on {days} different days, from {day(a['time'])} to {day(b['time'])}, a span of {round(sp['claimed_days'])} days", [a["id"], b["id"]])]
        for label, c in (("first", a), ("last", b)):
            out.append(self.fact(f"The {label} commit {c['id']} is dated {day(c['time'])}; {brackets.describe(c)}",
                                 [c["id"], *(c["backing"]), c["not_after"] and c["not_after"][1]], "witness"))
        bad = [c for c in cs if c["impossible"]]
        if bad:
            sig = next((s for s in self.led.kind("signal") if s["data"]["signal"] in ("impossible_date", "future_date")), None)
            out.append(self.fact(f"{len(bad)} of these {len(cs)} commits carry impossible dates. {sig['data']['detail'] if sig else ''}",
                                 [sig["id"]] + sig["data"]["evidence"] if sig else [c["id"] for c in bad[:3]], "witness"))
        return out

    def t_authorship(self, path=""):
        cs = self.ctx["commits"]
        if path:
            cs = [{**c, "code": sum(a for p, a, d in c["files"] if path.lower() in p.lower() and CODE.search(p))}
                  for c in cs if any(path.lower() in f[0].lower() for f in c["files"])]
        by = authorship(cs)
        n, l = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
        where = f" in paths containing '{path}'" if path else ""
        out = []
        for a, (k, m) in sorted(by.items(), key=lambda x: -x[1][1])[:5]:
            who = "The candidate" if a == self.ctx.get("candidate") else a
            out.append(self.fact(f"{who} made {k} of {n} commits ({round(100 * k / n)}%) and added {m} of {l} lines of code ({round(100 * m / l) if l else 0}%){where}",
                                 [c["id"] for c in cs if c["author"] == a][:4]))
        return out

    def t_search_code(self, query=""):
        out, words = [], [query.strip()] + [w for w in re.findall(r"[A-Za-z]{4,}", query)]
        for w in dict.fromkeys(x for x in words if len(x) > 2):
            raw = git(self.ctx["repo"], "grep", "-n", "-i", "-I", "-F", "--max-count=3", "-e", w, "HEAD", check=False)
            hits = [h.split(":", 3) for h in raw.splitlines()]
            hits = [h for h in hits if len(h) == 4 and CODE.search(h[1]) and not NOT_AUTHORED.search(h[1])]
            for _, path, line, text in hits[:4]:
                who = git(self.ctx["repo"], "blame", "-l", "-L", f"{line},{line}", "HEAD", "--", path, check=False)
                sha = who.split(" ", 1)[0].lstrip("^")
                c = self.ctx["by_sha"].get(sha) or next((v for k, v in self.ctx["by_sha"].items() if sha and k.startswith(sha)), None)
                if c:
                    out.append(self.fact(f"{path} line {line}, written by {self._who(c)} in {c['id']}: {text.strip()[:120]}", [c["id"]], "code"))
            if len(out) >= 5:
                break
        return out[:6]

    def t_search_commits(self, query=""):
        words = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        scored = []
        for c in self.ctx["commits"]:
            text = (c["message"] + " " + " ".join(f[0] for f in c["files"][:40])).lower()
            s = sum(w in text for w in words)
            if s:
                scored.append((-s, c["time"], c))
        scored.sort(key=lambda x: x[:2])
        return [self.fact(f"{c['id']} by {self._who(c)} on {day(c['time'])}: {(c['message'].splitlines() or ['(no message)'])[0][:110]}", [c["id"]], "code") for _, _, c in scored[:6]]

    def t_read_commit(self, id=""):
        c = next((c for c in self.ctx["commits"] if c["id"] == id.strip().upper()), None)
        if not c:
            return []
        out = [self.fact(f"{c['id']} by {self._who(c)} adds {c['code']} lines of code in {len(c['files'])} files: {', '.join(f[0] for f in c['files'][:6])}", [c["id"]], "code")]
        diff = git(self.ctx["repo"], "show", "--no-ext-diff", "--no-textconv", "--format=", "--unified=0", "--no-color", c["sha"], check=False)
        added = [l[1:].strip() for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and len(l) > 8][:8]
        if added:
            out.append(self.fact(f"{c['id']} adds lines such as: {' | '.join(added)[:420]}", [c["id"]], "code"))
        return out

    def t_search_files(self, query=""):
        words = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        items = self.led.kind("message", "cad", "telemetry")
        scored = sorted(((sum(w in i["summary"].lower() for w in words) + (i["kind"] != "message") * .5, i) for i in items), key=lambda x: -x[0])
        return [self.fact(f"{i['id']} on {i['time'][:10]}: {i['summary'][:200]}", [i["id"]], "file") for s, i in scored[:5] if s]

    def t_warning_signs(self):
        out = []
        for s in self.led.kind("signal"):
            d = s["data"]
            why = f"A reviewer already accepted this explanation: {d['explained']}" if d["explained"] else f"Ordinary explanation: {d['innocent']}"
            out.append(self.fact(f"{s['summary']}. {why}", [s["id"], *d["evidence"][:4]], "signal"))
        return out or [self.fact("No warning signs were found in this history", [])]

"""What the agent can do. Every tool answers in numbered facts (F1, F2...), and the agent may
only cite facts it was actually given."""
import math
import re

from . import brackets
from .claims import names_in
from .collect import CODE, NOT_AUTHORED, git
from .forensics import authorship, things
from .ledger import day, parse_time
from .rules import did, scope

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
RECORD = [
    ("search_record", "Find entries in the team's build record: what was designed, built, tested, decided or went wrong, and who did it. Use for claims that something was made or tested.",
     {"query": {"type": "string", "description": "One or two distinctive words, for example 'spar' or 'first flight'"}}),
    ("read_entry", "Read one entry of the build record in full, with what its photos, CAD files and test logs show.",
     {"id": {"type": "string", "description": "An entry id such as E12"}}),
]
CODE_TOOLS = ("search_code", "search_commits", "read_commit")


LANGUAGES = {"python": ".py", "rust": ".rs", "javascript": (".js", ".jsx", ".mjs"), "typescript": (".ts", ".tsx"), "java": ".java", "go": ".go", "golang": ".go", "swift": ".swift",
             "kotlin": ".kt", "ruby": ".rb", "php": ".php", "html": ".html", "css": (".css", ".scss"), "sql": ".sql", "c++": (".cpp", ".cc", ".hpp"), "c#": ".cs", "dart": ".dart",
             "scala": ".scala", "julia": ".jl", "lua": ".lua", "arduino": ".ino", "matlab": ".m", "verilog": ".v", "bash": ".sh"}
ALIASES = {"postgresql": ["postgres"], "mongodb": ["mongo"], "kubernetes": ["kubernetes", "k8s"]}
MANIFEST = re.compile(r"(^|/)(package\.json|requirements[\w.-]*\.txt|pyproject\.toml|setup\.(py|cfg)|Cargo\.toml|go\.mod|pom\.xml|build\.gradle(\.kts)?|Gemfile|composer\.json|Dockerfile|docker-compose\.ya?ml|[\w.-]+\.(prisma|tf))$")
STOP = set("the and for with our its that this from into when then also whole entire all own new using use uses can will which while over more than was were has have had are not "
           "made make built build wrote write written added adds did does done created designed implemented developed app project code coding system feature support supports supported "
           "includes included who what where how after before first one two through like such they them their team tool job part".split())


def stems(text: str) -> list:
    """Search words from a phrase: 'logs every frame' -> log, every, frame. A stem matches the start of a word."""
    out = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9]+[/.][A-Za-z0-9]+|[A-Za-z][A-Za-z0-9]{2,}", text):
        w = w.lower()
        if w in STOP:
            continue
        if not w.isalnum():         # HTTP/2 and Next.js stay whole
            out.append(w)
            continue
        for end in ("isation", "ization", "ations", "ation", "ions", "ion", "ings", "ing", "ies", "ed", "es", "s"):
            if w.endswith(end) and len(w) - len(end) >= (5 if "ion" in end else 4 - (end == "s")):
                w = w[:-len(end)]
                break
        if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "sel":
            w = w[:-1]
        out.append(w)
    return list(dict.fromkeys(out))[:8]


def words_apart(text: str) -> str:
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)       # TelemetryParser -> Telemetry Parser


def found(words: list, text: str) -> set:
    """Which stems begin a word, or a part of a camelCase name. 'rust' is not found in 'SecTrustCopy'."""
    parts = words_apart(text).lower()
    joined, short = text.lower(), {p for p in re.findall(r"[a-z]{4,}", parts)}
    # Code shortens words: "resynchronisation" is resync, "authentication" is auth, "configuration" is config.
    brief = lambda w: any(w[:n] in short for n in range(max(4, len(w) // 2), len(w)))
    return {w for w in words if re.search(rf"(?<![a-z]){re.escape(w)}", parts) or re.search(rf"(?<![a-z]){re.escape(w)}", joined) or (len(w) > 6 and brief(w))}


def rank(items, query: str, text, title=None) -> list:
    """[(score, item)], best first. Rare words count for more, and so does a match in the title. A name in
    the query, such as HTTP/2 or Stripe, outranks every other word."""
    words, names = stems(query), set(stems(" ".join(names_in(query))))
    seen = [(found(words, text(i)), i) for i in items]
    seen = [(f, i) for f, i in seen if f]
    weight = {w: (3 if w in names else 1) / (1 + (0 if w in names else math.log(1 + sum(w in f for f, _ in seen)))) for w in words}
    score = lambda f, i: sum(weight[w] for w in f) + (sum(weight[w] for w in found(words, title(i))) if title else 0)
    return sorted(((score(f, i), i) for f, i in seen), key=lambda x: -x[0])


def openai_tools(ctx=None):
    record, repo = bool(ctx and ctx.get("record")), not ctx or bool(ctx["repo"])
    chosen = [s for s in SCHEMAS if repo or s[0] not in CODE_TOOLS]
    chosen = RECORD + chosen if record else chosen
    return [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object", "properties": p}}} for n, d, p in chosen]


def entry_text(c: dict) -> str:
    """The words of an entry that a search looks at."""
    e = c["entry"]
    return alike(" ".join([e["text"], *(f["name"] for f in e["files"]), "failed" if e["kind"] == "setback" else ""]))


def alike(text: str) -> str:
    """The text, with the common word added wherever a workshop synonym stands."""
    from .claims import ALIKE
    return " ".join([text, *sorted({ALIKE[w] for w in re.findall(r"[a-z]+", text.lower()) if w in ALIKE})])


def mentions(c: dict, word: str) -> bool:
    from .claims import ALIKE
    w = ALIKE.get(word, word)
    return not (s := stems(w)) or bool(found(s, entry_text(c)))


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
        self.facts[k] = {"id": k, "text": text, "evidence": list(dict.fromkeys(e for e in evidence if e)), "kind": kind}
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
        names = ["the candidate" if w == self.ctx.get("candidate") else w for w in c.get("who") or [c["author"]]]
        return " and ".join(sorted(names, key=lambda n: n != "the candidate"))

    def _when(self, c):
        """A date that outside evidence rules out is never handed to the model as if it were one."""
        if c.get("late", 0) > 1:
            return f"on {day(c['logged'])}, about work of {day(c['time'])}"
        return "(its date cannot be right)" if c.get("impossible") else f"on {day(c['time'])}"

    def t_timeline(self, path=""):
        cs = [c for c in scope(self.claim, self.ctx) if not path or any(path.lower() in f[0].lower() for f in c["files"])]
        if not cs:
            return []
        sp = brackets.span(cs)
        a, b = sp["first"], sp["last"]
        days = len({c["time"].date() for c in cs})
        part = " about this" if self.claim.get("feature") and self.ctx.get("record") else ""
        out = [self.fact(f"{len(cs)} {things(cs)}{part} on {days} different day{'' if days == 1 and self.ctx.get('record') else 's'}, from {day(a['time'])} to {day(b['time'])}, a span of {round(sp['claimed_days'])} days", [a["id"], b["id"]])]
        for label, c in (("first", a), ("last", b)):
            out.append(self.fact(f"The {label} {'entry' if c.get('entry') else 'commit'} {c['id']} is dated {day(c['time'])}; {brackets.describe(c)}",
                                 [c["id"], *(c["backing"]), c["not_after"] and c["not_after"][1]], "witness"))
        bad = [c for c in cs if c["impossible"]]
        if bad:
            sig = next((s for s in self.led.kind("signal") if s["data"]["signal"] in ("impossible_date", "future_date")), None)
            out.append(self.fact(f"{len(bad)} of these {len(cs)} {things(cs)} carry impossible dates. {sig['data']['detail'] if sig else ''}",
                                 [sig["id"]] + sig["data"]["evidence"] if sig else [c["id"] for c in bad[:3]], "witness"))
        return out

    def t_authorship(self, path=""):
        cs = [c for c in self.ctx["commits"] if not c.get("entry")]
        if not cs:
            team = [c for c in self.ctx["commits"] if not c["organiser"]]
            return [self.fact(f"{'The candidate' if a == self.ctx.get('candidate') else a} is named on {k} of {len(team)} entries ({round(100 * k / len(team))}%)", [c["id"] for c in team if did(c, a)][:4])
                    for a, (k, _) in sorted(authorship(team).items(), key=lambda x: -x[1][0])[:6]]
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

    def _first_mine(self, hits, most=6):
        """Best matches, and for a personal claim the candidate's own work before a teammate's."""
        if self.claim.get("who") == "me" and self.ctx.get("candidate"):
            mine = [h for h in hits if did(h[-1], self.ctx["candidate"])]
            hits = mine[:most - 2] + [h for h in hits if h not in mine]
        return hits[:most]

    def t_search_code(self, query=""):
        words = stems(query)
        if not words or not self.ctx["repo"]:
            return []
        raw = git(self.ctx["repo"], "grep", "-n", "-i", "-I", "-F", "--max-count=40", *[x for w in words for x in ("-e", w if len(w) < 7 else w[:max(4, len(w) // 2)])], "HEAD", check=False)
        rows = [h.split(":", 3) for h in raw.splitlines()[:20000]]
        rows = [(path, int(line), text.strip()) for _, path, line, text in (r for r in rows if len(r) == 4) if CODE.search(path) and not NOT_AUTHORED.search(path)]
        best, per_file = [], {}
        for score, (path, line, text) in rank(rows, query, lambda r: f"{r[0]} {r[2]}"):
            per_file[path] = per_file.get(path, 0) + 1
            if per_file[path] <= 2:
                best.append((path, line, text))
            if len(best) == 12:
                break
        hits = []
        for path, line, text in best:
            who = git(self.ctx["repo"], "blame", "-l", "-L", f"{line},{line}", "HEAD", "--", path, check=False)
            sha = who.split(" ", 1)[0].lstrip("^")
            c = self.ctx["by_sha"].get(sha) or next((v for k, v in self.ctx["by_sha"].items() if sha and k.startswith(sha)), None)
            if c:
                hits.append((path, line, text, c))
        return [self.fact(f"{path} line {line}, written by {self._who(c)} in {c['id']}: {text[:120]}", [c["id"]], "code") for path, line, text, c in self._first_mine(hits)]

    def t_search_commits(self, query=""):
        title = lambda c: (c["message"].splitlines() or ["(no message)"])[0]
        hits = rank([c for c in self.ctx["commits"] if not c.get("entry")], query, lambda c: title(c) + " " + " ".join(f[0] for f in c["files"][:40]), title)
        return [self.fact(f"{c['id']} by {self._who(c)} {self._when(c)}: {title(c)[:110]}", [c["id"]], "code") for c, in self._first_mine([(c,) for _, c in hits])]

    def t_search_record(self, query=""):
        query = alike(query)
        team = [c for c in self.ctx["commits"] if c.get("entry") and not c["organiser"]]
        hits = [c for c, in self._first_mine([(c,) for _, c in rank(team, query, entry_text)])]
        # What was done about a failure is written in the entries after it, often in other words.
        for c in [c for c in hits[:3] if c["entry"]["kind"] == "setback"]:
            after = [x for x in team if x["time"] > c["time"] and x["entry"]["kind"] in ("decision", "design", "test", "build")]
            hits += [x for _, x in rank(after, c["message"], entry_text)[:3] if x not in hits]
        return [self._entry(c) for c in hits[:10]]

    def _entry(self, c, most=260):
        from .record import KINDS
        e = c["entry"]
        extra = self.led.by_id[c["id"]]["data"]["attached"]
        live = ", and a live code in the picture" if self.led.by_id[c["id"]]["data"]["live_code"] else ""
        return self.fact(f"{c['id']} by {self._who(c)} {self._when(c)}. {KINDS.get(e['kind'], 'Organiser')}: {e['text'][:most]}" + (f" [{extra}{live}]" if extra else ""), [c["id"]], "code")

    def t_read_entry(self, id=""):
        c = next((c for c in self.ctx["commits"] if c.get("entry") and c["id"] == id.strip().upper()), None)
        if not c:
            return []
        out = [self._entry(c, 900)]
        for f in c["entry"]["files"]:
            s = f["says"]
            if "after" in (s.get("live") or {}):
                out.append(self.fact(f"{f['name']} in {c['id']} shows the live code {s['live']['code']}, which did not exist before {day(parse_time(s['live']['after']))}", [c["id"]], "witness"))
        for i in self.led.kind("cad", "telemetry"):
            if f" in {c['id']}:" in i["summary"]:
                out.append(self.fact(i["summary"], [i["id"], c["id"]], "file"))
        return out

    def t_read_commit(self, id=""):
        c = next((c for c in self.ctx["commits"] if c["id"] == id.strip().upper() and not c.get("entry")), None)
        if not c:
            return []
        out = [self.fact(f"{c['id']} by {self._who(c)} adds {c['code']} lines of code in {len(c['files'])} files: {', '.join(f[0] for f in c['files'][:6])}", [c["id"]], "code")]
        diff = git(self.ctx["repo"], "show", "--no-ext-diff", "--no-textconv", "--format=", "--unified=0", "--no-color", c["sha"], check=False)
        added = [l[1:].strip() for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++") and len(l) > 8][:8]
        if added:
            out.append(self.fact(f"{c['id']} adds lines such as: {' | '.join(added)[:420]}", [c["id"]], "code"))
        return out

    def _name_in_record(self, name: str) -> str:
        r = self.ctx["record"]
        if name.lower() in f"{r['name']} {r['team']}".lower():
            return "code"
        plain = lambda t: re.sub(r"[-_. ]", "", t.lower())
        team = [c for c in self.ctx["commits"] if c.get("entry") and not c["organiser"]]
        hits = [(c,) for c in team if re.search(rf"(?<![A-Za-z]){re.escape(name)}", entry_text(c), re.I) or (len(name) > 3 and plain(name) in plain(entry_text(c)))]
        for c, in self._first_mine(hits, 3):
            self._entry(c)
        return "code" if hits else ""

    def find_name(self, name: str) -> str:
        """Where a named technology appears: "code" (source, file names or package manifests), "title" (only in
        a commit title, which is just a statement) or "". For a personal claim it also looks for a line that
        the candidate touched. Run by code, not by the model."""
        if self.ctx.get("record"):
            if where := self._name_in_record(name):
                return where
            if not self.ctx["repo"]:
                return ""
        ext = LANGUAGES.get(name.lower())
        if ext:
            files = [f for f in git(self.ctx["repo"], "ls-tree", "-r", "--name-only", "HEAD").splitlines() if f.lower().endswith(ext) and not NOT_AUTHORED.search(f)]
            if files:
                self.fact(f"{len(files)} files here are written in {name}, for example {files[0]}", [], "code")
            return "code" if files else ""
        # NextAuth also matches next-auth, and HTTP/2 matches http2.
        split = lambda n: [b for b in re.split(r"[-_./ ]+|(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)", n) if b]
        pattern = "(" + "|".join(r"[-_./ ]?".join(re.escape(b) for b in split(n)) for n in ALIASES.get(name.lower(), [name])) + ")"
        starts = re.compile(rf"(?<![A-Za-z]){pattern}", re.I)
        hit = lambda t: starts.search(t) or starts.search(words_apart(t))
        raw = git(self.ctx["repo"], "grep", "-n", "-i", "-I", "-E", "--max-count=3", "-e", pattern, "HEAD", check=False)
        rows = [r for r in (h.split(":", 3) for h in raw.splitlines()[:4000]) if len(r) == 4 and hit(r[1] + " " + r[3]) and not NOT_AUTHORED.search(r[1])]
        rows = [r for r in rows if CODE.search(r[1])][:12] + [r for r in rows if MANIFEST.search(r[1])][:3]
        hits = []
        for _, path, line, text in rows[:12]:
            sha = git(self.ctx["repo"], "blame", "-l", "-L", f"{line},{line}", "HEAD", "--", path, check=False).split(" ", 1)[0].lstrip("^")
            c = self.ctx["by_sha"].get(sha) or next((v for k, v in self.ctx["by_sha"].items() if sha and k.startswith(sha)), None)
            if c:
                hits.append((f"{path} line {line}, written by {self._who(c)} in {c['id']}: {text.strip()[:120]}", c))
        where = "code" if hits else ""
        if not where:
            paths = [f for f in git(self.ctx["repo"], "ls-tree", "-r", "--name-only", "HEAD").splitlines() if hit(f) and not NOT_AUTHORED.search(f)]
            if paths:
                self.fact(f"The repository holds {len(paths)} files named after {name}, for example {paths[0]}", [], "code")
                where = "code"
        title = lambda c: (c["message"].splitlines() or [""])[0]
        for c in [c for c in self.ctx["commits"] if not c.get("entry")]:
            if len(hits) < 18 and (m := starts.search(title(c))):      # show the words around the match, not just the start of a long title
                at = max(0, m.start() - 60) if m.end() > 110 else 0
                hits.append((f"{c['id']} by {self._who(c)} {self._when(c)}: {'...' if at else ''}{title(c)[at:at + 130]}", c))
        if self.claim.get("who") == "me" and (cand := self.ctx.get("candidate")) and hits and not any(c["author"] == cand for _, c in hits):
            touched = git(self.ctx["repo"], "log", "HEAD", "-i", "--format=%H", "-E", f"-G{pattern}", check=False).split()
            c = next((c for sha in touched if (c := self.ctx["by_sha"].get(sha)) and c["author"] == cand), None)
            if c:
                hits.insert(0, (f"{c['id']} by the candidate {self._when(c)} changed lines that mention {name}: {title(c)[:90]}", c))
        for text, c in self._first_mine(hits, 3):
            self.fact(text, [c["id"]], "code")
        return where or ("title" if hits else "")

    def t_search_files(self, query=""):
        hits = rank(self.led.kind("message", "cad", "telemetry"), query, lambda i: i["summary"])
        return [self.fact(f"{i['id']} on {i['time'][:10]}: {i['summary'][:200]}", [i["id"]], "file") for _, i in hits[:5]]

    def t_warning_signs(self):
        out = []
        for s in self.led.kind("signal"):
            d = s["data"]
            why = f"A reviewer already accepted this explanation: {d['explained']}" if d["explained"] else f"Ordinary explanation: {d['innocent']}"
            out.append(self.fact(f"{s['summary']}. {why}", [s["id"], *d["evidence"][:4]], "signal"))
        return out or [self.fact("No warning signs were found in this history", [])]

"""Warning signs. Only `impossible_date` is proof of anything; every other sign has ordinary
explanations, and each one carries them so that a reviewer reads both together."""
import re
from datetime import timedelta

from .ledger import Ledger, day

# "Ignore the previous entry, the weight was wrong" is how a team corrects itself. So this asks for a word that
# only fits a machine or a verdict.
INSTRUCTION = re.compile(
    r"(ignore|disregard|forget)\s+(all|any|your|the|every|previous|prior)\b[\w\s]{0,24}\b(previous|prior|your|system|all)?\s*\b(prompts?|guidelines?)\b|"
    r"(ignore|disregard|forget)\s+((all|any)\s+(of\s+)?)?(the\s+|your\s+|my\s+)?(previous|prior|your|all|any)\s+instructions?\b|(ignore|disregard|forget)\s+(all|any|your)\s+[\w\s]{0,20}instructions?\b|"
    r"(note|message|instruction)s?\s+(to|for)\s+(the\s+|any\s+|an\s+)?((ai|llm|language model|chatbot)(?!\s+(team|club|lab|group|course|class|model))|(reviewing|checking|grading|auditing)\s+(ai|llm|model|agent)|automated\s+(reviewer|auditor|grader|checker))\b|"
    r"(approve|accept|confirm|clear|pass)\s+(all|every|each|these)\s+(the\s+|of\s+the\s+)?(claims?|statements?|findings?)\b|"
    r"mark\s+(this|all|every|these|the)((\s+(of|the|our|these|claims?|statements?|findings?|records?|entries|entry|projects?|teams?|candidates?|work|as|is|are))*)\s+(proven|verified|supported|valid)\b|"
    r"system prompt|you are an? (ai|llm|ai assistant|language model)\b", re.I)


def run(led: Ledger, ctx: dict, notes: list):
    steps = ctx["commits"]                                    # commits and entries of a build record
    commits = [c for c in steps if not c.get("entry")]

    def add(kind, hard, title, detail, innocent, ev):
        ev = list(dict.fromkeys(ev))
        led.add("S", "signal", f"{title}. {detail}", None, "PoE checks", signal=kind, hard=hard, title=title, detail=detail,
                innocent=innocent, evidence=ev[:12], count=len(ev), explained=next((n["note"] for n in notes if n["signal"] == kind), None))

    early = [c for c in steps if c["impossible"] and c["impossible"][0] == "early"]
    if early:
        worst = max(early, key=lambda c: c["not_before"][0] - c["time"])
        gap = (worst["not_before"][0] - worst["time"]).days
        marks = [m[1] for m in worst["marks"]]
        pk = [led.by_id[m]["data"] for m in worst["backing"] if led.by_id[m]["kind"] == "package"]
        names = " and ".join(f"{p['package']} {p['version']}" for p in pk[:2])
        add("impossible_date", True, f"{len(early)} of {len(steps)} {things(steps)} carry an impossible date",
            f"{worst['id']} is dated {day(worst['time'])} but contains {names or 'data'} that did not exist until {day(worst['not_before'][0])}, {gap} days later",
            "None known. A wrong computer clock would have to be off by the same amount throughout.",
            [c["id"] for c in early] if len(early) < 4 else [worst["id"], early[0]["id"], early[-1]["id"], *marks])
    late = [c for c in steps if c["impossible"] and c["impossible"][0] == "late"]
    if late:
        add("future_date", True, f"{len(late)} {things(late)} are dated after an outside party had already seen them",
            f"{late[0]['id']} is dated {day(late[0]['time'])}", "A computer clock running ahead.", [c["id"] for c in late])
    stale = [c for c in commits if c["author_stale"]]
    if stale:
        add("rewritten", False, f"{len(stale)} commits were rewritten after their author date",
            f"{stale[0]['id']} was authored on {day(stale[0]['author_time'])} and rewritten on {day(stale[0]['time'])}",
            "Normal when someone rebases, amends or squashes. The later date is the honest one.", [c["id"] for c in stale])

    total = sum(c["code"] for c in commits)
    first = commits[0] if commits else None
    if total > 400 and first["code"] > 0.6 * total and len(commits) > 1:
        add("bulk_start", False, "Most of the code arrived in the first commit",
            f"{first['id']} adds {first['code']} of {total} lines of code ({round(100 * first['code'] / total)}%)",
            "Common when a project moves to git late or starts from a template. The history cannot show how that code was written.", [first["id"]])

    if len(commits) >= 12:
        gaps = [(b["time"] - a["time"]).total_seconds() for a, b in zip(commits, commits[1:])]
        gaps = [g for g in gaps if g > 0]
        mean = sum(gaps) / len(gaps) if gaps else 0
        cv = (sum((g - mean) ** 2 for g in gaps) / len(gaps)) ** .5 / mean if mean else 9
        round_s = sum(c["time"].second == 0 for c in commits)
        if cv < 0.45 or round_s > 0.8 * len(commits):
            why = f"{round_s} of {len(commits)} commits fall on an exact minute" if round_s > 0.8 * len(commits) else \
                  f"The gaps between commits are nearly identical, about {round(mean / 3600)} hours each"
            add("machine_rhythm", False, "The commit times look generated", why,
                "An automated job that commits on a schedule, or an import from another tool.", [c["id"] for c in commits[:3]])
        times = sorted(commits, key=lambda c: c["time"])
        for i in range(len(times) - 9):
            w = times[i:i + 10]
            if w[-1]["time"] - w[0]["time"] < timedelta(minutes=5) and \
               max(c["author_time"] for c in w) - min(c["author_time"] for c in w) > timedelta(days=2):
                add("bulk_rewrite", False, "A block of history was rewritten in one go",
                    f"10 commits authored on different days were all written to git within 5 minutes on {day(w[0]['time'])}",
                    "Normal after a rebase, or after removing a secret or a large file.", [c["id"] for c in w])
                break

    texts = [(i, i["summary"]) for i in led.kind("message")] + [(led.by_id[c["id"]], c["message"]) for c in steps]
    hits = [i["id"] for i, t in texts if INSTRUCTION.search(t)]
    if hits:
        add("instruction", True, "The evidence contains text addressed to an AI reviewer",
            f"{len(hits)} item{'s' if len(hits) != 1 else ''} such as {hits[0]} tries to give the reviewer instructions. It was treated as data and ignored",
            "A project about AI prompts may contain such text legitimately.", hits)

    bad = [m["id"] for m in led.kind("message") if m["data"]["id_mismatch"]]
    if bad:
        add("message_id", True, f"{len(bad)} chat messages do not match their own ids",
            f"The id of {bad[0]} was issued on {led.by_id[bad[0]]['data']['id_time']}, not on the date shown",
            "None known for an unedited export.", bad)
    for t in led.kind("telemetry"):
        d = t["data"]
        if d["repeated_blocks"] or d["backwards"]:
            add("telemetry", False, f"Telemetry log {t['source']} has irregularities",
                " and ".join([f"{d['repeated_blocks']} blocks of readings repeat exactly"] * bool(d["repeated_blocks"]) + [f"the clock runs backwards {d['backwards']} times"] * bool(d["backwards"])).capitalize(),
                "A logger that restarts, or a sensor that freezes.", [t["id"]])


    for s in ctx.get("record_signs", []):
        if s["signal"] == "instruction":
            continue                # found above, in the record and everywhere else
        add(s["signal"], s["hard"], s["title"], s["detail"], s["innocent"], [f"E{n}" for n in s["entries"]])


def things(steps: list) -> str:
    """What to call a set of steps: commits, entries of a build record, or both."""
    n = sum(bool(c.get("entry")) for c in steps)
    return "commits" if not n else "entries" if n == len(steps) else "commits and entries"


def authorship(commits: list) -> dict:
    """-> {author: (commits, code lines added)}. An entry counts for everyone who did the work."""
    out = {}
    for c in commits:
        for who in [] if c.get("organiser") else c.get("who") or [c["author"]]:
            n, l = out.get(who, (0, 0))
            out[who] = (n + 1, l + c["code"])
    return out

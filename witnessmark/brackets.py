"""The core idea: do not trust a commit's date, bracket it.

A commit contains the hash of its parents. So
  * a child is always younger than its parent: "not before" limits flow DOWN to descendants;
  * a parent always existed by the time its child did: "not after" limits flow UP to ancestors.
A handful of outside witnesses can therefore bound a whole history.
"""
from datetime import datetime, timedelta

from .ledger import UTC, day

# One registry entry can mislead (a republished name, a private mirror), so a package limit counts
# only when a second, different package confirms it. GitHub and Bitcoin times stand on their own.

TOLERANCE = timedelta(hours=24)   # wrong clocks and wrong time zones are not fraud


def compute(ctx: dict, now: datetime | None = None):
    now = now or datetime.now(UTC)
    commits, by_sha = ctx["commits"], ctx["by_sha"]
    for c in commits:                                   # parents come first
        marks = list(ctx["before"].get(c["sha"], []))
        for p in c["parents"]:
            marks += by_sha.get(p, {}).get("marks", [])
        c["marks"] = _newest(marks)
        # An entry written up later says nothing about how early the work was, only how late.
        c["not_before"], c["backing"] = (None, []) if c.get("late") else _confirmed(c["marks"])
    for c in commits:
        c["not_after"] = min(ctx["after"].get(c["sha"], []), default=None, key=lambda x: x[0])
    for c in reversed(commits):                         # children come first
        if c["not_after"]:
            for p in c["parents"]:
                q = by_sha.get(p)
                if q and (q["not_after"] is None or c["not_after"][0] < q["not_after"][0]):
                    q["not_after"] = c["not_after"]
    for c in commits:
        nb, na, t = c["not_before"], c["not_after"], c["time"]
        c["impossible"] = None
        if nb and t < nb[0] - TOLERANCE:
            c["impossible"] = ("early", nb[1])          # dated before something it contains existed
        elif (na and t > na[0] + TOLERANCE) or t > now + TOLERANCE:
            c["impossible"] = ("late", na[1] if na else None)
        # Rebasing keeps the author date but rewrites the content, so this alone proves nothing.
        c["author_stale"] = bool(nb and not c["impossible"] and c["author_time"] < nb[0] - TOLERANCE)
    ctx["now"] = now


def _newest(marks):
    """The newest mark from each of the top sources; older ones can never become the limit."""
    best = {}
    for m in marks:
        if m[2] not in best or m[0] > best[m[2]][0]:
            best[m[2]] = m
    ranked = sorted(best.values(), key=lambda m: m[0], reverse=True)
    weak = [m for m in ranked if not m[2].startswith("*")][:3]
    return weak + [m for m in ranked if m[2].startswith("*")][:1]


def _confirmed(marks):
    """-> (limit, ids of the marks behind it)"""
    weak = [m for m in marks if not m[2].startswith("*")]
    options = [(m, [m[1]]) for m in marks if m[2].startswith("*")]
    if len(weak) > 1:
        options.append((weak[1], [weak[1][1], weak[0][1]]))
    return max(options, key=lambda o: o[0][0]) if options else (None, [])


def span(commits: list) -> dict:
    """What the record says, and what outside evidence allows, for a set of commits."""
    first = min(commits, key=lambda c: c["time"])
    last = max(commits, key=lambda c: c["time"])
    out = {"first": first, "last": last, "claimed_days": (last["time"] - first["time"]).total_seconds() / 86400,
           "min_days": 0.0, "max_days": None}
    if last["not_before"] and first["not_after"]:
        out["min_days"] = max(0.0, (last["not_before"][0] - first["not_after"][0]).total_seconds() / 86400)
    if last["not_after"] and first["not_before"]:
        out["max_days"] = max(0.0, (last["not_after"][0] - first["not_before"][0]).total_seconds() / 86400)
    return out


def describe(c: dict) -> str:
    nb, na = c["not_before"], c["not_after"]
    if nb and na and c.get("entry") and day(nb[0]) == day(na[0]):
        return "outside evidence confirms that day"
    if nb and na:
        return f"outside evidence places it between {day(nb[0])} and {day(na[0])}"
    if nb:
        return f"outside evidence places it no earlier than {day(nb[0])}"
    if na:
        return f"outside evidence places it no later than {day(na[0])}"
    return "no outside evidence bounds its date"

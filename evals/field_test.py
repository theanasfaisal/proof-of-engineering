"""Two questions about the date check, asked of real public repositories. No model is involved.

  1. False accusations: in an untouched history, how many commits are called impossible?
  2. Detection: if the same history had been backdated by N days, would the repository be caught?
     The shift is applied in memory, and GitHub's records are dropped, as if it had just been pushed.

    python evals/field_test.py
"""
import json
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from witnessmark import brackets, collect  # noqa: E402
from witnessmark.ledger import Ledger  # noqa: E402

REPOS = ["encode/httpx", "pallets/flask", "simonw/datasette-lite", "shadcn-ui/taxonomy", "mckaywrigley/chatbot-ui", "tiangolo/asyncer",
 "karpathy/llm-council", "Zackriya-Solutions/meeting-minutes", "future-agi/traceAI", "future-agi/ai-evaluation"]
SHIFTS = [7, 30, 90, 180]


def main():
    rows = []
    for slug in REPOS:
        led = Ledger()
        try:
            repo, name = collect.open_repo(slug)
            ctx = collect.collect_git(led, repo)
            collect.collect_pins(led, ctx)
            collect.collect_github(led, ctx, name)
        except ValueError as e:
            print(slug, "skipped:", e)
            continue
        cs = ctx["commits"]
        brackets.compute(ctx)
        row = {"repo": slug, "commits": len(cs), "bounded": sum(bool(c["not_before"]) for c in cs), "falsely_accused": sum(bool(c["impossible"]) for c in cs), "caught": {}}
        ctx["after"], real = {}, [c["time"] for c in cs]
        for s in SHIFTS:
            for c, t in zip(cs, real):
                c["time"] = t - timedelta(days=s)
            brackets.compute(ctx)
            row["caught"][str(s)] = sum(bool(c["impossible"]) for c in cs)
        rows.append(row)
        print(f"{slug:38} {len(cs):5} commits  accused {row['falsely_accused']}  flagged if backdated: " + "  ".join(f"{s}d {n}" for s, n in row["caught"].items()), flush=True)
    total = sum(r["commits"] for r in rows)
    out = {"repos": rows, "commits": total, "falsely_accused": sum(r["falsely_accused"] for r in rows),
           "repos_caught": {str(s): sum(r["caught"][str(s)] > 0 for r in rows) for s in SHIFTS}}
    (ROOT / "evals" / "field_test.json").write_text(json.dumps(out, indent=1), encoding="utf8")
    print(json.dumps({k: v for k, v in out.items() if k != "repos"}))


if __name__ == "__main__":
    main()

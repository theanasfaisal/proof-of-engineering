"""Turns saved eval results into evals/REPORT.md. Numbers come from the files, never from memory."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = ["raw", "v1", "v2", "v3", "final"]
NAMES = {"raw": "Model alone, no checks", "v1": "First version", "v2": "Second version", "v3": "Third version", "final": "Current version"}
ROWS = [("correct", "Claims judged correctly", True), ("false_clearances", "Untrue claims approved", False), ("false_accusations", "True claims called untrue", False),
        ("missed_or_merged", "Claims missed or merged into another", False), ("findings_with_stray_numbers", "Findings stating a number not in their sources", False),
        ("findings_with_invented_citations", "Findings citing a source that does not exist", False), ("findings_without_evidence", "Verdicts with no source", False),
        ("drafts_rejected_by_checker", "Drafts the checker sent back", None), ("faithfulness_mean", "Future AGI faithfulness, mean", True)]


def load():
    return {n: json.loads((HERE / "results" / f"{n}.json").read_text(encoding="utf8")) for n in ORDER if (HERE / "results" / f"{n}.json").exists()}


def build():
    res, ft = load(), json.loads((HERE / "field_test.json").read_text(encoding="utf8"))
    names = list(res)
    first = res[names[0]]["summary"]
    L = ["# Eval results", "", f"{first['claims']} labelled claims in {len(res[names[0]]['cases'])} statements, over four sample histories with known truth and four real public repositories. Model: {res[names[0]]['model'].replace('witnessmark-', '')}, running locally.",
         "Rebuild with `python evals/run.py --name final` and `python evals/run.py --report`.", "", "| | " + " | ".join(NAMES[n] for n in names) + " |", "|---|" + "---:|" * len(names)]
    for k, label, _ in ROWS:
        L.append(f"| {label} | " + " | ".join(f"{res[n]['summary'][k]}" + (f" of {res[n]['summary']['claims']}" if k == "correct" else "") for n in names) + " |")
    last = res[names[-1]]
    wrong = [(c["id"], x) for c in last["cases"] for x in c["claims"] if not x["pass"]]
    L += ["", f"## What the {NAMES[names[-1]].lower()} still gets wrong", ""]
    L += [f"- **{i}**, \"{x['about']}\": expected {' or '.join(x['ok'])}, got {x['got']}." for i, x in wrong] or ["Nothing in this set. The set is small, so expect errors outside it."]
    L += ["", "## Field test of the date check", "", "Real repositories that pin package versions, full history up to 4,000 commits. No model involved. Rebuild with `python evals/field_test.py`.", "",
          "| Repository | Commits | Wrongly flagged | Flagged if backdated 7 days | 30 days | 90 days | 180 days |", "|---|---:|---:|---:|---:|---:|---:|"]
    L += [f"| {r['repo']} | {r['commits']} | {r['falsely_accused']} | " + " | ".join(str(r["caught"][s]) for s in ("7", "30", "90", "180")) + " |" for r in ft["repos"]]
    L += ["", f"Across {ft['commits']:,} real commits, {ft['falsely_accused']} were wrongly flagged. Backdated by 7 days, {ft['repos_caught']['7']} of {len(ft['repos'])} repositories would have been caught.",
          "", "These repositories were chosen because they pin versions. A repository with no lockfile gives the date check nothing to work with, and the report then says \"consistent, not proven\"."]
    (HERE / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf8")
    print("\n".join(L))


if __name__ == "__main__":
    build()

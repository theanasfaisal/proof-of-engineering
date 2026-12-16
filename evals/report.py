"""Turns saved eval results into evals/REPORT.md and the table in the README.
Numbers come from the result files, never from memory."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = {"raw": "Model alone", "v1": "First version", "v2": "Second version", "v3": "Current version", "final": "Your run"}
HELD = {"heldout-raw": "Model alone", "heldout-v3": "Current version"}
ROWS = [("correct", "Claims judged correctly"), ("false_clearances", "Untrue claims approved"), ("false_accusations", "True claims called untrue"),
        ("missed_or_merged", "Claims missed or merged into another"), ("findings_with_stray_numbers", "Findings stating a number not in their sources"),
        ("findings_with_invented_citations", "Findings citing a source that does not exist"), ("findings_without_evidence", "Verdicts with no source"),
        ("drafts_rejected_by_checker", "Drafts the checker sent back"), ("faithfulness_mean", "Future AGI faithfulness, mean")]


def load(names):
    path = lambda n: HERE / "results" / f"{n}.json"
    return {n: json.loads(path(n).read_text(encoding="utf8")) for n in names if path(n).exists()}


def table(res, names, rows=ROWS):
    out = ["| | " + " | ".join(names[n] for n in res) + " |", "|---|" + "---:|" * len(res)]
    for k, label in rows:
        out.append(f"| {label} | " + " | ".join(str(r["summary"][k]) + (f" of {r['summary']['claims']}" if k == "correct" else "") for r in res.values()) + " |")
    return out


def wrong(run):
    out = [f"- **{c['id']}**, \"{x['about']}\": expected {' or '.join(x['ok'])}, got {x['got']}." for c in run["cases"] for x in c["claims"] if not x["pass"]]
    return out or ["Nothing in this set. The set is small, so expect errors outside it."]


def build():
    res, held, ft = load(NAMES), load(HELD), json.loads((HERE / "field_test.json").read_text(encoding="utf8"))
    last, n = list(res.values())[-1], len(list(res.values())[-1]["cases"])
    model = last["model"].replace("witnessmark-", "")
    L = ["# Eval results", "", f"Model: {model}, running locally on a laptop. \"Model alone\" is the same model with the same tools and evidence, and every check switched off.",
         "", "## Development set", "", f"{last['summary']['claims']} labelled claims in {n} statements, over four sample histories with known truth and four real public repositories. "
         "We fixed the agent by reading its failures on this set, so the last column is flattered by that.", "", *table(res, NAMES), "", "Still wrong in the current version:", "", *wrong(last)]
    if held:
        h = list(held.values())[-1]
        L += ["", "## Held-out set", "", f"{h['summary']['claims']} labelled claims in {len(h['cases'])} statements ([heldout.json](heldout.json)). They were written and committed before the current version was finished, "
              "labelled from `git` directly, and run once. Nothing was changed after seeing the result.", "", *table(held, HELD), "", "Wrong in the current version:", "", *wrong(h)]
    L += ["", "## Field test of the date check", "", "Real repositories that pin package versions, full history up to 4,000 commits. No model involved. Rebuild with `python evals/field_test.py`.", "",
          "| Repository | Commits | Wrongly flagged | Flagged if backdated 7 days | 30 days | 90 days | 180 days |", "|---|---:|---:|---:|---:|---:|---:|"]
    L += [f"| {r['repo']} | {r['commits']} | {r['falsely_accused']} | " + " | ".join(str(r["caught"][s]) for s in ("7", "30", "90", "180")) + " |" for r in ft["repos"]]
    L += ["", f"Across {ft['commits']:,} real commits, {ft['falsely_accused']} were wrongly flagged. Backdated by 7 days, {ft['repos_caught']['7']} of {len(ft['repos'])} repositories would have been caught.",
          "", "These repositories were chosen because they pin versions. A repository with no lockfile gives the date check nothing to work with, and the report then says \"consistent, not proven\".",
          "", "## Limits of these numbers", "", "1. The same people wrote the agent and the labels.", "2. The sets are small. One claim is worth about 2 to 3 points.",
          "3. One run per version. The model runs at temperature 0, but local inference is not perfectly repeatable.", "4. One model. A larger one may do better alone, and may need fewer corrections.",
          "", "Rebuild this file with `python evals/run.py --report`."]
    (HERE / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf8", newline="\n")

    readme = HERE.parent / "README.md"
    text, a, b = readme.read_text(encoding="utf8"), "<!-- results:start -->", "<!-- results:end -->"
    both = {k: v for k, v in {"raw": res.get("raw"), "v3": last, **held}.items() if v}
    heads = {"raw": "Development set, model alone", "v3": "Development set, Witnessmark", "heldout-raw": "Held-out set, model alone", "heldout-v3": "Held-out set, Witnessmark"}
    block = "\n".join([f"Both columns of each pair use the same model ({model}, on a laptop) with the same tools. The only difference is the checking.", "", *table(both, heads, ROWS[:6])])
    readme.write_text(text[:text.index(a) + len(a)] + "\n" + block + "\n" + text[text.index(b):], encoding="utf8", newline="\n")
    print("\n".join(L))


if __name__ == "__main__":
    build()

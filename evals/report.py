"""Turns saved eval results into evals/REPORT.md and the table in the README.
Numbers come from the result files, never from memory."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETS = [
    ("y", "Build records, second test by a separate AI agent", "heldout_y.json", {"recordsy-raw": "Model alone", "recordsy": "PoE, blind", "recordsy2": "Current"},
     "Written by the same separate AI agent after the fixes that followed its first test. It was again told not to read our code or any result, and it heard nothing about how the first test went. We committed the agent before the test file and ran it once. We then fixed the misses that were plain mistakes in reading a sentence, which gives the last column."),
    ("x", "Build records, first test by a separate AI agent", "heldout_x.json", {"recordsx-raw": "Model alone", "recordsx": "PoE, blind", "recordsx-named-raw": "Model alone, with names", "recordsx-named": "PoE, with names", "recordsx2": "Current"},
     "Three new records and the statements about them, written by a separate AI agent that was told not to read our code, our earlier tests or any result. We committed the agent before the test file and ran it once. Our test runner did not pass on who was speaking, so the first two columns carry that fault, and they are the ones we count. \"With names\" is the same committed agent with only that fault fixed. The last column came after we had studied the misses."),
    ("r", "Build records, test written by us", "heldout_records.json", {"records1-raw": "Model alone", "records1": "PoE, blind", "records3": "Current"},
     "Ten statements about two invented teams whose records were made for this test. They were written after the agent had been tuned on our sample records, and committed before the last two rounds of fixes and before the agent ever ran on them. It then ran on them once. Its three misses were studied afterwards, so the last column is not a blind result."),
    ("dev", "Development set", "cases.json", {"raw": "Model alone", "v1": "Version 1", "v2": "Version 2", "v3": "Version 3", "v6": "Current", "final": "Your run"},
     "Four sample histories with known truth and four real public repositories. The agent was improved by reading its failures here, so its own score here proves little."),
    ("a", "First held-out set", "heldout.json", {"heldout-raw": "Model alone", "heldout-v3": "Version 3, blind", "heldout-v6": "Current"},
     "Written and committed before version 3 was finished. Version 3 ran on it once and did no better than the same model with the checks off. We then fixed what it exposed, so the last column is not a blind result."),
    ("b", "Second held-out set", "heldout2.json", {"heldout2-raw": "Model alone", "heldout2-v4": "Version 4, blind", "heldout2-v6": "Current"},
     "Written and committed before any of the fixes that followed the first held-out set. Version 4 ran on it once. Its two misses were fixed afterwards, which gives the last column."),
]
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
    ft, got = json.loads((HERE / "field_test.json").read_text(encoding="utf8")), {}
    for key, title, file, names, note in SETS:
        got[key] = load(names)
    model = next(r["model"] for r in got["dev"].values()).removeprefix("witnessmark-").removeprefix("poe-")
    L = ["# Eval results", "", f"Model: {model}, running locally on a laptop. \"Model alone\" is the same model with the same evidence and tools, and the checks switched off. "
         "Statements, labels and raw results are in this folder."]
    for key, title, file, names, note in sorted(SETS, key=lambda s: "yxrbad".index(s[0][0])):
        res = got[key]
        if not res:
            continue
        last = list(res.values())[-1]
        L += ["", f"## {title}", "", f"{last['summary']['claims']} labelled claims in {len(last['cases'])} statements ([{file}]({file})). {note}", "", *table(res, names), "", "Wrong in the last column:", "", *wrong(last)]
    L += ["", "## Field test of the date check", "", "Real repositories that pin package versions, full history. No model involved. Rebuild with `python evals/field_test.py`.", "",
          "| Repository | Commits | Wrongly flagged | Flagged if backdated 7 days | 30 days | 90 days | 180 days |", "|---|---:|---:|---:|---:|---:|---:|"]
    L += [f"| {r['repo']} | {r['commits']} | {r['falsely_accused']} | " + " | ".join(str(r["caught"][s]) for s in ("7", "30", "90", "180")) + " |" for r in ft["repos"]]
    L += ["", f"Across {ft['commits']:,} real commits, {ft['falsely_accused']} were wrongly flagged. Backdated by 7 days, {ft['repos_caught']['7']} of {len(ft['repos'])} repositories would have been caught.",
          "", "These repositories were chosen because they pin versions. A repository with no lockfile gives the date check nothing to work with, and the report then says \"consistent, not proven\".",
          "", "## Limits of these numbers", "", "1. We wrote the agent and most of the labels. A separate AI agent wrote the two outside tests, with its own labels.", "2. The sets are small. One claim is worth about 2 to 3 points.",
          "3. One run per version. The model runs at temperature 0, but local inference is not perfectly repeatable.", "4. One model. A larger one may do better alone, and may need fewer corrections.",
          "", "Rebuild this file with `python evals/run.py --report`."]
    (HERE / "REPORT.md").write_text("\n".join(L) + "\n", encoding="utf8", newline="\n")

    readme = HERE.parent / "README.md"
    text, a, b = readme.read_text(encoding="utf8"), "<!-- results:start -->", "<!-- results:end -->"
    rows, sums = ["| Blind test, each run once | Claims | Right: model alone | Right: PoE | Untrue claims approved: model alone | PoE | True claims called untrue: model alone | PoE |", "|---|" + "---:|" * 7], [0] * 7
    for key, label, alone, poe in (("a", "1. GitHub repositories, version 3", "heldout-raw", "heldout-v3"), ("b", "2. GitHub repositories, version 4", "heldout2-raw", "heldout2-v4"), ("r", "3. Build records", "records1-raw", "records1"),
                                   ("x", "4. Build records, written by a separate AI agent", "recordsx-raw", "recordsx"), ("y", "5. Build records, written by the same separate agent after the fixes", "recordsy-raw", "recordsy")):
        if alone in got[key] and poe in got[key]:
            one, two = got[key][alone]["summary"], got[key][poe]["summary"]
            n = [two["claims"], one["correct"], two["correct"], one["false_clearances"], two["false_clearances"], one["false_accusations"], two["false_accusations"]]
            rows.append(f"| {label} | " + " | ".join(map(str, n)) + " |")
            sums = [x + y for x, y in zip(sums, n)] if key != "a" else sums
    block = "\n".join(rows + ["| **All since the first** | " + " | ".join(f"**{x}**" for x in sums) + " |"])
    readme.write_text(text[:text.index(a) + len(a)] + "\n" + block + "\n" + text[text.index(b):], encoding="utf8", newline="\n")
    print("\n".join(L))


if __name__ == "__main__":
    build()

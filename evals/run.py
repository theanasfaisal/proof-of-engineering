"""Runs the agent over evals/cases.json and scores it.

    python evals/run.py --name v2                 the full agent
    python evals/run.py --name raw --no-checker   the same model with every check switched off
    python evals/run.py --report                  rebuild evals/REPORT.md from saved results
"""
import argparse
import json
import os
import statistics
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, os.environ.get("WM_SRC", str(ROOT)))      # WM_SRC runs a frozen older version
OUT = ROOT / "evals" / "results"


def score_case(case, result, checker):
    rows, fs = [], result["findings"]
    for e in case["expect"]:
        hits = [f for f in fs if e["about"] in f["quote"].lower()]
        best = next((f for f in hits if f["kind"] == e["kind"]), None)
        # A claim only counts as checked if the agent treated it as the right kind of claim.
        rows.append({"about": e["about"], "kind": e["kind"], "ok": e["ok"], "got": best["verdict"] if best else "missed",
                     "merged_into": hits[0]["quote"] if hits and not best else None,
                     "pass": bool(best and best["verdict"] in e["ok"]) or (not best and e.get("optional", False)),
                     "false_accusation": bool(best and best["verdict"] == "contradicted" and "contradicted" not in e["ok"]),
                     "false_clearance": bool(best and best["verdict"] in ("proven", "consistent") and not {"proven", "consistent"} & set(e["ok"])),
                     "explanation": best["explanation"] if best else None})
    shipped = []
    for f in fs:
        facts = {x["id"]: x for x in f["facts"]}
        cited = [facts[c] for c in f["citations"] if c in facts]
        allowed = " ".join(x["text"] for x in cited) + " " + f["quote"] + " " + (f.get("basis") or "") + " " + " ".join(str(int(v)) if isinstance(v, float) else str(v) for v in (f.get("read_as") or {}).values())
        shipped.append({"quote": f["quote"], "verdict": f["verdict"], "ghost": [c for c in f["citations"] if c not in facts],
                        "stray": sorted(checker.numbers(f["explanation"]) - checker.numbers(allowed)),
                        "uncited": f["verdict"] in ("proven", "consistent", "contradicted") and not cited,
                        "rejections": len(f["rejected"]), "written_by": f["written_by"],
                        "faithfulness": checker.faithfulness(f["explanation"], cited) if cited else None})
    return rows, shipped


def run(name, check, only=None, cases_file="cases.json"):
    from witnessmark import agent, checker
    cases = [c for c in json.loads((ROOT / "evals" / cases_file).read_text(encoding="utf8")) if not only or c["id"] in only]
    if any(c.get("record") for c in cases):
        from records import build
        build()
    part = ROOT / "data" / f"eval-{name}.partial.json"      # an interrupted run picks up where it stopped
    done, prepared = json.loads(part.read_text(encoding="utf8")) if part.exists() and not only else [], {}
    for c in cases:
        if c["id"] in {d["id"] for d in done}:
            continue
        rid = c.get("record")
        src = c.get("source") or ""
        src = str(ROOT / src) if src.startswith("demo/") else src
        key = (src, c.get("files"), rid)
        files = ROOT / c["files"] if c.get("files") else None
        if key not in prepared:
            prepared[key] = agent.intake(src, files, lambda e: None, **({"record": rid} if rid else {}))
        t = time.time()
        r = agent.audit(src, c["statement"], c["candidate"], files, check=check, prepared=prepared[key])
        rows, shipped = score_case(c, r, checker)
        done.append({"id": c["id"], "why": c["why"], "seconds": round(time.time() - t), "trace": r["trace"], "claims": rows, "findings": shipped})
        print(f"{c['id']:24} {sum(x['pass'] for x in rows)}/{len(rows)}  " + "  ".join(f"{x['about']}={x['got']}" for x in rows if not x["pass"]), flush=True)
        if not only:
            part.write_text(json.dumps(done, ensure_ascii=False), encoding="utf8")
    from witnessmark.llm import model as current
    res = {"name": name, "checker": check, "model": current(), "cases_file": cases_file, "summary": summary(done), "cases": done}
    OUT.mkdir(exist_ok=True)
    if not only:
        (OUT / f"{name}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf8")
        part.unlink(missing_ok=True)
    print(json.dumps(res["summary"], indent=1))


def summary(done):
    rows = [x for c in done for x in c["claims"]]
    ship = [x for c in done for x in c["findings"]]
    scores = [x["faithfulness"] for x in ship if x["faithfulness"] is not None]
    return {"claims": len(rows), "correct": sum(x["pass"] for x in rows), "missed_or_merged": sum(x["got"] == "missed" and not x["pass"] for x in rows),
            "false_accusations": sum(x["false_accusation"] for x in rows), "false_clearances": sum(x["false_clearance"] for x in rows),
            "findings": len(ship), "findings_with_invented_citations": sum(bool(x["ghost"]) for x in ship),
            "findings_with_stray_numbers": sum(bool(x["stray"]) for x in ship), "findings_without_evidence": sum(x["uncited"] for x in ship),
            "drafts_rejected_by_checker": sum(x["rejections"] for x in ship), "written_by_rules_after_retries": sum(x["written_by"] == "rules" and x["verdict"] != "out_of_scope" for x in ship),
            "faithfulness_mean": round(statistics.mean(scores), 2) if scores else None, "seconds": sum(c["seconds"] for c in done)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="latest")
    ap.add_argument("--no-checker", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--cases", default="cases.json", help="heldout.json holds statements written after the agent was frozen")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.report:
        from report import build
        build()
    else:
        run(a.name, not a.no_checker, a.only, a.cases)

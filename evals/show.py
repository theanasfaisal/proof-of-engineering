"""Print what the agent did for one claim, from the saved traces: python evals/show.py "map projection" """
import glob
import json
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent.parent)
word, width = sys.argv[1].lower(), int(sys.argv[2]) if len(sys.argv) > 2 else 600
for path in sorted(glob.glob("data/traces/*.jsonl"), key=os.path.getmtime, reverse=True):
    spans = sorted((json.loads(line) for line in open(path, encoding="utf8")), key=lambda s: s["start"])
    top = next((s for s in spans if s["name"].startswith("claim ") and word in s["name"].lower()), None)
    if not top:
        continue
    print(path, "|", top["name"])
    for s in spans:
        a = s["attributes"]
        if s["parent"] == top["id"] and a.get("gen_ai.span.kind") != "LLM":
            print(f"\n{a.get('gen_ai.span.kind')} {s['name']}\n  in:  {str(a.get('input.value'))[:width]}\n  out: {str(a.get('output.value'))[:width]}")
    break

"""Command line: python -m witnessmark <command>"""
import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(prog="witnessmark", description="Proof of Engineering (PoE). Checks engineering claims against evidence the claimant cannot forge.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="start the reviewer app")
    s.add_argument("--port", type=int, default=8200)
    s.add_argument("--host", default="127.0.0.1")
    a = sub.add_parser("audit", help="check a statement from the command line")
    a.add_argument("source", help="GitHub URL, owner/name or local folder")
    a.add_argument("statement")
    a.add_argument("--candidate", help="author key, such as 'Author A'")
    a.add_argument("--files", type=Path)
    for name, text in (("hook", "install the commit hooks in a repository"), ("stamp", "anchor the current commit in Bitcoin"), ("upgrade", "fetch finished Bitcoin proofs")):
        sub.add_parser(name, help=text).add_argument("repo", type=Path, nargs="?", default=Path("."))
    sub.add_parser("mark", help="(used by the hook)").add_argument("file", type=Path)
    sub.add_parser("verify", help="verify a sealed report").add_argument("file", type=Path)
    x = ap.parse_args()

    if x.cmd == "serve":
        import uvicorn
        from . import config
        print(f"Proof of Engineering (PoE) on http://{x.host}:{x.port}. " + ("Public host: every private record needs its key." if config.PUBLIC else "For this machine only. Set WM_PUBLIC=1 before you put it on a network."))
        uvicorn.run("witnessmark.server:app", host=x.host, port=x.port, log_level="warning")
    elif x.cmd == "audit":
        from . import agent
        r = agent.audit(x.source, x.statement, x.candidate, x.files, lambda e: print("..", e["text"], file=sys.stderr) if e["type"] == "progress" else None)
        for s in r["overview"]["signals"]:
            print(f"! {s['title']}. {s['detail']}")
        for f in r["findings"]:
            print(f"\n[{f['verdict']}] {f['quote']}\n  {f['explanation']}")
    elif x.cmd == "verify":
        from . import seal
        r = seal.verify(json.loads(x.file.read_text(encoding="utf8")))
        print(json.dumps(r, indent=1))
        sys.exit(0 if r["ok"] else 1)
    else:
        from . import hook
        {"hook": lambda: hook.install(x.repo.resolve()), "stamp": lambda: hook.stamp(x.repo.resolve()),
         "upgrade": lambda: hook.upgrade(x.repo.resolve()), "mark": lambda: hook.mark(x.file)}[x.cmd]()


if __name__ == "__main__":
    main()

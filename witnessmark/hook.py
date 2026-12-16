"""Prove work as it happens, so there is nothing to dispute later.

`python -m witnessmark hook` installs two git hooks in a repository:

  prepare-commit-msg  writes the newest Bitcoin block hash into the message. Nobody can know a block
                      hash before it is mined, so the commit must be younger than that block.
  post-commit         sends the commit's hash to the OpenTimestamps calendars, which anchor it in
                      Bitcoin. The commit must be older than that block.

Together they pin each commit to a window of a few hours. Both fail silently when offline: a hook
must never stop anyone from committing.
"""
import re
import stat
import subprocess
import sys
from pathlib import Path

from . import ots
from .config import ROOT


def install(repo: Path):
    hooks = repo / ".git" / "hooks"
    if not hooks.exists():
        raise SystemExit("That folder is not a git repository.")
    py, root = Path(sys.executable).as_posix(), ROOT.as_posix()
    for name, body in {
        "prepare-commit-msg": f'PYTHONPATH="{root}" "{py}" -m witnessmark mark "$1" >/dev/null 2>&1 || true\n',
        "post-commit": f'PYTHONPATH="{root}" "{py}" -m witnessmark stamp "$(git rev-parse --show-toplevel)" >/dev/null 2>&1 || true\n',
    }.items():
        f = hooks / name
        if f.exists() and "witnessmark" not in f.read_text(encoding="utf8", errors="replace"):
            raise SystemExit(f"{f} already exists. Add this line to it yourself:\n  {body}")
        f.write_text("#!/bin/sh\n" + body, encoding="utf8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    print(f"Installed. Every commit in {repo} will now be bracketed by Bitcoin blocks.")


def mark(msg_file: Path):
    text = msg_file.read_text(encoding="utf8")
    t = ots.tip()
    if not t or "Witness-Block:" in text:
        return
    body = re.split(r"(?m)^# ", text, maxsplit=1)
    head = body[0].rstrip()
    sep = "\n" if re.search(r"(?m)^[A-Z][\w-]+: .+\Z", head) and "\n\n" in head else "\n\n"
    msg_file.write_text(f"{head}{sep}Witness-Block: {t[0]} {t[1]}\n" + ("\n# " + body[1] if len(body) > 1 else ""), encoding="utf8", newline="\n")


def stamp(repo: Path):
    sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    d = repo / ".witnessmark" / "stamps"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{sha}.ots").write_bytes(ots.stamp(ots.commit_digest(sha)))
    print(f"Stamped {sha[:10]}")


def upgrade(repo: Path):
    n = done = 0
    for f in sorted((repo / ".witnessmark" / "stamps").glob("*.ots")):
        old = f.read_bytes()
        new = ots.upgrade(old)
        if new != old:
            f.write_bytes(new)
        n += 1
        done += ots.check(new, ots.commit_digest(f.stem))["confirmed"]
    print(f"{done} of {n} commit stamps are confirmed in Bitcoin.")

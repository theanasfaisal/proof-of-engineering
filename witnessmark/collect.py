"""Collectors. Each one turns raw engineering exhaust into ledger items; none of them judge."""
import csv
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import files, net, registry
from .config import DATA
from .ledger import UTC, Ledger, day, iso, parse_time
from .net import get_json

MAX_COMMITS = 20000
MAX_LOOKUPS = 160
PINS_PER_COMMIT = 14
CODE = re.compile(r"\.(py|js|jsx|ts|tsx|c|cc|cpp|h|hpp|ino|rs|go|java|kt|swift|rb|php|cs|m|sql|html|css|scss|vue|svelte|sh|lua|dart|scala|jl|v|sv|vhd)$", re.I)
NOT_AUTHORED = re.compile(r"(^|/)(node_modules|vendor|dist|build|third_party)/|(-lock\.json|\.lock|\.min\.(js|css)|\.svg|\.map)$")


def git(repo, *args, check=True) -> str:
    # -c protections: an audited repository is untrusted input.
    r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "log.showSignature=false",
                        "-C", str(repo), *args], capture_output=True, timeout=600)
    if check and r.returncode:
        raise ValueError(r.stderr.decode("utf8", "replace").strip()[:300] or "git failed")
    return r.stdout.decode("utf8", "replace")


def open_repo(source: str) -> tuple[Path, str | None]:
    """Accepts a GitHub URL, owner/name, or a local folder. -> (path, 'owner/name' or None)"""
    source = source.strip().strip('"')
    p = Path(source)
    if source and not source.startswith(("http://", "https://")) and p.exists():
        if not (p / ".git").exists() and not (p / "HEAD").exists():
            raise ValueError("That folder is not a git repository.")
        url = git(p, "config", "--get", "remote.origin.url", check=False).strip()
        m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?$", url)
        return p, m[1] if m else None
    m = re.match(r"^(?:https?://)?(?:www\.)?(?:github\.com/)?((?!\.+/)[\w.-]+/(?!\.+$)[\w.-]+?)(?:\.git)?/?$", source)
    if not m:
        raise ValueError("Give a public GitHub URL or the path of a local repository.")
    slug = m[1]
    dest = DATA / "repos" / slug.replace("/", "__")
    if dest.exists():
        git(dest, "fetch", "--quiet", "origin", "+HEAD:refs/heads/witnessmark-head", check=False)
    else:
        r = subprocess.run(["git", "clone", "--quiet", "--bare", f"https://github.com/{slug}.git", str(dest)],
                           capture_output=True, timeout=900, env=_noprompt())
        if r.returncode:
            raise ValueError(f"Could not read {slug} from GitHub. Check that the repository is public and that this machine is online.")
    return dest, slug


def _noprompt():
    import os
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}


def collect_git(led: Ledger, repo: Path, progress=lambda s: None) -> dict:
    """Commits become C items. Returns the working context used by every later step."""
    fmt = "%x1e%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%cI%x1f%cn%x1f%B%x1f"
    raw = git(repo, "log", "HEAD", "--topo-order", "--reverse", "--numstat", "--no-renames", f"--format={fmt}", f"-n{MAX_COMMITS}")
    commits, people = [], {}
    for rec in raw.split("\x1e")[1:]:
        sha, parents, an, ae, at, ct, cn, body, stats = rec.split("\x1f", 8)
        # Same person, two spellings: merge on e-mail, then on exact name.
        key = people.get(("e", ae.lower())) or people.get(("n", an.strip().lower())) or f"Author {_letters(len(set(people.values())))}"
        people[("e", ae.lower())] = people[("n", an.strip().lower())] = key
        files = []
        for line in stats.strip().splitlines():
            a, d, path = line.split("\t", 2)
            files.append((path, 0 if a == "-" else int(a), 0 if d == "-" else int(d)))
        code = sum(a for p, a, d in files if CODE.search(p) and not NOT_AUTHORED.search(p))
        commits.append({
            "sha": sha, "parents": parents.split(), "author": key, "name": an, "email": ae,
            "author_time": parse_time(at), "time": parse_time(ct), "web_flow": cn == "GitHub",
            "message": body.strip(), "files": files, "code": code, "offset": ct[-6:],
        })
    if not commits:
        raise ValueError("This repository has no commits.")
    for c in commits:
        c["who"] = [c["author"]]
    for c in commits:
        it = led.add("C", "commit", f"{c['author']}: {c['message'].splitlines()[0][:110] if c['message'] else '(no message)'}",
                     c["time"], f"git {c['sha'][:10]}", sha=c["sha"], author=c["author"], code_lines=c["code"], files=len(c["files"]))
        c["id"] = it["id"]
    by_sha = {c["sha"]: c for c in commits}
    names = {}
    for c in commits:
        names.setdefault(c["author"], (c["name"], c["email"]))
    progress(f"Read {len(commits)} commits by {len(names)} people")
    unread = len(commits) == MAX_COMMITS and int(git(repo, "rev-list", "--count", "HEAD")) > MAX_COMMITS
    return {"repo": repo, "unread": unread, "commits": commits, "by_sha": by_sha, "people": names, "known": people, "head": commits[-1]["sha"],
            "root": commits[0]["sha"], "before": {}, "after": {}}


def collect_record(led: Ledger, ctx: dict | None, rid: str, progress=lambda s: None) -> dict:
    """Entries of a build record become E items. An entry holds the hash of the one before it, exactly as
    a commit does, so the same limits apply: never older than the Bitcoin block it names, never younger
    than the moment somebody else received it."""
    from . import ots, record
    r = record.load(rid)
    if not r or not r["entries"]:
        raise ValueError("That build record is empty or does not exist.")
    ctx = ctx or {"repo": None, "unread": False, "commits": [], "by_sha": {}, "people": {}, "known": {}, "head": r["entries"][-1]["hash"], "root": r["entries"][0]["hash"], "before": {}, "after": {}}
    known, steps = ctx["known"], []

    def key(name):
        k = known.get(("n", name.strip().lower()))
        if not k:
            k = known[("n", name.strip().lower())] = f"Author {_letters(len(set(known.values())))}"
        ctx["people"].setdefault(k, (name.strip(), ""))
        return k

    for e in r["entries"]:
        b, at = e["body"], parse_time(e["body"]["at"])
        organiser = b["kind"] in record.ORGANISER
        who = ["the organiser"] if organiser else [key(n) for n in b["who"]]
        worked = parse_time(b["work_date"] + "T12:00:00Z") if b["work_date"] else None
        kinds = [f["type"] for f in b["files"]]
        live = [f for f in b["files"] if record.shows_live(b, f)]
        has = [f"{kinds.count(k)} {what}{'' if kinds.count(k) == 1 else 's'}" for k, what in (("photo", "photo"), ("video", "video"), ("cad", "CAD file"), ("log", "test log"), ("file", "file")) if k in kinds]
        it = led.add("E", "entry", f"{' and '.join(who)}: {record.KINDS.get(b['kind']) or record.ORGANISER[b['kind']]}. {b['text'][:300]}", at, f"build record {r['name']}, entry {b['n']}", hash=e["hash"], author=", ".join(who),
                     attached=", ".join(has) or None, live_code=live[0]["says"]["live"]["code"] if live else None, work_date=b["work_date"])
        steps.append({"sha": e["hash"], "parents": [b["prev"]] if b["n"] > 1 else [], "author": who[0], "who": who, "name": b["who"][0], "email": "", "time": worked or at, "author_time": worked or at, "logged": at,
                      "late": (at - worked).days if worked else 0, "web_flow": False, "message": b["text"], "files": [(f["name"], 0, 0) for f in b["files"]], "code": 0, "offset": "+00:00", "entry": b, "organiser": organiser, "id": it["id"]})
        for f in b["files"]:
            s = f["says"]
            if f["type"] == "log" and "samples" in s:
                top = ", ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in (s.get("peaks") or {}).items())
                led.add("T", "telemetry", f"Test log {f['name']} in {it['id']}: {s['samples']} readings over {s['minutes']} minutes {'on ' + day(parse_time(s['taken'])) if s['taken'] else 'with no date inside'}. Highest values: {top or 'none'}", parse_time(s["taken"]) if s["taken"] else None, f["name"],
                        samples=s["samples"], backwards=0, repeated_blocks=0, columns=s["columns"])
            elif f["type"] == "cad" and s.get("points"):
                kept = f", {s['kept']['percent']}% of it carried over from the version in entry {s['kept']['entry']}" if s.get("kept") else ", with no earlier version in this record"
                led.add("K", "cad", f"CAD file {f['name']} in {it['id']}: {s['points']} points{kept}", at, f["name"], made_with=s.get("made_with"))
    outside = 0
    for c in steps:
        b, e = c["entry"]["block"], next(x for x in r["entries"] if x["hash"] == c["sha"])
        if b and r["imported"]:             # somebody else's server wrote this down, so look the block up
            real = get_json(f"https://blockstream.info/api/block/{b['hash']}")
            b = {**b, "mined": iso(datetime.fromtimestamp(real["timestamp"], UTC))} if real and real.get("height") == b["height"] else None
        if b:
            t = parse_time(b["mined"])
            w = led.add("W", "bitcoin", f"{c['id']} names Bitcoin block {b['height']}, which was mined on {day(t)}", t, f"https://blockstream.info/block/{b['hash']}", commit=c["id"], side="before")
            _bound(ctx, "before", c["sha"], w, t - ots.BLOCK_SKEW)
        if not r["imported"]:
            w = led.add("W", "receipt", f"This PoE server received {c['id']} on {day(c['logged'])}" + (" (sample data)" if r["sample"] else ""), c["logged"], f"entry {c['entry']['n']}, signed on arrival", commit=c["id"], side="after")
            _bound(ctx, "after", c["sha"], w, c["logged"])
        if e["height"] and e["anchored_at"]:
            t = parse_time(e["anchored_at"])
            w = led.add("W", "bitcoin", f"The hash of {c['id']} is anchored in Bitcoin block {e['height']}, mined on {day(t)}", t, f"https://blockstream.info/block-height/{e['height']}", commit=c["id"], side="after")
            _bound(ctx, "after", c["sha"], w, t + ots.BLOCK_SKEW)
            outside += 1
    ctx["commits"] += steps
    ctx["by_sha"].update({c["sha"]: c for c in steps})
    ctx["record"] = {k: r[k] for k in ("id", "name", "team", "sample", "imported", "event")} | {"entries": len(r["entries"]), "head": r["entries"][-1]["hash"]}
    ctx["record_signs"] = record.signs(r)
    team = [c for c in steps if not c["organiser"]]
    progress(f"Read {len(team)} entries of the build record, logged by {len({w for c in team for w in c['who']})} people" + (f". Bitcoin confirms {outside} of them" if outside else ""))
    return ctx


def topic_commits(ctx: dict, topic: str) -> set:
    """Commits whose message, file names or changed lines mention a topic."""
    cache = ctx.setdefault("topics", {})
    if topic not in cache:
        words = [w for w in re.findall(r"[a-z0-9]{3,}", topic.lower())][:2]
        hits = set()
        for c in ctx["commits"]:
            text = (c["message"] + " " + " ".join(f[0] for f in c["files"][:60])).lower()
            if any(w in text for w in words):
                hits.add(c["sha"])
        for w in words if ctx["repo"] else []:
            hits |= set(git(ctx["repo"], "log", "HEAD", "-i", "--format=%H", f"-G{re.escape(w)}", f"-n{MAX_COMMITS}", check=False).split())
        cache[topic] = hits
    return cache[topic]


def _letters(n: int) -> str:
    return chr(65 + n) if n < 26 else chr(64 + n // 26) + chr(65 + n % 26)


def _bound(ctx, side, sha, item, when):
    # The key names the independent source. One package on its own is weak; GitHub and Bitcoin are not.
    ctx[side].setdefault(sha, []).append((when, item["id"], item["data"].get("package") or "*" + item["kind"]))


def own_packages(repo) -> set:
    """Names this repository publishes itself. Maintainers pin their own next release before it is
    on the registry, so those versions say nothing about when a commit was made."""
    names = set()
    for path in git(repo, "ls-tree", "-r", "--name-only", "HEAD").splitlines():
        base = path.rsplit("/", 1)[-1]
        if base not in ("pyproject.toml", "package.json", "setup.py", "setup.cfg") or "node_modules/" in path:
            continue
        text = git(repo, "show", f"HEAD:{path}", check=False)
        pat = r'"name"\s*:\s*"([^"]+)"' if base == "package.json" else r"""(?m)^\s*name\s*=\s*["']?([\w.@/-]+)"""
        m = re.search(pat, text)
        if m:
            names.add(re.sub(r"[-_.]+", "-", m[1].lower()) if base != "package.json" else m[1])
    return names


def collect_pins(led: Ledger, ctx: dict, progress=lambda s: None):
    """Package versions pinned by each commit become W items that bound it from below."""
    seen, per_commit, own = set(), [], own_packages(ctx["repo"])
    scopes = {n.split("/")[0] for n in own if n.startswith("@")}
    for c in ctx["commits"]:
        fresh = []
        for path, a, d in c["files"]:
            if a and registry.MANIFESTS.search(path) and "node_modules/" not in path:
                for pin in registry.parse_pins(path, git(ctx["repo"], "show", f"{c['sha']}:{path}", check=False)):
                    name = pin[1] if pin[0] == "npm" else re.sub(r"[-_.]+", "-", pin[1])
                    if pin[:3] not in seen and name not in own and name.split("/")[0] not in scopes:
                        seen.add(pin[:3])
                        fresh.append((pin, path))
        if fresh:
            per_commit.append((c, fresh))
    if not per_commit:
        return
    each = max(3, min(PINS_PER_COMMIT, MAX_LOOKUPS // len(per_commit)))
    if len(per_commit) * each > MAX_LOOKUPS:   # very long histories: sample evenly, always keep first and last
        step = len(per_commit) * each / MAX_LOOKUPS
        keep = {int(i * step) for i in range(int(len(per_commit) / step) + 1)} | {0, len(per_commit) - 1}
        per_commit = [x for i, x in enumerate(per_commit) if i in keep]
    progress(f"Asking npm and PyPI when {sum(min(each, len(f)) for _, f in per_commit)} pinned packages were published")
    for c, fresh in per_commit:
        paths = dict(reversed(fresh))
        found = registry.lookup([p for p, _ in fresh], each)
        # Only the newest few matter for a lower bound; keep the ledger readable.
        for pin, t in sorted(found.items(), key=lambda x: -x[1].timestamp())[:3]:
            eco, name, ver, _ = pin
            w = led.add("W", "package", f"{name} {ver} was first published on {day(t)}; {c['id']} pins it in {paths[pin]}", t,
                        f"https://registry.npmjs.org/{name}" if eco == "npm" else f"https://pypi.org/project/{name}/{ver}/",
                        commit=c["id"], package=name, version=ver, side="before")
            _bound(ctx, "before", c["sha"], w, t)


def collect_github(led: Ledger, ctx: dict, slug: str, progress=lambda s: None):
    """Times written by GitHub's own servers. The account holder cannot choose them."""
    api = f"https://api.github.com/repos/{slug}"
    info = get_json(api, max_age=3600)
    if not info:
        progress("GitHub gave no answer (private repository, or the hourly limit without a GITHUB_TOKEN). Continuing without its records")
        return
    progress("Reading server-side times from GitHub")
    by_sha, n = ctx["by_sha"], 0
    head = ctx["commits"][-1]
    pushed = parse_time(info["pushed_at"])
    if head["time"] <= pushed + timedelta(hours=1):
        w = led.add("W", "github", f"GitHub received the latest push to this repository on {day(pushed)}", pushed, info["html_url"],
                    commit=head["id"], side="after")
        _bound(ctx, "after", head["sha"], w, pushed)
    total = max(1, -(-len(ctx["commits"]) // 100))
    pages = sorted({1, 2, 3, max(1, total - 1), total})
    logins = {}
    for page in [p for p in pages if p <= total]:
        for x in get_json(f"{api}/commits?per_page=100&page={page}", max_age=3600) or []:
            c = by_sha.get(x["sha"])
            if not c:
                continue
            if x.get("author"):
                logins.setdefault(c["author"], x["author"]["login"])
            v = x["commit"].get("verification") or {}
            if not v.get("verified"):
                continue
            if (x.get("committer") or {}).get("login") == "web-flow":
                w = led.add("W", "github", f"GitHub itself created and signed {c['id']} on {day(c['time'])}", c["time"], x["html_url"],
                            commit=c["id"], side="both")
                _bound(ctx, "after", c["sha"], w, c["time"])
                _bound(ctx, "before", c["sha"], w, c["time"])
                n += 1
            elif v.get("verified_at"):
                t = parse_time(v["verified_at"])
                w = led.add("W", "github", f"GitHub verified the signature on {c['id']} on {day(t)}", t, x["html_url"], commit=c["id"], side="after")
                _bound(ctx, "after", c["sha"], w, t)
                c["signed"] = True
                n += 1
    runs = get_json(f"{api}/actions/runs?per_page=100", max_age=3600) or {}
    last = -(-runs.get("total_count", 0) // 100)
    allruns = runs.get("workflow_runs", [])
    if 1 < last <= 10:
        allruns += (get_json(f"{api}/actions/runs?per_page=100&page={last}", max_age=3600) or {}).get("workflow_runs", [])
    first = {}
    for r in allruns:
        c = by_sha.get(r["head_sha"])
        t = parse_time(r["created_at"])
        if c and (c["id"] not in first or t < first[c["id"]][0]):
            first[c["id"]] = (t, c, r["html_url"])
    for t, c, url in sorted(first.values(), key=lambda x: x[0]):
        w = led.add("W", "github", f"GitHub Actions ran on {c['id']} on {day(t)}", t, url, commit=c["id"], side="after")
        _bound(ctx, "after", c["sha"], w, t)
        n += 1
    for e in get_json(f"{api}/events?per_page=100", max_age=3600) or []:
        c = by_sha.get((e.get("payload") or {}).get("head", ""))
        if e["type"] == "PushEvent" and c:
            t = parse_time(e["created_at"])
            w = led.add("W", "github", f"GitHub logged a push containing {c['id']} on {day(t)}", t, info["html_url"], commit=c["id"], side="after")
            _bound(ctx, "after", c["sha"], w, t)
            n += 1
    for p in get_json(f"{api}/pulls?state=closed&sort=created&direction=asc&per_page=100", max_age=3600) or []:
        c = by_sha.get(p.get("merge_commit_sha") or "")
        if c and p.get("merged_at"):
            t = parse_time(p["merged_at"])
            w = led.add("W", "github", f"GitHub merged pull request {p['number']} as {c['id']} on {day(t)}", t, p["html_url"], commit=c["id"], side="after")
            _bound(ctx, "after", c["sha"], w, t)
            n += 1
    ctx["logins"] = logins
    progress(f"GitHub vouches for the timing of {n} events" + (". Its hourly limit was reached, so some records are missing. A GITHUB_TOKEN in .env raises it" if net.refused else ""))


def collect_chain(led: Ledger, ctx: dict, progress=lambda s: None):
    """Marks left by `witnessmark hook`: a Bitcoin block named in the commit message (the commit is
    younger than the block) and an OpenTimestamps proof of the commit hash (it is older than that block)."""
    from . import ots
    n, stamps = 0, _stamps(ctx["repo"])
    for c in ctx["commits"]:
        m = re.search(r"^Witness-Block: (\d+) ([0-9a-f]{64})$", c["message"], re.M)
        if m:
            b = get_json(f"https://blockstream.info/api/block/{m[2]}")
            if b and b.get("height") == int(m[1]):
                t = datetime.fromtimestamp(b["timestamp"], UTC)
                w = led.add("W", "bitcoin", f"{c['id']} names Bitcoin block {m[1]}, which was mined on {day(t)}", t,
                            f"https://blockstream.info/block/{m[2]}", commit=c["id"], side="before")
                _bound(ctx, "before", c["sha"], w, t - ots.BLOCK_SKEW)
                n += 1
        proof = stamps.get(c["sha"])
        if proof:
            st = ots.check(proof, ots.commit_digest(c["sha"]))
            if st["valid"] and not st["confirmed"]:      # the calendars may have finished since
                st = ots.check(ots.upgrade(proof), ots.commit_digest(c["sha"]))
            if st["confirmed"]:
                t = parse_time(st["time"])
                w = led.add("W", "bitcoin", f"The hash of {c['id']} is anchored in Bitcoin block {st['height']}, mined on {day(t)}", t,
                            f"https://blockstream.info/block-height/{st['height']}", commit=c["id"], side="after")
                _bound(ctx, "after", c["sha"], w, t + ots.BLOCK_SKEW)
                n += 1
            elif st["valid"]:
                ctx["pending_stamps"] = ctx.get("pending_stamps", 0) + 1
    if n:
        progress(f"Checked {n} Bitcoin marks left while the work was being done")


def _stamps(repo) -> dict:
    """Proofs travel in the repository itself, under .witnessmark/stamps."""
    out = {}
    folder = Path(repo) / ".witnessmark" / "stamps"
    if folder.exists():
        return {f.stem: f.read_bytes() for f in folder.glob("*.ots")}
    for path in git(repo, "ls-tree", "--name-only", "HEAD", ".witnessmark/stamps/", check=False).splitlines():
        r = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", f"HEAD:{path}"], capture_output=True)
        out[Path(path).stem] = r.stdout
    return out


# ---------- files handed over by the claimant (never treated as witnesses) ----------

DISCORD_EPOCH = 1420070400000


def collect_files(led: Ledger, folder: Path | None, progress=lambda s: None):
    if not folder or not Path(folder).exists():
        return
    for f in sorted(Path(folder).rglob("*")):
        if not f.is_file() or f.stat().st_size > 40_000_000:
            continue
        ext = f.suffix.lower()
        try:
            if ext == ".json":
                _discord(led, f)
            elif ext in (".step", ".stp"):
                _step(led, f)
            elif ext in (".csv", ".log"):
                _telemetry(led, f)
        except (ValueError, KeyError, TypeError, csv.Error):
            progress(f"Could not read {f.name}; skipped")
    counts = [(len(led.kind(k)), name) for k, name in (("message", "message"), ("cad", "CAD file"), ("telemetry", "telemetry log"))]
    progress("Read " + (", ".join(f"{n} {name}{'' if n == 1 else 's'}" for n, name in counts if n) or "nothing from the supplied files"))


def _discord(led, f):
    d = json.loads(f.read_text(encoding="utf8"))
    people = {}
    for m in d.get("messages", []):
        t = parse_time(m["timestamp"])
        # A Discord message id contains the server time at which it was created.
        born = datetime.fromtimestamp(((int(m["id"]) >> 22) + DISCORD_EPOCH) / 1000, timezone.utc)
        who = people.setdefault(m["author"]["id"], f"Member {_letters(len(people))}")
        led.add("M", "message", f"{who}: {m['content'][:240]}", t, f.name, id_time=day(born), id_mismatch=abs((born - t).total_seconds()) > 120)


def _step(led, f):
    head = f.read_text(encoding="latin1")[:4000]
    m = re.search(r"FILE_NAME\s*\(\s*'([^']*)'\s*,\s*'([^']*)'", head)
    if m:
        t = parse_time(m[2])
        led.add("K", "cad", f"CAD file {f.name}, part name {m[1]!r}, exported on {day(t)}", t, f.name)


def _telemetry(led, f):
    d = files.telemetry(f.read_text(encoding="utf8", errors="replace"))
    if d:
        t = parse_time(d["taken"]) if d["taken"] else None
        led.add("T", "telemetry", f"Telemetry log {f.name}: {d['samples']} samples over {d['minutes']} minutes {'on ' + day(t) if t else 'with no date inside'}", t, f.name,
                samples=d["samples"], backwards=d["backwards"], repeated_blocks=d["repeats"], columns=d["columns"])

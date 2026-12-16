"""Collectors. Each one turns raw engineering exhaust into ledger items; none of them judge."""
import csv
import io
import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import net, registry
from .config import DATA
from .ledger import UTC, Ledger, day, parse_time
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
    if source and p.exists():
        if not (p / ".git").exists() and not (p / "HEAD").exists():
            raise ValueError("That folder is not a git repository.")
        url = git(p, "config", "--get", "remote.origin.url", check=False).strip()
        m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(\.git)?$", url)
        return p, m[1] if m else None
    m = re.match(r"^(?:https?://)?(?:www\.)?(?:github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?/?$", source)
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
            raise ValueError(f"Could not clone {slug}. Is it public?")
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
        it = led.add("C", "commit", f"{c['author']}: {c['message'].splitlines()[0][:110] if c['message'] else '(no message)'}",
                     c["time"], f"git {c['sha'][:10]}", sha=c["sha"], author=c["author"], code_lines=c["code"], files=len(c["files"]))
        c["id"] = it["id"]
    by_sha = {c["sha"]: c for c in commits}
    names = {}
    for c in commits:
        names.setdefault(c["author"], (c["name"], c["email"]))
    progress(f"Read {len(commits)} commits by {len(names)} people")
    unread = len(commits) == MAX_COMMITS and int(git(repo, "rev-list", "--count", "HEAD")) > MAX_COMMITS
    return {"repo": repo, "unread": unread, "commits": commits, "by_sha": by_sha, "people": names, "head": commits[-1]["sha"],
            "root": commits[0]["sha"], "before": {}, "after": {}}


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
        for w in words:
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
    rows = list(csv.reader(io.StringIO(f.read_text(encoding="utf8", errors="replace"))))
    if len(rows) < 10:
        return
    col = next((i for i, h in enumerate(rows[0]) if re.search(r"time|stamp|date", h, re.I)), None)
    if col is None:
        return
    body = [r for r in rows[1:] if len(r) == len(rows[0])]
    times = [datetime.fromtimestamp(float(r[col]), UTC) if re.fullmatch(r"\d{9,}(\.\d+)?", r[col]) else parse_time(r[col]) for r in body]
    back = sum(1 for a, b in zip(times, times[1:]) if b < a)
    vals = [tuple(v for i, v in enumerate(r) if i != col) for r in body]
    seen, repeats, size = {}, 0, 8
    for i in range(0, len(vals) - size, size):
        k = tuple(vals[i:i + size])
        if len(set(k)) > 1:
            repeats += k in seen
            seen[k] = i
    mins = round((times[-1] - times[0]).total_seconds() / 60)
    led.add("T", "telemetry", f"Telemetry log {f.name}: {len(body)} samples over {mins} minutes on {day(times[0])}", times[0], f.name,
            samples=len(body), backwards=back, repeated_blocks=repeats, columns=len(rows[0]))

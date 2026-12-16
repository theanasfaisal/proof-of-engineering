"""Package registries as clocks.

npm and PyPI record when each version was first published. A commit whose lockfile pins
version X cannot have been created before X existed, whatever date the commit carries.
"""
import json
import re
import tomllib
from concurrent.futures import ThreadPoolExecutor

from .ledger import parse_time
from .net import get_json

MANIFESTS = re.compile(r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|requirements[\w.-]*\.txt|poetry\.lock|uv\.lock|Pipfile\.lock)$")

# These release every few days, so they give the tightest "not before" limits. Look them up first.
FAST_CLOCKS = {
    "caniuse-lite", "electron-to-chromium", "baseline-browser-mapping", "node-releases", "@types/node",
    "vite", "rollup", "esbuild", "typescript", "next", "openai", "@anthropic-ai/sdk", "eslint", "browserslist",
    "boto3", "botocore", "certifi", "litellm", "ruff", "fastapi", "pydantic", "langchain", "langchain-core",
    "anthropic", "uvicorn", "numpy", "huggingface-hub", "transformers", "filelock", "platformdirs",
}


def parse_pins(path: str, text: str) -> list[tuple[str, str, str, bool]]:
    """-> [(ecosystem, name, version, is_direct)]. Only exact pins to the public registries count."""
    name = path.rsplit("/", 1)[-1]
    out = []
    try:
        if name in ("package-lock.json", "npm-shrinkwrap.json"):
            d = json.loads(text)
            root = (d.get("packages") or {}).get("", {})
            direct = {*root.get("dependencies", {}), *root.get("devDependencies", {})}
            for p, v in (d.get("packages") or {}).items():
                if "node_modules/" not in p or v.get("link"):
                    continue
                if not str(v.get("resolved", "")).startswith("https://registry.npmjs.org/"):
                    continue
                n = v.get("name") or p.split("node_modules/")[-1]
                out.append(("npm", n, v.get("version", ""), n in direct))
            if not d.get("packages"):
                for n, v in (d.get("dependencies") or {}).items():
                    if str(v.get("resolved", "")).startswith("https://registry.npmjs.org/"):
                        out.append(("npm", n, v.get("version", ""), True))
        elif name.endswith(".txt"):
            for line in text.splitlines():
                m = re.match(r"^\s*([A-Za-z0-9._-]+)(?:\[[^\]]*\])?==([A-Za-z0-9.!+_-]+)", line)
                if m:
                    out.append(("pypi", m[1].lower(), m[2], True))
        elif name in ("poetry.lock", "uv.lock"):
            for p in tomllib.loads(text).get("package", []):
                src = p.get("source") or {}
                if "registry" in src and "pypi.org" not in str(src["registry"]):
                    continue
                if any(k in src for k in ("editable", "virtual", "git", "path", "directory", "url")):
                    continue
                out.append(("pypi", p["name"].lower(), p.get("version", ""), False))
        elif name == "Pipfile.lock":
            d = json.loads(text)
            for sec in ("default", "develop"):
                for n, v in d.get(sec, {}).items():
                    if str(v.get("version", "")).startswith("=="):
                        out.append(("pypi", n.lower(), v["version"][2:], True))
    except (ValueError, KeyError, AttributeError, TypeError):
        return []
    return [p for p in out if p[2]]


def published(eco: str, name: str, version: str):
    """When the public registry first served this version, or None if it does not know it."""
    if eco == "npm":
        d = get_json(f"https://registry.npmjs.org/{name.replace('/', '%2F')}", max_age=7 * 86400,
                     keep=lambda d: {"time": d.get("time", {})})
        t = (d or {}).get("time", {}).get(version)
    else:
        d = get_json(f"https://pypi.org/pypi/{name}/{version}/json",
                     keep=lambda d: {"t": sorted(u["upload_time_iso_8601"] for u in d.get("urls", []))[:1]})
        t = ((d or {}).get("t") or [None])[0]
    return parse_time(t) if t else None


def lookup(pins, limit: int):
    """Look up the most informative pins first, in parallel. -> {pin: datetime}"""
    ranked = sorted(pins, key=lambda p: (p[1] not in FAST_CLOCKS, not p[3], p[1]))[:limit]
    with ThreadPoolExecutor(12) as ex:
        times = list(ex.map(lambda p: published(*p[:3]), ranked))
    return {p: t for p, t in zip(ranked, times) if t}

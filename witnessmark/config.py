"""Settings, read once from the environment (and .env if present)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
for _d in (DATA, CACHE, DATA / "traces", DATA / "repos", DATA / "uploads"):
    _d.mkdir(parents=True, exist_ok=True)


def _load_dotenv():
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text(encoding="utf8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            if v.strip():
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

BASE_URL = os.environ.get("WM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("WM_MODEL", "qwen2.5:7b")
API_KEY = os.environ.get("WM_API_KEY", "ollama")


def _switch(name: str) -> bool:
    """A setting that guards other people's data must not be read wrongly, so anything unclear stops the start."""
    v = os.environ.get(name, "").strip().lower()
    if v not in ("", "0", "false", "no", "off", "1", "true", "yes", "on"):
        raise SystemExit(f"{name} must be 1 or 0, not {v!r}.")
    return v in ("1", "true", "yes", "on")


PUBLIC = _switch("WM_PUBLIC")       # on a public host: no local folders, and private records need their key
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
USER_AGENT = "witnessmark/0.1"

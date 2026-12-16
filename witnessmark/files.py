"""Reads what a file says about itself, the moment it is logged. No model is involved.

None of this can tell a real photo from a good fake, and nothing here claims to. It finds what
careless or honest files give away: a label that says "made by AI", a picture that is already in
someone else's record, a capture date that does not fit, a CAD model with no history.
"""
import csv
import io
import re
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .ledger import UTC, iso, parse_time

IMAGE, VIDEO, CAD, LOG = (".jpg", ".jpeg", ".png", ".webp"), (".mp4", ".mov", ".m4v"), (".step", ".stp"), (".csv", ".log")
TYPES = {**dict.fromkeys(IMAGE, "photo"), **dict.fromkeys(VIDEO, "video"), **dict.fromkeys(CAD, "cad"), **dict.fromkeys(LOG, "log"),
         **dict.fromkeys((".stl", ".3mf", ".dxf", ".f3d", ".sldprt", ".sldasm"), "cad")}
# IPTC's own term for pictures made by a model. Adobe, OpenAI and Google tools write it into their files.
AI_LABEL = re.compile(rb"(?:compositeWith)?trainedAlgorithmicMedia", re.I)
AI_TOOLS = re.compile(r"midjourney|stable diffusion|dall.?e|firefly|comfyui|automatic1111|novelai|flux\.1|imagen|gemini", re.I)
EDITORS = re.compile(r"photoshop|gimp|affinity|lightroom|snapseed|picsart|canva|pixlr|facetune", re.I)
QR = re.compile(r"^POE:([A-Z0-9-]{4,20}):([2-9A-HJ-NP-Z]{6})$")


def kind_of(name: str) -> str:
    return TYPES.get(Path(name).suffix.lower(), "file")


def inspect(path: Path, name: str) -> dict:
    """-> what the file says about itself. Never raises: a file that cannot be read is simply kept."""
    kind = kind_of(name)
    try:
        return {"photo": _photo, "video": _video, "cad": _cad, "log": _log}.get(kind, lambda p: {})(path)
    except Exception as e:
        return {"unread": type(e).__name__}


def _ai_label(raw: bytes, texts: list) -> str | None:
    if AI_LABEL.search(raw):
        return "its own metadata carries the label for AI-made media"
    for key, value in texts:
        if key.lower() in ("parameters", "prompt", "workflow") or AI_TOOLS.search(value[:400]):
            tool = AI_TOOLS.search(value)
            return f"its own metadata names {tool[0]}" if tool else "its own metadata holds the prompt it was made from"
    return None


def _photo(path):
    from PIL import ExifTags, Image, ImageOps
    out = {}
    with Image.open(path) as im:
        exif = im.getexif()
        tags = {ExifTags.TAGS.get(k, k): v for k, v in [*exif.items(), *exif.get_ifd(0x8769).items()]}
        texts = [(str(k), str(v)) for k, v in im.info.items() if isinstance(v, str)] + [("Software", str(tags.get("Software", "")))]
        out["size"] = list(im.size)
        picture = ImageOps.exif_transpose(im).convert("L")
        picture.thumbnail((2400, 2400))
    raw = path.read_bytes()
    when = str(tags.get("DateTimeOriginal") or tags.get("DateTime") or "")
    if re.match(r"\d{4}:\d\d:\d\d \d\d:\d\d:\d\d", when):
        zone = str(tags.get("OffsetTimeOriginal") or "")
        try:
            out["taken"] = iso(datetime.strptime(when[:19], "%Y:%m:%d %H:%M:%S").replace(tzinfo=_zone(zone)))
        except (ValueError, OverflowError):
            pass                    # a camera whose clock was never set
    camera = " ".join(str(tags.get(k) or "").strip("\x00 ") for k in ("Make", "Model")).strip()
    if camera:
        out["camera"] = camera[:60]
    if label := _ai_label(raw, texts):
        out["ai"] = label
    if m := EDITORS.search(" ".join(v for _, v in texts)) or EDITORS.search(raw[:200_000].decode("latin1")):
        out["edited"] = m[0]
    if code := live_code(picture):
        out["code"] = code
    return out


def _zone(s):
    m = re.match(r"([+-])(\d\d):(\d\d)", s)
    return timezone((1 if m[1] == "+" else -1) * timedelta(hours=int(m[2]), minutes=int(m[3]))) if m else UTC


# ---------- is this picture already in somebody else's record? ----------

GRID, SAME = 24, 0.7        # measured: different pictures of one workshop stay under 0.5, edited copies score 0.86 and more


def thumb(path: Path) -> bytes:
    """A 96 x 96 grey thumbnail. It stays in this server's database and never goes into an entry."""
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert("L").resize((96, 96), Image.Resampling.BOX).tobytes()


def small(path: Path, side=720) -> bytes | None:
    """A lighter copy for the page. The original stays as it was uploaded."""
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((side, side))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=82)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _outline(im):
    import numpy as np
    from PIL import Image
    a = np.asarray(im.resize((GRID, GRID), Image.Resampling.BOX), np.float32)
    v = np.clip(np.concatenate([(a[:-1, 1:] - a[:-1, :-1]).ravel(), (a[1:, :-1] - a[:-1, :-1]).ravel()]), -30, 30)
    return v / (np.linalg.norm(v) + 1e-6)


def likeness(new: bytes, old: bytes) -> float:
    """1 for the same picture. Survives saving again, brightening, mirroring and, mostly, cropping."""
    from PIL import Image, ImageOps
    a, b = (Image.frombytes("L", (96, 96), x) for x in (new, old))
    mine = [_outline(a), _outline(ImageOps.mirror(a))]
    best = 0.0
    for scale in (1, .95, .9, .85, .8, .75, .7):
        w = 96 * scale
        for x in {round(i * (96 - w) / 4) for i in range(5)}:
            for y in {round(i * (96 - w) / 4) for i in range(5)}:
                o = _outline(b.crop((x, y, round(x + w), round(y + w))))
                best = max(best, *(float(m @ o) for m in mine))
    return best


def live_code(picture) -> list | None:
    """The QR code PoE showed, if it is in the picture. -> [record id, code]"""
    import zxingcpp
    for scale in (1, 2):
        im = picture if scale == 1 else picture.resize((picture.width * 2, picture.height * 2))
        for hit in zxingcpp.read_barcodes(im):
            if m := QR.match(hit.text.strip().upper()):
                return [m[1].lower(), m[2]]
        if max(picture.size) > 1600:
            break
    return None


def _video(path):
    out, size = {}, path.stat().st_size
    with open(path, "rb") as f:
        head = f.read(3_000_000)
        f.seek(max(0, size - 3_000_000))
        raw = head + f.read()
    i = raw.find(b"mvhd")
    if i > 0:
        version = raw[i + 4]
        made, _, scale, length = struct.unpack(">QQIQ", raw[i + 8:i + 36]) if version else struct.unpack(">IIII", raw[i + 8:i + 24])
        if made > 2_082_844_800:
            out["taken"] = iso(datetime.fromtimestamp(made - 2_082_844_800, UTC))     # counted from 1904
        if scale:
            out["seconds"] = round(length / scale)
    if label := _ai_label(raw, []):
        out["ai"] = label
    return out


POINT = re.compile(r"CARTESIAN_POINT\s{0,9}\(\s{0,9}'[^']{0,99}'\s{0,9},\s{0,9}\(([^()]{0,200})\)")


def points(path: Path) -> set:
    """Every point of a STEP model, rounded to a hundredth, so that two revisions can be compared."""
    text = path.read_text(encoding="latin1")
    return {tuple(round(float(v), 2) for v in m.split(",")) for m in POINT.findall(text) if m.count(",") == 2}


def _cad(path):
    if path.suffix.lower() not in CAD and b"ISO-10303-21" not in path.read_bytes()[:200]:
        return {}
    head = path.read_text(encoding="latin1")[:4000]
    out = {"points": len(points(path))}
    if m := re.search(r"FILE_NAME\s*\(\s*'([^']*)'\s*,\s*'([^']*)'", head):
        out["part"] = m[1][:60]
        try:
            out["taken"] = iso(parse_time(m[2]))
        except ValueError:
            pass
    if m := re.search(r"FILE_NAME\s*\([^;]*?\)\s*,\s*\([^)]*\)\s*,\s*'[^']*'\s*,\s*'([^']+)'", head, re.S):
        out["made_with"] = m[1][:60]
    return out


def shared_points(new: Path, old: Path) -> int:
    """How much of a CAD revision was already in an earlier file, in percent."""
    a, b = points(new), points(old)
    return round(100 * len(a & b) / len(a)) if a else 0


def _log(path):
    return telemetry(path.read_text(encoding="utf8", errors="replace")) or {}


def telemetry(text: str) -> dict | None:
    """A log of readings over time: when it starts, how long it runs, and whether it repeats itself."""
    head = text[:4000].split("\n", 1)[0]
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=max(",;\t", key=head.count)) if r]
    if len(rows) < 10:
        return None
    col = next((i for i, h in enumerate(rows[0]) if re.search(r"time|stamp|date", h, re.I)), None)
    if col is None:
        return None
    body = [r for r in rows[1:] if len(r) == len(rows[0])]
    if len(body) < 9:
        return None
    if all(re.fullmatch(r"\s*-?\d+([.,]\d+)?\s*", r[col]) for r in body):      # a plain number: a clock time, or seconds since the start
        raw = [float(r[col].replace(",", ".")) for r in body]
        size = 1e9 if raw[0] > 1e17 else 1e6 if raw[0] > 1e14 else 1e3 if raw[0] > 1e11 or re.search(r"\bms\b|_ms|milli", rows[0][col], re.I) else 1
        raw = [v / size for v in raw]
        dated = raw[0] > 1e9
        times = [datetime.fromtimestamp(v if dated else max(0, min(v, 1e9)), UTC) for v in raw]
    else:
        dated, times = True, [parse_time(r[col]) for r in body]
    back = sum(1 for a, b in zip(times, times[1:]) if b < a)
    vals = [tuple(v for i, v in enumerate(r) if i != col) for r in body]
    seen, repeats, size = {}, 0, 8
    for i in range(0, len(vals) - size, size):
        k = tuple(vals[i:i + size])
        if len(set(k)) > 1:
            repeats += k in seen
            seen[k] = i
    peaks = {}
    for i, h in enumerate(rows[0]):
        nums = [float(r[i].replace(",", ".")) for r in body if i != col and re.fullmatch(r"\s*-?\d{1,12}([.,]\d+)?\s*", r[i])]
        if len(nums) > len(body) / 2:
            peaks[h.strip()[:24]] = round(max(nums), 1)
    return {"taken": iso(times[0]) if dated else None, "samples": len(body), "minutes": round((times[-1] - times[0]).total_seconds() / 60),
            "backwards": back, "repeats": repeats, "columns": len(rows[0]), "peaks": dict(list(peaks.items())[:6])}

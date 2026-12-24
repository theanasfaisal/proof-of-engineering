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
AI_LABEL, AI_PART = re.compile(rb"(?<!With)trainedAlgorithmicMedia", re.I), re.compile(rb"compositeWithTrainedAlgorithmicMedia", re.I)
AI_TOOLS = re.compile(r"midjourney|stable diffusion|dall.?e|firefly|comfyui|automatic1111|novelai|flux\.1|imagen|gemini", re.I)
EDITORS = re.compile(r"photoshop|gimp|affinity|lightroom|snapseed|picsart|canva|pixlr|facetune", re.I)
QR = re.compile(r"^POE:([A-Z0-9-]{4,20}):([2-9A-HJ-NP-Z]{6})$")


def kind_of(name: str) -> str:
    return TYPES.get(Path(name).suffix.lower(), "file")


def inspect(path: Path, name: str) -> dict:
    """-> what the file says about itself. Never raises: a file that cannot be read is kept, and the page says so."""
    kind = kind_of(name)
    try:
        return {"photo": _photo, "video": _video, "cad": lambda p: _cad(p, name), "log": _log}.get(kind, lambda p: {})(path)
    except Exception as e:
        label = _ai_label(path.read_bytes(), []) if kind in ("photo", "video") else None       # a damaged file can still carry its label
        return {"unread": type(e).__name__, **({"ai": label} if label else {})}


def _ai_label(raw: bytes, texts: list) -> str | None:
    """Only what the programs themselves write. A title such as "Gemini wing" is a name, not a label."""
    if AI_LABEL.search(raw):
        return "its own metadata carries the label for AI-made media"
    for key, value in texts:
        key = key.lower()
        if key in ("software", "creatortool", "source", "ai_generator") and (tool := AI_TOOLS.search(value[:400])):
            return f"its own metadata names {tool[0]}"
        if key == "parameters" and re.search(r"\bSteps: \d+", value) or key in ("prompt", "workflow") and re.search(r'"(class_type|nodes)"', value):
            return "its own metadata holds the prompt it was made from"
    return None


def _photo(path):
    from PIL import ExifTags, Image, ImageFile, ImageOps
    ImageFile.LOAD_TRUNCATED_IMAGES = True      # a browser shows a picture that lost its last bytes, so it is checked too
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
    elif AI_PART.search(raw):
        out["edited"] = "an AI tool that changed part of it"
    if "edited" in out:
        pass
    elif m := EDITORS.search(" ".join(v for _, v in texts)) or EDITORS.search(raw[:200_000].decode("latin1")):
        out["edited"] = m[0]
    if codes := live_codes(picture):
        out["codes"] = codes
    return out


def _zone(s):
    m = re.match(r"([+-])(\d\d):(\d\d)", s)
    return timezone((1 if m[1] == "+" else -1) * timedelta(hours=int(m[2]), minutes=int(m[3]))) if m else UTC


# ---------- is this picture already in somebody else's record? ----------

GRID, TILES, FLAT = 24, 4, 1.2
# Measured on 13 workshop pictures: two different ones stay under 0.5. Copies that were saved again, mirrored or
# framed score over 0.9, tilted or slightly cropped ones 0.5 to 0.9. A copy that lost a third is missed.
ALIKE, SAME = 0.6, 0.8
FINE = 0.75             # copies that were saved again, mirrored or framed score over 0.8 in fine detail, two tables 0.67, two walls 0.05


def thumb(path: Path) -> bytes:
    """A 96 x 96 grey thumbnail. It stays in this server's database and never goes into an entry."""
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("L")
        im.thumbnail((1200, 1200))
        return _unframed(im).resize((96, 96), Image.Resampling.BOX).tobytes()


def _unframed(im):
    """Without a plain border, which is the easiest way to make a copied picture look new."""
    import numpy as np
    a = np.asarray(im, np.int16)
    for _ in range(2):              # a photo in a white frame in a black one
        busy = np.abs(a - a[0, 0]) > 12
        rows, cols = np.flatnonzero(busy.mean(1) > .02), np.flatnonzero(busy.mean(0) > .02)
        if not len(rows) or not len(cols):
            break
        y, yy, x, xx = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
        if (yy - y) * (xx - x) < .3 * a.size or (yy - y, xx - x) == a.shape:
            break
        a, im = a[y:yy, x:xx], im.crop((int(x), int(y), int(xx), int(yy)))
    return im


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


def _edges(im, grid):
    """Where the picture gets lighter and darker. Brightness and colour drop out."""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.resize((grid, grid), Image.Resampling.BOX), np.float32)
    return np.clip(np.stack([a[:-1, 1:] - a[:-1, :-1], a[1:, :-1] - a[:-1, :-1]]), -30, 30)


def _unit(v):
    import numpy as np
    return v.ravel() / (np.linalg.norm(v) + 1e-6)


def likeness(new: bytes, old: bytes) -> float:
    """1 for the same picture, also after saving again, brightening, mirroring, cropping, framing or tilting.

    Two pictures must agree in most of their parts. Otherwise two screenshots of one CAD program would
    match by their toolbars, and two blank walls by their light."""
    import numpy as np
    from PIL import Image, ImageOps
    a, b = (Image.frombytes("L", (96, 96), x) for x in (new, old))
    if min(np.abs(_edges(x, GRID)).mean() for x in (a, b)) < FLAT:
        return 0.0                  # nothing in it to compare
    mine = []
    for tilt in (0, -6, -3, 3, 6):
        t = a if not tilt else a.rotate(tilt, Image.Resampling.BICUBIC).crop((10, 10, 86, 86))
        mine += [t, ImageOps.mirror(t)]
    A = np.stack([_unit(_edges(t, GRID)) for t in mine])
    places = [(0, 0, 96)]
    for scale in (.95, .9, .85, .8, .75, .7, .65):
        w = 96 * scale
        places += [(round(i * (96 - w) / 4), round(j * (96 - w) / 4), w) for i in range(5) for j in range(5)]
    crops = [b.crop((x, y, round(x + w), round(y + w))) for x, y, w in dict.fromkeys(places)]
    fit = A @ np.stack([_unit(_edges(c, GRID)) for c in crops]).T
    best = 0.0
    for k in np.argsort(fit, axis=None)[-3:]:
        i, j = np.unravel_index(k, fit.shape)
        best = max(best, min(float(fit[i, j]), _agree(mine[i], crops[j])))
    return best


def _agree(a, b) -> float:
    """How well the middle part of all parts of two aligned pictures agrees."""
    import numpy as np
    x, y, size, got = _edges(a, GRID + 1), _edges(b, GRID + 1), GRID // TILES, []
    for r in range(0, GRID, size):
        for c in range(0, GRID, size):
            p, q = x[:, r:r + size, c:c + size], y[:, r:r + size, c:c + size]
            if max(np.abs(p).mean(), np.abs(q).mean()) > FLAT:
                got.append(float(_unit(p) @ _unit(q)))
    return float(np.median(got)) if len(got) >= 4 else 0.0


def repeated(a: Path, b: Path) -> bool:
    """Do two pictures that look alike also agree in their fine detail? Two tables or two bare walls do not.
    A copy that was tilted or cropped does not either, so that one is left for a person to compare."""
    import numpy as np
    from PIL import Image, ImageOps
    grid, views = 192, []
    for p in (a, b):
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im).convert("L")
            im.thumbnail((1200, 1200))
            views.append(_unframed(im))
    old = _edges(views[1], grid)
    for new in (views[0], ImageOps.mirror(views[0])):
        e = _edges(new, grid)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if float(_unit(np.roll(e, (dy, dx), (1, 2))) @ _unit(old)) > FINE:
                    return True
    return False


def live_codes(picture) -> list:
    """The QR codes PoE showed that are in the picture. In a shared workshop there may be two. -> [[record id, code]]"""
    import zxingcpp
    for scale in (1, 2):
        im = picture if scale == 1 else picture.resize((picture.width * 2, picture.height * 2))
        got = [[m[1].lower(), m[2]] for hit in zxingcpp.read_barcodes(im) if (m := QR.match(hit.text.strip().upper()))]
        if got:
            return got
        if max(picture.size) > 1600:
            break
    return []


def _video(path):
    out, size = {}, path.stat().st_size
    with open(path, "rb") as f:
        head = f.read(3_000_000)
        if not re.search(rb"ftyp|moov|mdat", head[:64]):
            return {"unread": "not a video"}
        f.seek(max(0, size - 3_000_000))
        raw = head + f.read()
    i = raw.find(b"mvhd")
    if i > 0:
        version = raw[i + 4]
        made, _, scale, length = struct.unpack(">QQIQ", raw[i + 8:i + 36]) if version else struct.unpack(">IIII", raw[i + 8:i + 24])
        if made > 2_082_844_800:
            out["taken"] = iso(datetime.fromtimestamp(made - 2_082_844_800, UTC))     # counted from 1904
        if scale and length not in (0, 2 ** 32 - 1, 2 ** 64 - 1):       # a recorder that was cut off writes no length
            out["seconds"] = round(length / scale)
    if label := _ai_label(raw, []):
        out["ai"] = label
    return out


POINT = re.compile(r"CARTESIAN_POINT\s{0,9}\(\s{0,9}'[^']{0,99}'\s{0,9},\s{0,9}\(([^()]{0,200})\)")


def points(path: Path) -> set:
    """Every point of a STEP model, rounded to a hundredth, so that two revisions can be compared."""
    text = path.read_text(encoding="latin1")
    return {tuple(round(float(v), 2) for v in m.split(",")) for m in POINT.findall(text) if m.count(",") == 2}


def _cad(path, name):
    raw, end = path.read_bytes(), Path(name).suffix.lower()
    if b"ISO-10303-21" not in raw[:200]:
        real = {".stl": len(raw) > 84 and (len(raw) >= 84 + 50 * int.from_bytes(raw[80:84], "little") > 84 or b"facet" in raw[:2000]), ".3mf": raw[:2] == b"PK", ".f3d": raw[:2] == b"PK",
                ".dxf": b"SECTION" in raw[:4000] or raw[:18] == b"AutoCAD Binary DXF"}.get(end, len(raw) > 1000 and end not in CAD)
        return {} if real else {"unread": "not a CAD file"}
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
    return telemetry(path.read_text(encoding="utf-8-sig", errors="replace")) or {"unread": "no readings over time"}


TIME = re.compile(r"time|stamp|date|milli|second|elapsed|^\s*(t|ms|sec|s|min)\s*([(\[].*)?$", re.I)


def _table(text: str) -> tuple[list, int]:
    """The header row and everything under it. Loggers write a few lines of their own first. -> (rows, column of the time)"""
    lines = text.splitlines(keepends=True)
    for k, line in enumerate(lines[:40]):
        sep = max(",;\t", key=line.count)
        head = next(csv.reader([line], delimiter=sep), [])
        col = next((i for i, h in enumerate(head) if TIME.search(h)), None)
        if col is None or len(head) < 2:
            continue
        rows = [r for r in csv.reader(io.StringIO("".join(lines[k + 1:])), delimiter=sep) if len(r) == len(head)]
        if len(rows) >= 9 and any(ch.isdigit() for ch in rows[0][col]):
            return [head, *rows], col
    return [], 0


def telemetry(text: str) -> dict | None:
    """A log of readings over time: when it starts, how long it runs, and whether it repeats itself."""
    rows, col = _table(text)
    if not rows:
        return None
    body = rows[1:]
    if all(re.fullmatch(r"\s*-?\d+([.,]\d+)?\s*", r[col]) for r in body):      # a plain number: a clock time, or seconds since the start
        raw = [float(r[col].replace(",", ".")) for r in body]
        size = 1e9 if raw[0] > 1e17 else 1e6 if raw[0] > 1e14 else 1e3 if raw[0] > 1e11 or re.search(r"\bms\b|_ms|milli", rows[0][col], re.I) else 1 / 60 if re.search(r"\bmin(ute)?s?\b", rows[0][col], re.I) else 1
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

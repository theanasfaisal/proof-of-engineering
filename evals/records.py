"""Build records for the tests, made from evals/records.json and evals/records_x.json in a database of their own.

The projects are invented. "photo" is a plain picture, "photo+code" shows the live code of its day, and
"photo+ai" carries the label that image generators write."""
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "demo"))


def picture(name: str, code: str | None, ai: bool) -> bytes:
    import random
    import qrcode
    from PIL import Image, ImageDraw
    from build_records import AI_LABEL
    rnd, im = random.Random(name), Image.new("RGB", (900, 600), "#b9b4a8")
    d = ImageDraw.Draw(im)
    for _ in range(9):
        x, y = rnd.randrange(800), rnd.randrange(500)
        d.rectangle((x, y, x + rnd.randrange(40, 300), y + rnd.randrange(30, 200)), fill=tuple(rnd.randrange(40, 230) for _ in range(3)))
    if code:
        q = qrcode.QRCode(border=3, box_size=7)
        q.add_data(code)
        im.paste(q.make_image().convert("RGB"), (20, 20))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88, **({"xmp": AI_LABEL} if ai else {}))
    return out.getvalue()


def build():
    from build_records import IST, block_at
    from witnessmark import record
    from witnessmark.ledger import UTC
    record.DB = ROOT / "data" / "eval-records.db"
    record.DB.unlink(missing_ok=True)
    cache = ROOT / "evals" / "blocks.json"
    blocks = json.loads(cache.read_text(encoding="utf8")) if cache.exists() else {}

    def block(t):
        key = str(int(t.timestamp()))
        if key not in blocks:
            blocks[key] = block_at(t)
        return blocks[key]

    records = [r for f in sorted((ROOT / "evals").glob("records*.json")) for r in json.loads(f.read_text(encoding="utf8"))]
    when = lambda s: datetime.fromisoformat(s).replace(tzinfo=IST).astimezone(UTC)
    times = [when(e[0]) - timedelta(minutes=m) for r in records for e in r["entries"] for m in ((0, 25) if e[4] else (0,))]
    with ThreadPoolExecutor(6) as pool:         # a few at a time, so that a new test set does not take minutes
        list(pool.map(block, times))
    cache.write_text(json.dumps(blocks, indent=1) + "\n", encoding="utf8")
    for r in records:
        record.new_record(r["name"], r["team"], r["members"], rid=r["id"], sample=True, now=when(r["entries"][0][0]) - timedelta(minutes=5))
        for i, (at, kind, who, text, pictures, extra) in enumerate(r["entries"]):
            t, kept = when(at), []
            for p in pictures:
                b = block(t - timedelta(minutes=25))
                if "+code" in p:
                    record.remember_code(r["id"], b)
                code = f"POE:{r['id'].upper()}:{record.code_for(r['id'], b['hash'])}" if "+code" in p else None
                kept.append(record.keep(io.BytesIO(picture(f"{r['id']}{i}", code, "+ai" in p)), f"photo_{i + 1}.jpg"))
            record.append(r["id"], kind, text, who[0], who=who, attached=kept, now=t, block=block(t), anchor=False, **extra)

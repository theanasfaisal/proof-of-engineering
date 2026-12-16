"""OpenTimestamps: anchors a hash in Bitcoin through public calendars. No wallet, no keys, no fee.

Calendars batch many hashes into one transaction, so a proof starts as a promise ("pending")
and becomes a Bitcoin proof within a few hours.
"""
import io
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from opentimestamps.calendar import RemoteCalendar
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpSHA256
from opentimestamps.core.serialize import BytesDeserializationContext, BytesSerializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp

from .ledger import UTC, iso, sha256
from .net import get_json

CALENDARS = ["https://alice.btc.calendar.opentimestamps.org", "https://bob.btc.calendar.opentimestamps.org",
             "https://finney.calendar.eternitywall.com"]
BLOCK_SKEW = timedelta(hours=2)   # consensus lets a block's timestamp drift this far


def commit_digest(sha: str) -> bytes:
    return sha256(b"witnessmark:commit:" + sha.encode())


def _dump(ts: Timestamp) -> bytes:
    ctx = BytesSerializationContext()
    DetachedTimestampFile(OpSHA256(), ts).serialize(ctx)
    return ctx.getbytes()


def _load(proof: bytes) -> Timestamp:
    return DetachedTimestampFile.deserialize(BytesDeserializationContext(proof)).timestamp


def stamp(digest: bytes) -> bytes:
    """Submit a 32-byte digest. Only the digest leaves the machine."""
    ts = Timestamp(digest)

    def ask(url):
        try:
            return RemoteCalendar(url).submit(digest, timeout=12)
        except Exception:
            return None
    with ThreadPoolExecutor(3) as ex:
        got = [g for g in ex.map(ask, CALENDARS) if g]
    if not got:
        raise ConnectionError("No timestamp calendar answered")
    for g in got:
        ts.merge(g)
    return _dump(ts)


def upgrade(proof: bytes) -> bytes:
    """Swap calendar promises for Bitcoin proofs where they are ready."""
    ts = _load(proof)

    def walk(node):
        for a in list(node.attestations):
            if isinstance(a, PendingAttestation) and a.uri in CALENDARS:
                try:
                    node.merge(RemoteCalendar(a.uri).get_timestamp(node.msg, timeout=12))
                except Exception:
                    pass
        for sub in list(node.ops.values()):
            walk(sub)
    if not any(isinstance(a, BitcoinBlockHeaderAttestation) for _, a in ts.all_attestations()):
        walk(ts)
    return _dump(ts)


def check(proof: bytes, digest: bytes) -> dict:
    """Verify a proof against the Bitcoin block header it names."""
    out = {"valid": False, "confirmed": False, "height": None, "time": None, "calendars": []}
    try:
        ts = _load(proof)
    except Exception:
        return out
    if ts.msg != digest:
        return out
    out["valid"] = True
    best = None
    for msg, a in ts.all_attestations():
        if isinstance(a, PendingAttestation):
            out["calendars"].append(a.uri)
        elif isinstance(a, BitcoinBlockHeaderAttestation):
            b = _block(a.height)
            if b and bytes.fromhex(b["merkle_root"])[::-1] == msg and (best is None or a.height < best[0]):
                best = (a.height, b["timestamp"])
    if best:
        out.update(confirmed=True, height=best[0], time=iso(datetime.fromtimestamp(best[1], UTC)))
    return out


def _block(height: int):
    rows = get_json(f"https://blockstream.info/api/blocks/{height}")
    return next((b for b in rows or [] if b["height"] == height), None)


def tip() -> tuple[int, str] | None:
    rows = get_json("https://blockstream.info/api/blocks/tip", max_age=300) or get_json("https://blockstream.info/api/blocks", max_age=300)
    return (rows[0]["height"], rows[0]["id"]) if rows else None

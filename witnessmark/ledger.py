"""The evidence ledger: every item the agent may cite, plus a Merkle tree over it.

Leaves are salted so that publishing the root (or one item) reveals nothing about the rest.
"""
import hashlib
import json
import secrets
from datetime import datetime, timezone

UTC = timezone.utc


def canonical(obj) -> bytes:
    """One byte-for-byte encoding, reproducible in the browser verifier."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf8")


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s: str) -> datetime:
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def day(t: datetime) -> str:
    t = t.astimezone(UTC)
    return f"{t.day} {t.strftime('%b %Y')}"


class Ledger:
    """Append-only list of evidence items. Ids are short (C12, W3) so a small model can copy them."""

    def __init__(self):
        self.items = []
        self.by_id = {}
        self._n = {}

    def add(self, prefix: str, kind: str, summary: str, time=None, source: str = "", **data) -> dict:
        self._n[prefix] = self._n.get(prefix, 0) + 1
        item = {
            "id": f"{prefix}{self._n[prefix]}",
            "kind": kind,
            "summary": summary,
            "time": iso(time) if time else None,
            "source": source,
            "data": data,
        }
        self.items.append(item)
        self.by_id[item["id"]] = item
        return item

    def kind(self, *kinds):
        return [i for i in self.items if i["kind"] in kinds]


def leaf_hash(salt_hex: str, item: dict) -> bytes:
    return sha256(b"\x00" + bytes.fromhex(salt_hex) + canonical(item))


def node_hash(a: bytes, b: bytes) -> bytes:
    return sha256(b"\x01" + a + b)


class Merkle:
    def __init__(self, items):
        self.salts = {i["id"]: secrets.token_hex(16) for i in items}
        self.index = {i["id"]: n for n, i in enumerate(items)}
        self.levels = [[leaf_hash(self.salts[i["id"]], i) for i in items] or [sha256(b"empty")]]
        while len(self.levels[-1]) > 1:
            row = self.levels[-1]
            # An odd node is promoted unchanged, never duplicated (avoids CVE-2012-2459 ambiguity).
            self.levels.append([node_hash(row[i], row[i + 1]) if i + 1 < len(row) else row[i]
                                for i in range(0, len(row), 2)])

    @property
    def root(self) -> str:
        return self.levels[-1][0].hex()

    def proof(self, item_id: str) -> list:
        n, path = self.index[item_id], []
        for row in self.levels[:-1]:
            sib = n ^ 1
            if sib < len(row):
                path.append({"side": "left" if sib < n else "right", "hash": row[sib].hex()})
            n //= 2
        return path


def verify_proof(item: dict, salt: str, path: list, root: str) -> bool:
    h = leaf_hash(salt, item)
    for step in path:
        s = bytes.fromhex(step["hash"])
        h = node_hash(s, h) if step["side"] == "left" else node_hash(h, s)
    return h.hex() == root

"""Seals a reviewed audit: Merkle root over all evidence, Ed25519 signature, Bitcoin timestamp.

The seal proves what was concluded, by whom, from which evidence, and when. It does not make a wrong
conclusion right, which is why a person must decide on every finding first.
"""
import base64
import json
import secrets
from datetime import datetime

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import ots
from .config import DATA
from .ledger import UTC, Merkle, canonical, iso, sha256, verify_proof

SEALS = DATA / "seals"
SEALS.mkdir(exist_ok=True)
KEY = DATA / "signing_key.pem"


def _key() -> Ed25519PrivateKey:
    if not KEY.exists():
        KEY.write_bytes(Ed25519PrivateKey.generate().private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return serialization.load_pem_private_key(KEY.read_bytes(), None)


def public_key() -> str:
    return _key().public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sign(digest: bytes) -> str:
    return _key().sign(digest).hex()


def signed_by(public: str, digest: bytes, signature: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public)).verify(bytes.fromhex(signature), digest)
        return True
    except Exception:
        return False


def seal(result: dict, statement: str, reviewer: str, anchor=True, issued="") -> dict:
    """`issued`: who pressed the button, as far as the server knows. A name is only typed."""
    undecided = [f["n"] + 1 for f in result["findings"] if not f["decision"]]
    if undecided:
        raise PermissionError(f"Findings {undecided} have not been reviewed. A person must decide on each one.")
    if not reviewer.strip():
        raise PermissionError("Enter the name of the reviewer.")
    led, ctx, tree = result["ledger"], result["ctx"], Merkle(result["ledger"].items)
    shown, claims = [], []
    for f in result["findings"]:
        facts = {x["id"]: x for x in f["facts"]}
        ev = list(dict.fromkeys(e for c in f["citations"] if c in facts for e in facts[c]["evidence"] if e in led.by_id))
        shown += ev
        d = f["decision"]
        claims.append({"claim": f["quote"], "kind": f["kind"], "agent_verdict": f["verdict"], "verdict": d["verdict"], "explanation": f["explanation"],
                       "evidence": ev, "reviewer_note": d.get("note") or ""})
    cand = ctx.get("candidate")
    att = {
        "type": "witnessmark/attestation/v1",
        "subject": {"source": result["overview"]["source"], "head": ctx["head"], "root": ctx["root"], "commits": sum(not c.get("entry") for c in ctx["commits"]),
                    **({"record": {k: ctx["record"][k] for k in ("id", "name", "team", "entries", "head", "sample")}} if ctx.get("record") else {}),
                    "candidate": ctx["people"][cand][0] if cand else ""},
        "statement_sha256": sha256(statement.encode("utf8")).hex(),
        "audited_at": result["at"], "sealed_at": iso(datetime.now(UTC)), "reviewer": reviewer.strip(), "issued": issued, "model": result["model"].removeprefix("poe-"),
        "claims": claims,
        "signals": [{"title": s["data"]["title"], "detail": s["data"]["detail"], "proof": s["data"]["hard"], "accepted_explanation": s["data"]["explained"] or ""} for s in led.kind("signal")],
        "ledger": {"root": tree.root, "items": len(led.items)},
        "public_key": public_key(),
    }
    digest = sha256(canonical(att))
    bundle = {
        "id": secrets.token_hex(12), "attestation": att, "digest": digest.hex(), "signature": sign(digest),
        "evidence": [{"item": led.by_id[e], "salt": tree.salts[e], "path": tree.proof(e)} for e in dict.fromkeys(shown)],
        "ots": None,
    }
    if anchor:
        try:
            bundle["ots"] = base64.b64encode(ots.stamp(digest)).decode()
        except ConnectionError:
            pass
    _save(bundle)
    return bundle


def _save(b):
    (SEALS / f"{b['id']}.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf8")


def load(seal_id: str, refresh=True) -> dict | None:
    f = SEALS / f"{seal_id}.json"
    if not seal_id.isalnum() or not f.exists():
        return None
    b = json.loads(f.read_text(encoding="utf8"))
    if refresh:
        digest = bytes.fromhex(b["digest"])
        old = base64.b64decode(b["ots"]) if b["ots"] else None
        try:
            new = ots.upgrade(old) if old else ots.stamp(digest)
        except (ConnectionError, ValueError):
            new = old
        if new and new != old:
            b["ots"] = base64.b64encode(new).decode()
            _save(b)
    return b


def verify(b: dict) -> dict:
    """The same checks the browser page runs, for the command line and the tests."""
    att = b["attestation"]
    digest = sha256(canonical(att))
    out = {"digest": digest.hex() == b["digest"], "signature": signed_by(att["public_key"], digest, b["signature"])}
    out["evidence"] = all(verify_proof(e["item"], e["salt"], e["path"], att["ledger"]["root"]) for e in b["evidence"])
    have = {e["item"]["id"] for e in b["evidence"]}
    out["complete"] = all(x in have for c in att["claims"] for x in c["evidence"])
    out["bitcoin"] = ots.check(base64.b64decode(b["ots"]), digest) if b["ots"] else {"valid": False, "confirmed": False}
    out["ok"] = out["digest"] and out["signature"] and out["evidence"] and out["complete"]
    return out

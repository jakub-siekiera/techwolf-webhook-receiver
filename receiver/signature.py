"""Ed25519 verification for TechWolf webhooks.

Per TechWolf's webhook security docs:
  message   = f"{X-Signature-Timestamp}:{X-Tenant}:{X-Event-Id}:{raw body}" (UTF-8)
  signature = hex, in X-Signature-V1; may hold several, comma-separated, during key rotation
  accept if ANY signature verifies against ANY active public key
  reject if the timestamp is older than 5 minutes (replay protection)
"""
import time
from dataclasses import dataclass

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey


class SignatureError(Exception):
    """Request failed verification. The endpoint answers 401."""


@dataclass
class SignedHeaders:
    signature: str
    timestamp: str
    tenant: str
    event_id: str


def build_message(h: SignedHeaders, body: bytes) -> bytes:
    return f"{h.timestamp}:{h.tenant}:{h.event_id}:".encode("utf-8") + body


def verify(h: SignedHeaders, body: bytes, public_keys_hex: list[str],
           max_age_seconds: int = 300, now: float | None = None) -> None:
    if not public_keys_hex:
        raise SignatureError("no public key configured")
    if not (h.signature and h.timestamp and h.tenant and h.event_id):
        raise SignatureError("missing signature headers")

    try:
        ts = int(h.timestamp)
    except ValueError:
        raise SignatureError("bad timestamp")
    now = time.time() if now is None else now
    if now - ts > max_age_seconds:
        raise SignatureError("stale request")
    if ts - now > 60:  # small allowance for clock skew
        raise SignatureError("timestamp in the future")

    message = build_message(h, body)
    keys = [VerifyKey(bytes.fromhex(k)) for k in public_keys_hex]
    for sig_hex in (s.strip() for s in h.signature.split(",")):
        try:
            sig = bytes.fromhex(sig_hex)
        except ValueError:
            continue
        for key in keys:
            try:
                key.verify(message, sig)
                return
            except BadSignatureError:
                pass
    raise SignatureError("invalid request signature")

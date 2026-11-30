"""Signs a CloudEvent the way TechWolf does, so the receiver can be tested end to end."""
import json
import time
import uuid

from nacl.signing import SigningKey


def new_keypair() -> tuple[SigningKey, str]:
    sk = SigningKey.generate()
    return sk, sk.verify_key.encode().hex()


def make_event(type_: str, data: dict, event_id: str | None = None, when: str | None = None) -> dict:
    return {
        "specversion": "1.0",
        "type": type_,
        "source": "https://techwolf.ai",
        "id": event_id or str(uuid.uuid4()),
        "time": when or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "data": data,
    }


def signed_request(event: dict, tenant: str, keys: list[SigningKey], ts: int | None = None) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    ts = ts or int(time.time())
    msg = f"{ts}:{tenant}:{event['id']}:".encode() + body
    sigs = ",".join(k.sign(msg).signature.hex() for k in keys)
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "TechWolf-Webhooks/1.0",
        "X-Event-Id": event["id"],
        "X-Tenant": tenant,
        "X-Signature-Timestamp": str(ts),
        "X-Signature-V1": sigs,
    }
    return body, headers

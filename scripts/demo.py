"""Live demo for the walkthrough video.

Starts the mock SkillEngine API (port 8001) and the receiver (port 8000),
then sends signed events the way TechWolf would and prints what happened.

    python -m scripts.demo
"""
import os
import tempfile
import threading
import time

import httpx
import uvicorn

from mock.sign import make_event, new_keypair, signed_request

sk_old, pk_old = new_keypair()
sk_new, pk_new = new_keypair()
os.environ.update({
    "TW_WEBHOOK_PUBLIC_KEYS": pk_old,
    "TW_TENANT": "acme", "TW_CLIENT_ID": "demo", "TW_CLIENT_SECRET": "demo",
    "TW_API_BASE_URL": "http://127.0.0.1:8001",
    "TW_TOKEN_URL": "http://127.0.0.1:8001/oauth/token",
    "TW_DB_PATH": os.path.join(tempfile.mkdtemp(), "demo.db"),
})

from receiver.main import app as receiver_app  # noqa: E402  (reads env above)
from mock.techwolf_api import app as mock_app  # noqa: E402


def serve(app, port):
    threading.Thread(target=uvicorn.run, args=(app,),
                     kwargs={"port": port, "log_level": "warning"}, daemon=True).start()


serve(mock_app, 8001)
serve(receiver_app, 8000)
time.sleep(1.5)

URL = "http://127.0.0.1:8000/webhooks/techwolf"
EMP = "ai.techwolf.employee.skill_profile.updated.v1"


def send(label, event, keys, ts=None, tamper=False):
    body, h = signed_request(event, "acme", keys, ts=ts)
    if tamper:
        body = body.replace(b"E-1001", b"E-9999")
    r = httpx.post(URL, content=body, headers=h)
    print(f"{label:<46} -> {r.status_code} {r.text}")


evt = make_event(EMP, {"tenant_name": "acme", "external_id": "E-1001"})
send("1. health check", make_event("ai.techwolf.health_check", {}), [sk_old])
send("2. skill profile updated (E-1001)", evt, [sk_old])
send("3. same event delivered again", evt, [sk_old])
send("4. body changed in transit", make_event(EMP, {"external_id": "E-1001"}), [sk_old], tamper=True)
send("5. replayed 10 minutes later", make_event(EMP, {"external_id": "E-1001"}), [sk_old],
     ts=int(time.time()) - 600)
send("6. key rotation: signed with new + old key", make_event(EMP, {"external_id": "E-2002"}), [sk_new, sk_old])

time.sleep(1)
store = receiver_app.state.store
print("\nStored state for E-1001:", store.entity("acme", "employee_skill_profile", "E-1001")["state"])
print("Stored state for E-2002:", store.entity("acme", "employee_skill_profile", "E-2002")["state"])

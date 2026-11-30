import time

from mock import techwolf_api
from mock.sign import make_event, new_keypair, signed_request

EMP = "ai.techwolf.employee.skill_profile.updated.v1"
URL = "/webhooks/techwolf"


def post(client, event, sk, **kw):
    body, h = signed_request(event, "acme", [sk], **kw)
    return client.post(URL, content=body, headers=h)


def test_health_check_answers_2xx(env):
    client, _, sk, _ = env
    assert post(client, make_event("ai.techwolf.health_check", {}), sk).status_code == 200


def test_bad_signature_gets_401_and_nothing_is_stored(env):
    client, app, _, drain = env
    stranger, _ = new_keypair()
    evt = make_event(EMP, {"tenant_name": "acme", "external_id": "E-1001"})
    assert post(client, evt, stranger).status_code == 401
    drain()
    assert app.state.store.event_status(evt["id"]) is None


def test_malformed_body_gets_400(env):
    client, _, sk, _ = env
    body = b"not json"
    ts = int(time.time())
    msg = f"{ts}:acme:evt-1:".encode() + body
    h = {"X-Event-Id": "evt-1", "X-Tenant": "acme", "X-Signature-Timestamp": str(ts),
         "X-Signature-V1": sk.sign(msg).signature.hex()}
    assert client.post(URL, content=body, headers=h).status_code == 400


def test_event_fetches_current_state_and_stores_it(env):
    client, app, sk, drain = env
    evt = make_event(EMP, {"tenant_name": "acme", "external_id": "E-1001"})
    assert post(client, evt, sk).status_code == 202
    drain()
    saved = app.state.store.entity("acme", "employee_skill_profile", "E-1001")
    assert saved["state"]["skills"][0]["name"] == "Python"
    assert app.state.store.event_status(evt["id"]) == "processed"
    assert techwolf_api.CALLS == ["/employees/E-1001/skill_profile"]


def test_duplicate_delivery_is_processed_once(env):
    client, _, sk, drain = env
    evt = make_event(EMP, {"tenant_name": "acme", "external_id": "E-1001"})
    assert post(client, evt, sk).status_code == 202
    assert post(client, evt, sk).json()["status"] == "duplicate"
    drain()
    assert len(techwolf_api.CALLS) == 1


def test_empty_skill_profile_is_valid(env):
    client, app, sk, drain = env
    post(client, make_event(EMP, {"tenant_name": "acme", "external_id": "E-2002"}), sk)
    drain()
    assert app.state.store.entity("acme", "employee_skill_profile", "E-2002")["state"]["skills"] == []


def test_out_of_order_event_does_not_overwrite_newer_state(env):
    client, app, sk, drain = env
    newer = make_event(EMP, {"external_id": "E-1001"}, when="2026-11-30T10:00:00Z")
    older = make_event(EMP, {"external_id": "E-1001"}, when="2026-11-30T09:00:00Z")
    post(client, newer, sk)
    post(client, older, sk)
    drain()
    assert app.state.store.entity("acme", "employee_skill_profile", "E-1001")["event_time"] == "2026-11-30T10:00:00Z"


def test_deleted_taxonomy_skill_is_stored_as_tombstone(env):
    client, app, sk, drain = env
    evt = make_event("ai.techwolf.taxonomy.skill.deleted.v1",
                     {"tenant_name": "acme", "external_id": "s-gone", "external_vendor": "workday"})
    post(client, evt, sk)
    drain()
    assert app.state.store.entity("acme", "taxonomy_skill", "s-gone")["deleted"] is True


def test_unknown_event_type_is_accepted_and_skipped(env):
    client, app, sk, drain = env
    evt = make_event("ai.techwolf.something.new.v2", {"external_id": "x"})
    assert post(client, evt, sk).status_code == 202
    drain()
    assert app.state.store.event_status(evt["id"]) == "skipped"

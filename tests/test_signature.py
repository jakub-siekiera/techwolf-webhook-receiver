import time

import pytest

from mock.sign import make_event, new_keypair, signed_request
from receiver.signature import SignatureError, SignedHeaders, verify


def headers_of(h: dict) -> SignedHeaders:
    return SignedHeaders(h["X-Signature-V1"], h["X-Signature-Timestamp"], h["X-Tenant"], h["X-Event-Id"])


def test_valid_signature_passes():
    sk, pk = new_keypair()
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [sk])
    verify(headers_of(h), body, [pk])


def test_tampered_body_fails():
    sk, pk = new_keypair()
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [sk])
    with pytest.raises(SignatureError):
        verify(headers_of(h), body.replace(b"health", b"wealth"), [pk])


def test_tenant_is_part_of_the_signed_message():
    sk, pk = new_keypair()
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [sk])
    h["X-Tenant"] = "other-tenant"
    with pytest.raises(SignatureError):
        verify(headers_of(h), body, [pk])


def test_stale_timestamp_fails_even_with_good_signature():
    sk, pk = new_keypair()
    old = int(time.time()) - 301
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [sk], ts=old)
    with pytest.raises(SignatureError, match="stale"):
        verify(headers_of(h), body, [pk])


def test_key_rotation_any_signature_any_key():
    old_sk, old_pk = new_keypair()
    new_sk, new_pk = new_keypair()
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [new_sk, old_sk])
    verify(headers_of(h), body, [old_pk])   # receiver not yet updated
    verify(headers_of(h), body, [new_pk])   # receiver already moved to the new key


def test_unknown_key_fails():
    sk, _ = new_keypair()
    _, other_pk = new_keypair()
    body, h = signed_request(make_event("ai.techwolf.health_check", {}), "acme", [sk])
    with pytest.raises(SignatureError):
        verify(headers_of(h), body, [other_pk])

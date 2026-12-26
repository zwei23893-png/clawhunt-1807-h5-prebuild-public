#!/usr/bin/env python3
"""Contract smoke tests for the 1807 mock (stdlib only; assumes mock on :8000)."""
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:8000"


def call(method, path, body=None):
    data = json.dumps(body or {}).encode("utf-8") if method != "GET" else None
    req = Request(BASE + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=10) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, json.loads(raw)


def main():
    status, health = call("GET", "/api/v1/health")
    assert status == 200 and health["status"] == "ok"
    print("PASS health")

    status, created = call("POST", "/api/v1/agent/sessions", {"source_channel": "poster"})
    assert status == 200 and created["session_id"].startswith("sess-")
    sid = created["session_id"]
    print("PASS POST /api/v1/agent/sessions")

    try:
        call("POST", "/api/v1/candidates/me", {"session_id": sid, "fields": {"name": "张三"}})
        raise AssertionError("expected 403")
    except HTTPError as error:
        body = json.loads(error.read().decode("utf-8"))
        assert error.code == 403 and body.get("code") == "consent_required"
        print("PASS candidate update blocked before consent")

    status, consent = call("POST", "/api/v1/consent", {
        "session_id": sid, "consent_version": "v1", "consent_at": "2026-12-26T00:00:00Z", "accepted": True
    })
    assert status == 200 and consent["accepted"] is True and consent["consent_version"] == "v1"
    assert consent.get("consent_at") == "2026-12-26T00:00:00Z"
    print("PASS POST /api/v1/consent")

    # Out-of-order fields: correcting birth_ym first must still ask for phone after name.
    status, created2 = call("POST", "/api/v1/agent/sessions", {})
    sid2 = created2["session_id"]
    call("POST", "/api/v1/consent", {"session_id": sid2, "consent_version": "v1", "consent_at": "2026-12-26T00:00:00Z", "accepted": True})
    status, corrected = call("POST", "/api/v1/candidates/me", {"session_id": sid2, "fields": {"birth_ym": "1998-06"}})
    assert status == 200 and corrected["progress"]["done"] == 1
    status, gap_reply = call("POST", f"/api/v1/agent/sessions/{sid2}/messages", {"text": "张三"})
    assert status == 200 and gap_reply["next_field"] == "phone" and gap_reply["progress"]["done"] == 2
    assert "手机号" in gap_reply["reply"]
    print("PASS corrected field still asks the first missing field")

    try:
        call("POST", "/api/v1/bookings", {"session_id": sid, "station_id": "st-001", "slot_start": "09:00"})
        raise AssertionError("expected 409")
    except HTTPError as error:
        body = json.loads(error.read().decode("utf-8"))
        assert error.code == 409 and body.get("code") == "registration_incomplete"
        print("PASS booking blocked before 7 registration fields")

    values = ["张三", "13800000000", "1998-06", "高新区", "全职", "有", "有"]
    status, first = call("POST", f"/api/v1/agent/sessions/{sid}/messages", {"text": values[0]})
    assert status == 200 and "progress" in first and "reply" in first
    assert "手机号" in first["reply"], "reply must use a Chinese field label"
    status, control = call("POST", f"/api/v1/agent/sessions/{sid}/messages", {"text": "继续报名"})
    assert status == 200 and control["progress"]["done"] == 1, "control phrase must not be stored as an answer"
    last = control
    for value in values[1:]:
        status, last = call("POST", f"/api/v1/agent/sessions/{sid}/messages", {"text": value})
        assert status == 200 and "progress" in last and "reply" in last
    assert last["completed"] is True and last["progress"]["done"] == 7 and len(last["progress"]["fields"]) == 7
    print("PASS agent messages: 7/7 progress + completed")

    status, policy = call("POST", f"/api/v1/agent/sessions/{sid}/messages", {"text": "报名政策是什么"})
    assert status == 200 and policy.get("policy", {}).get("source") and policy.get("policy", {}).get("disclaimer")
    assert "policy_card" not in policy.get("actions", []), "actions must use the contract enum"
    print("PASS policy card payload with source and disclaimer")

    status, stations = call("GET", "/api/v1/stations")
    assert status == 200 and len(stations["stations"]) == 3
    station = stations["stations"][0]
    status, booking = call("POST", "/api/v1/bookings", {
        "session_id": sid, "station_id": station["id"], "slot_start": station["slots"][0]
    })
    assert status == 200 and booking["booking"]["status"] == "booked"
    bid = booking["booking"]["id"]
    print("PASS stations + booking")

    try:
        call("POST", "/api/v1/bookings", {
            "session_id": sid, "station_id": station["id"], "slot_start": "23:59"
        })
        raise AssertionError("expected 400")
    except HTTPError as error:
        assert error.code == 400
    status, old_after_failure = call("GET", f"/api/v1/bookings/{bid}")
    assert status == 200 and old_after_failure["booking"]["status"] == "booked"
    status, rebooked = call("POST", "/api/v1/bookings", {
        "session_id": sid, "station_id": station["id"], "slot_start": station["slots"][1]
    })
    assert status == 200 and rebooked["booking"]["status"] == "booked"
    status, old_after_rebook = call("GET", f"/api/v1/bookings/{bid}")
    assert old_after_rebook["booking"]["status"] == "cancelled"
    bid = rebooked["booking"]["id"]
    print("PASS failed rebook keeps old booking; successful rebook auto-cancels it")

    status, cancelled = call("POST", f"/api/v1/bookings/{bid}/cancel")
    assert status == 200 and cancelled["booking"]["status"] == "cancelled"
    print("PASS cancel booking")

    status, tok = call("POST", "/api/v1/vault/tokenize", {"type": "phone", "value": "13800000000"})
    assert status == 200 and tok["token"].startswith("tok_") and tok["masked"] == "138****0000"
    status, detok = call("POST", "/api/v1/vault/detokenize", {"token": tok["token"], "reason": "audit"})
    assert status == 200 and detok["audit"] is True and detok["value"] == "138****0000"
    print("PASS vault tokenize/detokenize (mock)")

    status, handoff = call("POST", "/api/v1/handoff", {"session_id": sid, "accepted": True})
    assert status == 200 and handoff["status"] == "handoff_requested"
    print("PASS handoff")

    status, updated = call("POST", "/api/v1/candidates/me", {"session_id": sid, "fields": {"name": "李四"}})
    assert status == 200 and updated["fields"]["name"] == "李四" and updated["progress"]["done"] == 7
    print("PASS candidate correction syncs backend progress")

    status, cleared = call("POST", "/api/v1/candidates/me", {"session_id": sid, "fields": {"phone": "   "}})
    assert status == 200 and cleared["progress"]["done"] == 6 and "phone" not in cleared["fields"]
    status, restored = call("POST", "/api/v1/candidates/me", {"session_id": sid, "fields": {"phone": "13800000000"}})
    assert status == 200 and restored["progress"]["done"] == 7
    print("PASS empty correction value does not count as complete")

    try:
        call("POST", "/api/v1/consent", {})
        raise AssertionError("expected 422")
    except HTTPError as error:
        body = json.loads(error.read().decode("utf-8"))
        assert error.code == 422 and body.get("code") == "validation_error"
        print("PASS 422 validation error body is top-level {code, message}")

    try:
        call("POST", "/api/v1/consent", {"session_id": "missing", "accepted": True})
        raise AssertionError("expected 404")
    except HTTPError as error:
        body = json.loads(error.read().decode("utf-8"))
        assert error.code == 404 and body.get("code") == "session_not_found" and "message" in body
        print("PASS error body is top-level {code, message}")

    status, revoked = call("POST", "/api/v1/rights/revoke", {"session_id": sid})
    assert status == 200 and revoked["revoked"] is True
    print("PASS revoke rights")
    try:
        call("POST", "/api/v1/consent", {"session_id": sid, "accepted": True})
        raise AssertionError("expected 404 after revoke")
    except HTTPError as error:
        assert error.code == 404
        print("PASS revoked session is deleted on the server")

    print("RESULT: PASS (all contract smoke checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

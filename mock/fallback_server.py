#!/usr/bin/env python3
"""Dependency-free local mock for the 1807 H5 prebuild.

It mirrors the FastAPI mock in app.py on port 8000 so the prototype can be
demonstrated on a machine where FastAPI is not installed yet. Production /
Docker delivery uses app.py.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
import json
import uuid
from datetime import datetime, timezone

FIELDS = ["name", "phone", "birth_ym", "area_text", "job_type", "has_ebike", "health_cert"]
FIELDS_ZH = {
    "name": "姓名",
    "phone": "手机号",
    "birth_ym": "出生年月（YYYY-MM）",
    "area_text": "所在区域（区/街道）",
    "job_type": "工作类型（全职/兼职/待定）",
    "has_ebike": "是否有电动车（是/否）",
    "health_cert": "健康证状态（无/有/办理中/未知）",
}
SESSIONS = {}
BOOKINGS = {}
TOKENS = {}
STATIONS = [
    {"id": "st-001", "name": "高新站", "lat": 30.5728, "lng": 104.0668, "distance_km": 1.2, "open_quota": 8, "slots": ["09:00", "10:30", "14:00"]},
    {"id": "st-002", "name": "滨江站", "lat": 30.5581, "lng": 104.0835, "distance_km": 2.4, "open_quota": 5, "slots": ["09:30", "11:00", "15:30"]},
    {"id": "st-003", "name": "城北站", "lat": 30.6012, "lng": 104.0491, "distance_km": 3.8, "open_quota": 12, "slots": ["10:00", "13:30", "16:00"]},
]
POLICY = "根据现行骑手招募政策：年满 18 周岁、身体健康、无犯罪记录即可报名；是否录用由招聘专员人工确认，AI 只负责信息收集与预约。"
POLICY_WORDS = ["政策", "条件", "年龄", "健康证", "要求", "怎么办"]


def err(code, message):
    return {"code": code, "message": message}


def mask(kind, value):
    if kind == "phone" and len(value) >= 7:
        return value[:3] + "****" + value[-4:]
    if kind == "name" and value:
        return value[0] + "**"
    return "***"


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def quick_replies(field):
    return {
        "job_type": ["全职", "兼职", "待定"],
        "has_ebike": ["有", "没有"],
        "health_cert": ["有", "办理中", "没有", "未知"],
        "birth_ym": ["1998-06", "1995-03"],
    }.get(field, [])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return {}

    def do_OPTIONS(self):
        self._send(200, {})

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/v1/health":
            return self._send(200, {"status": "ok", "time": now_iso()})
        if path == "/api/v1/stations":
            return self._send(200, {"stations": STATIONS})
        return self._send(404, err("not_found", "not found"))

    def do_POST(self):
        path = urlparse(self.path).path
        body = self._body()
        if path == "/api/v1/agent/sessions":
            sid = f"sess-{uuid.uuid4().hex[:10]}"
            candidate_id = str(uuid.uuid4())
            SESSIONS[sid] = {
                "id": sid,
                "candidate_id": candidate_id,
                "source_channel": body.get("source_channel") or "direct",
                "consent_version": None,
                "consent_at": None,
                "fields": {},
                "progress": {"done": 0, "total": len(FIELDS), "fields": []},
            }
            return self._send(200, {"session_id": sid, "candidate_id": candidate_id})
        if path == "/api/v1/consent":
            sid = body.get("session_id", "")
            session = SESSIONS.get(sid)
            if not session:
                return self._send(404, err("session_not_found", "会话不存在"))
            if not body.get("accepted", True):
                return self._send(200, {"accepted": False, "exit": "phone_consult", "message": "您已拒绝授权，可拨打 400-000-0000 电话咨询。"})
            session["consent_version"] = body.get("consent_version", "v1")
            session["consent_at"] = body.get("consent_at") or now_iso()
            return self._send(200, {"accepted": True, "consent_version": session["consent_version"], "consent_at": session["consent_at"]})
        if path.startswith("/api/v1/agent/sessions/") and path.endswith("/messages"):
            sid = path.split("/")[5]
            session = SESSIONS.get(sid)
            if not session:
                return self._send(404, err("session_not_found", "会话不存在"))
            if not session.get("consent_at"):
                return self._send(403, err("consent_required", "请先同意告知同意页后开始。"))
            text = str(body.get("text", "")).strip()
            if not text:
                return self._send(422, err("empty_message", "请输入内容"))
            if any(k in text for k in POLICY_WORDS):
                fields = list(session["fields"].keys())
                return self._send(200, {
                    "reply": POLICY,
                    "quick_replies": ["继续报名", "转人工", "查看站点"],
                    "progress": {"done": len(fields), "total": len(FIELDS), "fields": fields},
                    "actions": ["handoff"],
                    "policy": {"answer": POLICY, "source": "骑手招募政策 v1 · 第 2 条", "disclaimer": "政策回答仅供参考，最终以招聘专员人工确认为准。"},
                })
            next_field = next((f for f in FIELDS if f not in session["fields"]), None)
            if text in ("查看站点", "继续报名", "继续", "转人工") and next_field is not None:
                done = len(session["fields"])
                fields = list(session["fields"].keys())
                if text == "查看站点":
                    return self._send(200, {"reply": "请先完成 7 项报名信息，再查看站点和预约时段。", "quick_replies": ["继续报名", "转人工"], "progress": {"done": done, "total": len(FIELDS), "fields": fields}, "actions": [], "next_field": next_field})
                if text == "转人工":
                    return self._send(200, {"reply": "已为您转接人工，招聘专员会尽快联系您。", "quick_replies": [], "progress": {"done": done, "total": len(FIELDS), "fields": fields}, "actions": ["handoff"], "next_field": next_field})
                return self._send(200, {"reply": f"好的，继续报名。请告诉我您的{FIELDS_ZH[next_field]}。", "quick_replies": quick_replies(next_field), "progress": {"done": done, "total": len(FIELDS), "fields": fields}, "actions": [], "next_field": next_field})
            if next_field and text:
                session["fields"][next_field] = text
            done = len(session["fields"])
            fields = list(session["fields"].keys())
            pending = next((f for f in FIELDS if f not in session["fields"]), None)
            if pending is None:
                return self._send(200, {
                    "reply": "信息已收集完成，下面是可选站点和预约时段。",
                    "quick_replies": ["查看站点", "转人工"],
                    "progress": {"done": done, "total": len(FIELDS), "fields": fields},
                    "actions": ["show_stations"],
                    "completed": True,
                })
            return self._send(200, {
                "reply": f"已记录。请告诉我您的{FIELDS_ZH[pending]}。",
                "quick_replies": quick_replies(pending),
                "progress": {"done": done, "total": len(FIELDS), "fields": fields},
                "actions": ["handoff"],
                "next_field": pending,
            })
        if path == "/api/v1/bookings":
            sid = body.get("session_id", "")
            if sid not in SESSIONS:
                return self._send(404, err("session_not_found", "会话不存在"))
            session = SESSIONS[sid]
            if not session.get("consent_at"):
                return self._send(403, err("consent_required", "请先同意告知同意页后开始。"))
            missing = [FIELDS_ZH[f] for f in FIELDS if not str(session["fields"].get(f, "")).strip()]
            if missing:
                return self._send(409, err("registration_incomplete", "请先完成 7 项报名信息：" + "、".join(missing)))
            station = next((s for s in STATIONS if s["id"] == body.get("station_id")), None)
            if not station:
                return self._send(404, err("station_not_found", "站点不存在"))
            slot = body.get("slot_start")
            if slot not in station["slots"]:
                return self._send(400, err("slot_unavailable", "时段不可用"))
            for existing in BOOKINGS.values():
                if existing.get("session_id") == sid and existing.get("status") == "booked":
                    existing["status"] = "cancelled"
            bid = f"bk-{uuid.uuid4().hex[:10]}"
            booking = {
                "id": bid,
                "session_id": sid,
                "candidate_id": session.get("candidate_id"),
                "station_id": station["id"],
                "station_name": station["name"],
                "slot_start": slot,
                "status": "booked",
                "created_at": now_iso(),
            }
            BOOKINGS[bid] = booking
            return self._send(200, {"booking": booking, "notice": "请携带身份证提前 10 分钟到站；站长虚拟号：400-000-0000。"})
        if path.startswith("/api/v1/bookings/") and path.endswith("/cancel"):
            bid = path.split("/")[4]
            booking = BOOKINGS.get(bid)
            if not booking:
                return self._send(404, err("booking_not_found", "预约不存在"))
            booking["status"] = "cancelled"
            return self._send(200, {"booking": booking})
        if path == "/api/v1/handoff":
            return self._send(200, {"status": "handoff_requested", "message": "已转人工，招聘专员会尽快联系您。", "session_id": body.get("session_id")})
        if path == "/api/v1/candidates/me":
            sid = body.get("session_id", "")
            session = SESSIONS.get(sid)
            if not session:
                return self._send(404, err("session_not_found", "会话不存在"))
            if not session.get("consent_at"):
                return self._send(403, err("consent_required", "请先同意告知同意页后开始。"))
            for key, value in (body.get("fields") or {}).items():
                if key in FIELDS:
                    cleaned = str(value).strip()
                    if cleaned:
                        session["fields"][key] = cleaned
                    else:
                        session["fields"].pop(key, None)
            done = len([f for f in FIELDS if str(session["fields"].get(f, "")).strip()])
            return self._send(200, {"session_id": sid, "fields": session["fields"], "progress": {"done": done, "total": len(FIELDS), "fields": list(session["fields"].keys())}})
        if path == "/api/v1/rights/revoke":
            sid = body.get("session_id", "")
            for booking in BOOKINGS.values():
                if booking.get("session_id") == sid and booking.get("status") == "booked":
                    booking["status"] = "cancelled"
            SESSIONS.pop(sid, None)
            return self._send(200, {"revoked": True, "session_id": sid})
        if path == "/api/v1/vault/tokenize":
            token = f"tok_{uuid.uuid4().hex[:12]}"
            TOKENS[token] = {"type": body.get("type"), "value": body.get("value", "")}
            return self._send(200, {"token": token, "type": body.get("type"), "masked": mask(body.get("type"), body.get("value", ""))})
        if path == "/api/v1/vault/detokenize":
            item = TOKENS.get(body.get("token"))
            value = mask(item["type"], item["value"]) if item else "***"
            return self._send(200, {"value": value, "reason": body.get("reason"), "audit": True})
        return self._send(404, err("not_found", "not found"))


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("mock fallback on http://127.0.0.1:8000")
    server.serve_forever()

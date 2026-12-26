from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import uuid

app = FastAPI(title="ClawHunt 1807 H5 Prebuild Mock", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        body = {"code": detail.get("code", "error"), "message": detail.get("message", str(detail))}
    else:
        body = {"code": "error", "message": str(detail)}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"code": "validation_error", "message": "请求参数校验失败"})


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
SESSIONS: Dict[str, Dict[str, Any]] = {}
BOOKINGS: Dict[str, Dict[str, Any]] = {}
TOKENS: Dict[str, Dict[str, str]] = {}
POLICY = (
    "根据现行骑手招募政策：年满 18 周岁、身体健康、无犯罪记录即可报名；"
    "是否录用由招聘专员人工确认，AI 只负责信息收集与预约。"
)
STATIONS = [
    {"id": "st-001", "name": "高新站", "lat": 30.5728, "lng": 104.0668, "distance_km": 1.2, "open_quota": 8, "slots": ["09:00", "10:30", "14:00"]},
    {"id": "st-002", "name": "滨江站", "lat": 30.5581, "lng": 104.0835, "distance_km": 2.4, "open_quota": 5, "slots": ["09:30", "11:00", "15:30"]},
    {"id": "st-003", "name": "城北站", "lat": 30.6012, "lng": 104.0491, "distance_km": 3.8, "open_quota": 12, "slots": ["10:00", "13:30", "16:00"]},
]
POLICY_WORDS = ["政策", "条件", "年龄", "健康证", "要求", "怎么办"]
CONTROL_REPLIES = {"继续报名", "继续", "查看站点", "转人工"}


class SessionBody(BaseModel):
    source_channel: Optional[str] = None


class UpdateCandidateBody(BaseModel):
    session_id: str
    fields: Dict[str, str]


class RevokeBody(BaseModel):
    session_id: str


class ConsentBody(BaseModel):
    session_id: str
    consent_version: str = "v1"
    consent_at: Optional[str] = None
    accepted: bool = True


class MessageBody(BaseModel):
    text: str


class BookingBody(BaseModel):
    session_id: str
    station_id: str
    slot_start: str


class TokenizeBody(BaseModel):
    type: str
    value: str


class DetokenizeBody(BaseModel):
    token: str
    reason: str


class HealthResponse(BaseModel):
    status: str
    time: str


class SessionResponse(BaseModel):
    session_id: str
    candidate_id: Optional[str] = None


class ConsentResponse(BaseModel):
    accepted: bool
    consent_version: Optional[str] = None
    consent_at: Optional[str] = None
    exit: Optional[str] = None
    message: Optional[str] = None


class MessageResponse(BaseModel):
    reply: str
    quick_replies: List[str] = Field(default_factory=list)
    progress: Dict[str, Any]
    actions: List[str] = Field(default_factory=list)
    policy: Optional[Dict[str, str]] = None
    completed: Optional[bool] = None
    next_field: Optional[str] = None
    pending_label: Optional[str] = None
    session_progress: Optional[Dict[str, Any]] = None


class StationsResponse(BaseModel):
    stations: List[Dict[str, Any]]


class BookingResponse(BaseModel):
    booking: Dict[str, Any]
    notice: Optional[str] = None


class CancelResponse(BaseModel):
    booking: Dict[str, Any]


class TokenizeResponse(BaseModel):
    token: str
    type: str
    masked: str


class DetokenizeResponse(BaseModel):
    value: str
    reason: str
    audit: bool


class CandidateResponse(BaseModel):
    session_id: str
    fields: Dict[str, str]
    progress: Dict[str, Any]


class RevokeResponse(BaseModel):
    revoked: bool
    session_id: str


class HandoffResponse(BaseModel):
    status: str
    message: str
    session_id: Optional[str] = None


def _session_or_404(session_id: str) -> Dict[str, Any]:
    session = SESSIONS.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "会话不存在"})
    return session


@app.get("/api/v1/health", response_model=HealthResponse)
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@app.post("/api/v1/consent", response_model=ConsentResponse)
def consent(body: ConsentBody):
    session = _session_or_404(body.session_id)
    if not body.accepted:
        return {"accepted": False, "exit": "phone_consult", "message": "您已拒绝授权，可拨打 400-000-0000 电话咨询。"}
    session["consent_version"] = body.consent_version
    session["consent_at"] = body.consent_at or datetime.now(timezone.utc).isoformat()
    return {"accepted": True, "consent_version": session["consent_version"], "consent_at": session["consent_at"]}


@app.post("/api/v1/agent/sessions", response_model=SessionResponse)
def create_session(body: Optional[SessionBody] = None):
    session_id = f"sess-{uuid.uuid4().hex[:10]}"
    candidate_id = str(uuid.uuid4())
    SESSIONS[session_id] = {
        "id": session_id,
        "candidate_id": candidate_id,
        "source_channel": (body.source_channel if body and body.source_channel else "direct"),
        "consent_version": None,
        "consent_at": None,
        "fields": {},
        "progress": {"done": 0, "total": len(FIELDS), "fields": []},
    }
    return {"session_id": session_id, "candidate_id": candidate_id}


@app.post("/api/v1/agent/sessions/{session_id}/messages", response_model=MessageResponse)
def send_message(session_id: str, body: MessageBody):
    session = _session_or_404(session_id)
    if not session.get("consent_at"):
        raise HTTPException(status_code=403, detail={"code": "consent_required", "message": "请先同意告知同意页后开始。"})
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail={"code": "empty_message", "message": "请输入内容"})
    fields = session["fields"]
    next_field = next((f for f in FIELDS if f not in fields), None)
    done = len(fields)
    common = {
        "reply": "",
        "quick_replies": [],
        "progress": {"done": done, "total": len(FIELDS), "fields": list(fields.keys())},
        "actions": [],
    }
    # Handle policy question early.
    if any(k in text for k in POLICY_WORDS):
        return {
            "reply": POLICY,
            "quick_replies": ["继续报名", "转人工", "查看站点"],
            "progress": {"done": done, "total": len(FIELDS), "fields": list(fields.keys())},
            "actions": ["handoff"],
            "policy": {
                "answer": POLICY,
                "source": "骑手招募政策 v1 · 第 2 条",
                "disclaimer": "政策回答仅供参考，最终以招聘专员人工确认为准。",
            },
            "session_progress": {"done": done, "total": len(FIELDS), "fields": list(fields.keys())},
        }
    if text in ("查看站点", "继续报名", "继续", "转人工") and next_field is not None:
        # Control phrases must not be stored as an answer.
        if text == "查看站点":
            common.update({
                "reply": "请先完成 7 项报名信息，再查看站点和预约时段。",
                "actions": [],
                "quick_replies": ["继续报名", "转人工"],
                "next_field": next_field,
                "pending_label": FIELDS_ZH[next_field],
            })
        elif text == "转人工":
            common.update({
                "reply": "已为您转接人工，招聘专员会尽快联系您。",
                "actions": ["handoff"],
                "next_field": next_field,
                "pending_label": FIELDS_ZH[next_field],
            })
        else:
            common.update({
                "reply": f"好的，继续报名。请告诉我您的{FIELDS_ZH[next_field]}。",
                "quick_replies": _quick_replies(next_field),
                "next_field": next_field,
                "pending_label": FIELDS_ZH[next_field],
            })
        return common
    if text in CONTROL_REPLIES and next_field is None:
        if text == "转人工":
            return {"reply": "已为您转接人工，招聘专员会尽快联系您。", "quick_replies": [], "progress": common["progress"], "actions": ["handoff"]}
        if text == "查看站点":
            return {"reply": "信息已收集完成，下面是可选站点和预约时段。", "quick_replies": [], "progress": common["progress"], "actions": ["show_stations"], "completed": True}
    if next_field is not None and text:
        fields[next_field] = text
    done = len(fields)
    pending = next((f for f in FIELDS if f not in fields), None)
    if pending is None:
        return {
            "reply": "信息已收集完成，下面是可选站点和预约时段。",
            "quick_replies": ["查看站点", "转人工"],
            "progress": {"done": done, "total": len(FIELDS), "fields": list(fields.keys())},
            "actions": ["show_stations"],
            "completed": True,
        }
    return {
        "reply": f"已记录。请告诉我您的{FIELDS_ZH[pending]}。",
        "quick_replies": _quick_replies(pending),
        "progress": {"done": done, "total": len(FIELDS), "fields": list(fields.keys())},
        "actions": ["handoff"],
        "next_field": pending,
        "pending_label": FIELDS_ZH[pending],
    }


def _quick_replies(field: str) -> List[str]:
    if field == "job_type":
        return ["全职", "兼职", "待定"]
    if field == "has_ebike":
        return ["有", "没有"]
    if field == "health_cert":
        return ["有", "办理中", "没有", "未知"]
    if field == "birth_ym":
        return ["1998-06", "1995-03"]
    return []


@app.get("/api/v1/stations", response_model=StationsResponse)
def list_stations():
    return {"stations": STATIONS}


@app.post("/api/v1/bookings", response_model=BookingResponse)
def create_booking(body: BookingBody):
    session = _session_or_404(body.session_id)
    if not session.get("consent_at"):
        raise HTTPException(status_code=403, detail={"code": "consent_required", "message": "请先同意告知同意页后开始。"})
    missing = [FIELDS_ZH[f] for f in FIELDS if not str(session["fields"].get(f, "")).strip()]
    if missing:
        raise HTTPException(status_code=409, detail={"code": "registration_incomplete", "message": "请先完成 7 项报名信息：" + "、".join(missing)})
    station = next((s for s in STATIONS if s["id"] == body.station_id), None)
    if not station:
        raise HTTPException(status_code=404, detail={"code": "station_not_found", "message": "站点不存在"})
    if body.slot_start not in station["slots"]:
        raise HTTPException(status_code=400, detail={"code": "slot_unavailable", "message": "时段不可用"})
    for existing in BOOKINGS.values():
        if existing.get("session_id") == body.session_id and existing.get("status") == "booked":
            existing["status"] = "cancelled"
    booking_id = f"bk-{uuid.uuid4().hex[:10]}"
    booking = {
        "id": booking_id,
        "session_id": body.session_id,
        "candidate_id": session.get("candidate_id"),
        "station_id": station["id"],
        "station_name": station["name"],
        "slot_start": body.slot_start,
        "status": "booked",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    BOOKINGS[booking_id] = booking
    return {"booking": booking, "notice": "请携带身份证提前 10 分钟到站；站长虚拟号：400-000-0000。"}


@app.post("/api/v1/bookings/{booking_id}/cancel", response_model=CancelResponse)
def cancel_booking(booking_id: str):
    booking = BOOKINGS.get(booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail={"code": "booking_not_found", "message": "预约不存在"})
    booking["status"] = "cancelled"
    return {"booking": booking}


@app.get("/api/v1/bookings/{booking_id}", response_model=CancelResponse)
def get_booking(booking_id: str):
    booking = BOOKINGS.get(booking_id)
    if not booking:
        raise HTTPException(status_code=404, detail={"code": "booking_not_found", "message": "预约不存在"})
    return {"booking": booking}


@app.post("/api/v1/vault/tokenize", response_model=TokenizeResponse)
def tokenize(body: TokenizeBody):
    token = f"tok_{uuid.uuid4().hex[:12]}"
    TOKENS[token] = {"type": body.type, "value": body.value}
    return {"token": token, "type": body.type, "masked": _mask(body.type, body.value)}


@app.post("/api/v1/vault/detokenize", response_model=DetokenizeResponse)
def detokenize(body: DetokenizeBody):
    item = TOKENS.get(body.token)
    masked = _mask(item["type"], item["value"]) if item else "***"
    return {"value": masked, "reason": body.reason, "audit": True}


def _mask(kind: str, value: str) -> str:
    if kind == "phone" and len(value) >= 7:
        return value[:3] + "****" + value[-4:]
    if kind == "name" and value:
        return value[0] + "**"
    return "***"


@app.post("/api/v1/candidates/me", response_model=CandidateResponse)
def update_candidate(body: UpdateCandidateBody):
    session = _session_or_404(body.session_id)
    if not session.get("consent_at"):
        raise HTTPException(status_code=403, detail={"code": "consent_required", "message": "请先同意告知同意页后开始。"})
    for key, value in body.fields.items():
        if key in FIELDS:
            cleaned = str(value).strip()
            if cleaned:
                session["fields"][key] = cleaned
            else:
                session["fields"].pop(key, None)
    done = len([f for f in FIELDS if str(session["fields"].get(f, "")).strip()])
    return {
        "session_id": body.session_id,
        "fields": session["fields"],
        "progress": {"done": done, "total": len(FIELDS), "fields": list(session["fields"].keys())},
    }


@app.post("/api/v1/rights/revoke", response_model=RevokeResponse)
def revoke_rights(body: RevokeBody):
    for booking in BOOKINGS.values():
        if booking.get("session_id") == body.session_id and booking.get("status") == "booked":
            booking["status"] = "cancelled"
    SESSIONS.pop(body.session_id, None)
    return {"revoked": True, "session_id": body.session_id}


@app.post("/api/v1/handoff", response_model=HandoffResponse)
def handoff(body: ConsentBody):
    return {"status": "handoff_requested", "message": "已转人工，招聘专员会尽快联系您。", "session_id": body.session_id}


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    schemas["ErrorResponse"] = {
        "title": "ErrorResponse",
        "type": "object",
        "properties": {"code": {"type": "string"}, "message": {"type": "string"}},
        "required": ["code", "message"],
    }
    for methods in schema.get("paths", {}).values():
        for operation in methods.values():
            if isinstance(operation, dict) and isinstance(operation.get("responses"), dict) and "422" in operation["responses"]:
                operation["responses"]["422"] = {
                    "description": "Validation Error",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                }
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi

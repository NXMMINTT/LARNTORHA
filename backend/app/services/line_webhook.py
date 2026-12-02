"""LINE webhook events (CLAUDE.md §6.2)."""

import base64
import hashlib
import hmac
import logging
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs

from app.deps import Deps
from app.domain.line_cards import osm_request_alert
from app.domain.models import NotificationLog
from app.line_client import text
from app.services.alerts import acknowledge
from app.services.line_menu import handle_menu

log = logging.getLogger("larntorha.webhook")

CODE_RE = re.compile(r"LTH-\d{6}", re.IGNORECASE)
ELDER_CODE_RE = re.compile(r"LTE-\d{6}", re.IGNORECASE)  # the elder's own LINE (§00.1)
DISCLAIMER = "หลานโทรหาไม่ใช่สายด่วนและไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง หากฉุกเฉินโทร 1669"
WELCOME = (
    "ยินดีต้อนรับสู่หลานโทรหา 🙏\n"
    "กรุณาพิมพ์รหัสเชื่อม LINE ที่ได้รับตอนสมัคร (เช่น LTH-123456) เพื่อรับสรุปการโทรทุกวัน\n\n" + DISCLAIMER
)
ONLY_SUMMARIES = "ช่องทางนี้ใช้รับสรุปการโทรเท่านั้น หากฉุกเฉินโทร 1669"


def signature_ok(secret: str, body: bytes, signature: str | None) -> bool:
    if not secret or not signature:
        return False
    expected = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, signature)


def handle_events(deps: Deps, events: list[dict[str, Any]]) -> None:
    for ev in events:
        try:
            _handle(deps, ev)
        except Exception:
            log.exception("webhook event failed type=%s", ev.get("type"))


def _reply(deps: Deps, ev: dict[str, Any], message: str) -> None:
    token = ev.get("replyToken")
    if token:
        deps.line.reply(token, [text(message)])


def _handle(deps: Deps, ev: dict[str, Any]) -> None:
    kind = ev.get("type")
    user_id = (ev.get("source") or {}).get("userId")
    if kind == "follow":
        _reply(deps, ev, WELCOME)
    elif kind == "message" and (ev.get("message") or {}).get("type") == "text" and user_id:
        _link(deps, ev, user_id, ev["message"].get("text", ""))
    elif kind == "postback" and user_id:
        _postback(deps, ev, user_id, (ev.get("postback") or {}).get("data", ""))


TOO_MANY_CODES = "ใส่รหัสไม่ถูกหลายครั้งแล้ว กรุณารอ 15 นาทีแล้วลองใหม่ หรือขอรหัสจาก อสม. อีกครั้ง"


def _link(deps: Deps, ev: dict[str, Any], user_id: str, message: str) -> None:
    """A link code in a message. Only wrong codes count toward the limit (code review S4)."""
    if not (ELDER_CODE_RE.search(message) or CODE_RE.search(message)):
        _reply(deps, ev, ONLY_SUMMARIES)
        return
    key = f"link|{user_id}"
    if not deps.link_limiter.allow(key):
        _reply(deps, ev, TOO_MANY_CODES)
        return
    if _try_link(deps, ev, user_id, message):
        deps.link_limiter.forget(key)


def _try_link(deps: Deps, ev: dict[str, Any], user_id: str, message: str) -> bool:
    """True when a code linked this LINE user."""
    e = ELDER_CODE_RE.search(message)
    if e:
        elder_id = deps.repo.link_elder_line(e.group(0).upper(), user_id, datetime.now(UTC))
        elder = deps.repo.get_elder(elder_id) if elder_id else None
        if elder is None:
            _reply(deps, ev, "รหัสไม่ถูกต้องหรือหมดอายุแล้ว กรุณาขอรหัสใหม่จาก อสม.")
            return False
        _reply(
            deps,
            ev,
            f"เชื่อม LINE ของ{elder.name}สำเร็จ ✅ เมื่อน้องหลานโทรมา จะมีข้อความให้กดรับสายใน LINE นี้\n"
            f"น้องหลานเป็นผู้ช่วย AI ไม่ใช่คนจริง\n\n{DISCLAIMER}",
        )
        return True
    m = CODE_RE.search(message)
    if not m:
        return False
    code = m.group(0).upper()
    repo = deps.repo
    now = datetime.now(UTC)

    g = repo.get_guardian_by_link_code(code)
    if g is not None:
        if g.line_link_code_expires_at is None or g.line_link_code_expires_at < now:
            _reply(deps, ev, "รหัสนี้หมดอายุแล้ว กรุณาติดต่อ อสม. ในพื้นที่เพื่อขอรหัสใหม่")
            return False
        g.line_user_id = user_id
        g.line_link_code = None  # single use
        g.line_link_code_expires_at = None
        repo.put_guardian(g)
        elder = repo.get_elder(g.elder_id)
        name = elder.name if elder else "ผู้สูงอายุ"
        _reply(
            deps,
            ev,
            f"เชื่อม LINE สำเร็จ ✅ ต่อไปนี้คุณจะได้รับสรุปการโทรของ{name}ทาง LINE นี้\n\n{DISCLAIMER}",
        )
        return True

    osm = repo.get_osm_by_link_code(code)
    if osm is not None:
        osm.line_user_id = user_id
        osm.line_link_code = None
        repo.put_osm(osm)
        _reply(deps, ev, f"เชื่อม LINE สำหรับ อสม. สำเร็จ ✅ ({osm.name}) จะได้รับแจ้งเตือนผู้สูงอายุที่ต้องติดตาม")
        return True

    _reply(deps, ev, "รหัสไม่ถูกต้องหรือหมดอายุแล้ว กรุณาตรวจสอบอีกครั้ง")
    return False


OSM_PUSH_FAILED = "ส่งข้อความถึง อสม. ไม่สำเร็จ กรุณากดอีกครั้ง หรือโทรหา อสม. โดยตรง หากฉุกเฉินโทร 1669"


def _postback(deps: Deps, ev: dict[str, Any], user_id: str, data: str) -> None:
    q = {k: v[0] for k, v in parse_qs(data).items()}
    if "menu" in q:
        token = ev.get("replyToken")
        if token:
            deps.line.reply(token, handle_menu(deps, user_id, q["menu"]))
        return
    action, elder_id, call_id = q.get("action"), q.get("elder", ""), q.get("call", "")
    repo = deps.repo
    if not any(g.line_user_id == user_id for g in repo.list_guardians(elder_id)):
        _reply(deps, ev, "ขออภัย คุณไม่มีสิทธิ์ดำเนินการกับรายการนี้")
        return
    call = repo.get_call(elder_id, call_id)
    elder = repo.get_elder(elder_id)
    if action == "ack" and acknowledge(deps, elder_id, call_id, user_id) and call is None:
        _reply(deps, ev, "รับทราบแล้ว ขอบคุณครับ 🙏 กรุณาติดต่อผู้สูงอายุ หรือโทร 1669 ถ้าฉุกเฉิน")
        return
    if call is None or elder is None:
        _reply(deps, ev, "ไม่พบรายการนี้")
        return
    now = datetime.now(UTC)

    if action == "ack":
        if call.acknowledged_at is None:
            call.acknowledged_at = now
            repo.put_call(call)
        _reply(deps, ev, "รับทราบแล้ว ขอบคุณครับ 🙏")
        return

    if action == "notify_osm":
        if call.family_requested_osm_at is None:
            call.family_requested_osm_at = now
        osm = repo.get_osm(elder.osm_id) if elder.osm_id else None
        should_push = (
            call.osm_request_notified_at is None
            and osm is not None
            and osm.line_user_id is not None
            and elder.consents.osm_share
        )
        if should_push and osm is not None and osm.line_user_id:
            call.osm_request_notified_at = now  # mark first so a double tap never pushes twice
            repo.put_call(call)
            res = deps.line.push(
                osm.line_user_id,
                [
                    osm_request_alert(
                        elder,
                        deps.settings.app_base_url,
                        deps.settings.card_image_base_url or None,
                    )
                ],
                key_seed=f"{call.id}:osm_request",
            )
            repo.add_notification(
                NotificationLog(
                    id=f"ntf_{call.id}_req",
                    elder_id=elder.id,
                    call_id=call.id,
                    to="osm",
                    kind="osm_request",
                    ok=res.ok,
                    error=res.error,
                    at=now,
                )
            )
            if not res.ok:
                # Code review R8: say so, and clear the mark so the next tap tries again.
                call.osm_request_notified_at = None
                repo.put_call(call)
                _reply(deps, ev, OSM_PUSH_FAILED)
                return
        else:
            repo.put_call(call)
        _reply(deps, ev, "แจ้ง อสม. ในพื้นที่ให้ช่วยดูแล้ว หากฉุกเฉินโทร 1669")
        return

    _reply(deps, ev, ONLY_SUMMARIES)

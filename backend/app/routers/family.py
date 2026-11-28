"""/v1/family/* — guardian dashboard via LINE Login (LIFF). Needs the internal token (Next.js only).

Login: the LIFF ID token is verified with LINE, its `sub` (LINE userId) must belong to a linked
guardian. The session carries only that userId; the backend finds the elders itself.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.ai.memory import CHRONIC, FAMILY_HIDDEN, usable
from app.auth import issue_family_session, verify_family_session
from app.routers.common import DepsDep, client_ip, require_internal
from app.services.family import family_dashboard, linked_elders

router = APIRouter(prefix="/v1/family", dependencies=[Depends(require_internal)])


class FamilyLoginIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=4000)


def current_line_user(deps: DepsDep, authorization: Annotated[str | None, Header()] = None) -> str:
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = verify_family_session(token, deps.settings.session_secret) if token else None
    if user is None:
        raise HTTPException(401, "unauthorized")
    return user


@router.post("/login")
def login(body: FamilyLoginIn, request: Request, deps: DepsDep) -> dict[str, str]:
    if not deps.login_limiter.allow(f"{client_ip(request)}|family"):
        raise HTTPException(429, "rate_limited")
    user = deps.line.verify_id_token(body.id_token, deps.settings.line_login_channel_id)
    if user is None:
        raise HTTPException(401, "invalid_id_token")
    if not linked_elders(deps.repo, user):
        raise HTTPException(403, "not_linked")
    token, exp = issue_family_session(user, deps.settings.session_secret)
    return {"session": token, "expires_at": exp.isoformat()}


@router.get("/dashboard")
def dashboard(deps: DepsDep, user: Annotated[str, Depends(current_line_user)]) -> dict[str, Any]:
    return family_dashboard(deps.repo, user)


@router.get("/memories")
def memories(deps: DepsDep, user: Annotated[str, Depends(current_line_user)]) -> dict[str, Any]:
    """§00.2 / 00.7: what น้องหลาน remembers about each elder this guardian is linked to."""
    out = []
    for elder in linked_elders(deps.repo, user):
        records = deps.memory.records(elder.id, limit=100) if deps.memory else []
        # §0: nothing about 2Q / depression ever reaches the family; "delete all" still removes it.
        shown = [r for r in records if not FAMILY_HIDDEN.search(r.text)]
        out.append(
            {
                "elder_id": elder.id,
                "elder_name": elder.name,
                "enabled": deps.memory is not None and elder.consents.record_conversation,
                "records": [
                    {
                        "id": r.id,
                        "text": r.text,
                        "kind": r.kind,
                        "created_at": r.created_at,
                        "used_in_calls": usable(r.text) and not CHRONIC.search(r.text),
                    }
                    for r in shown
                ],
                "hidden": len(records) - len(shown),
            }
        )
    return {"elders": out}


@router.delete("/memories/{elder_id}/{record_id}")
def delete_memory(
    elder_id: str,
    record_id: str,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, bool]:
    if deps.memory is None or elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    if not deps.memory.delete(elder_id, record_id):
        raise HTTPException(404, "not_found")
    return {"ok": True}


@router.delete("/memories/{elder_id}")
def delete_all_memories(
    elder_id: str, deps: DepsDep, user: Annotated[str, Depends(current_line_user)]
) -> dict[str, Any]:
    """Delete everything kept about this elder (records and the call events they came from)."""
    if deps.memory is None or elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    return {"ok": True, "deleted": deps.memory.forget_all(elder_id)}

"""Authorize a server-selected tone for one exact demo line, never an arbitrary browser cue."""

import hashlib
import hmac
import json
import time

_REPLY_CUES = frozenset({"empathy", "cheerful"})
_TTL_SECONDS = 90


def _digest(secret: str, call_id: str, text: str, expires: int, cue: str) -> str:
    message = json.dumps(["demo-voice:v1", call_id, text.strip(), expires, cue]).encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def issue_demo_voice_grant(
    secret: str, call_id: str, text: str, cue: str, *, now: int | None = None
) -> str | None:
    if not secret or cue not in _REPLY_CUES:
        return None
    expires = (int(time.time()) if now is None else now) + _TTL_SECONDS
    return f"{cue}.{expires}.{_digest(secret, call_id, text, expires, cue)}"


def verify_demo_voice_grant(
    secret: str, call_id: str, text: str, grant: str, *, now: int | None = None
) -> str | None:
    if not secret or not grant.isascii():
        return None
    try:
        cue, raw_expires, signature = grant.split(".")
        if cue not in _REPLY_CUES or not raw_expires.isdecimal() or len(raw_expires) > 12:
            return None
        expires = int(raw_expires)
        current = int(time.time()) if now is None else now
        if not current < expires <= current + _TTL_SECONDS:
            return None
        return (
            cue
            if hmac.compare_digest(signature, _digest(secret, call_id, text, expires, cue))
            else None
        )
    except ValueError:
        return None

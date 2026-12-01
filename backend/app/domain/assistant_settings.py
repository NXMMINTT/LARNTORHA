"""What the family sets for น้องหลาน (§00.7 phase 3): its name, its voice from ready-made presets
(never a cloned real voice), how it addresses the elder, a local dialect touch, and topics to
avoid. It still always says it is an AI (that rule is not a setting).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Dialect = Literal["central", "isan", "northern", "southern"]
DIALECT_TH: dict[str, str] = {
    "central": "ภาษากลาง",
    "isan": "อีสาน",
    "northern": "เหนือ (คำเมือง)",
    "southern": "ใต้",
}
DEFAULT_NAME = "น้องหลาน"
_NAME = re.compile(r"^[฀-๿A-Za-z ]{2,20}$")
_BLOCK = re.compile(r"AI|เอไอ|หมอ|พยาบาล|ตำรวจ|ธนาคาร|เจ้าหน้าที่|[\[\]{}<>]", re.I)


class AssistantSettings(BaseModel):
    assistant_name: str = Field(default=DEFAULT_NAME, max_length=20)
    voice: str = Field(default="default", max_length=40)  # a preset key (TTS_VOICE_PRESETS)
    address_as: str | None = Field(default=None, max_length=20)  # e.g. "แม่ใหญ่", "คุณยาย"
    dialect: Dialect = "central"
    avoid_topics: list[str] = Field(default_factory=list, max_length=3)

    @field_validator("assistant_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = v.strip() or DEFAULT_NAME
        # A friendly name only: never one that makes it sound like a person with authority.
        if not _NAME.match(v) or _BLOCK.search(v):
            raise ValueError("ชื่อใช้ได้เฉพาะตัวอักษร 2–20 ตัว และห้ามชื่อที่ทำให้เข้าใจผิด เช่น หมอ ธนาคาร")
        return v

    @field_validator("address_as")
    @classmethod
    def _address(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not _NAME.match(v) or _BLOCK.search(v):
            raise ValueError("คำเรียกใช้ได้เฉพาะตัวอักษร 2–20 ตัว")
        return v

    @field_validator("avoid_topics")
    @classmethod
    def _avoid(cls, v: list[str]) -> list[str]:
        out = []
        for t in v:
            t = re.sub(r"\s+", " ", t).strip()
            if t and len(t) <= 40 and not _BLOCK.search(t):
                out.append(t)
        return out[:3]


def profile_note(s: AssistantSettings) -> str | None:
    """Lines for the agent's profile: name, dialect touch, topics to avoid."""
    parts = []
    if s.assistant_name != DEFAULT_NAME:
        parts.append(f"ครอบครัวตั้งชื่อคุณว่า '{s.assistant_name}' ให้แนะนำตัวด้วยชื่อนี้ และยังต้องบอกว่าเป็น AI")
    if s.dialect != "central":
        parts.append(
            f"ผู้สูงอายุพูดภาษา{DIALECT_TH[s.dialect]} แทรกคำถิ่นง่าย ๆ ได้บ้าง เช่น คำทักทาย "
            "แต่ประโยคหลักใช้ภาษากลางที่เข้าใจง่าย"
        )
    if s.avoid_topics:
        parts.append("ครอบครัวขอไม่ให้พูดถึง: " + ", ".join(s.avoid_topics))
    return " · ".join(parts) or None


def voice_presets(presets_json: str, default_voice_id: str) -> dict[str, dict[str, str]]:
    """{"default": ..., other presets}: label + voice id + gender ("male"/"female", the words
    น้องหลาน uses with that voice). Bad JSON = only the default (Fee, male)."""
    import json

    out = {
        "default": {
            "label": "เสียงผู้ชาย (ค่าเริ่มต้น)",
            "voice_id": default_voice_id,
            "gender": "male",
        }
    }
    try:
        extra = json.loads(presets_json) if presets_json else {}
    except ValueError:
        extra = {}
    if isinstance(extra, dict):
        for key, v in extra.items():
            if (
                isinstance(v, dict)
                and isinstance(v.get("label"), str)
                and isinstance(v.get("voice_id"), str)
                and re.fullmatch(r"[a-z0-9_]{1,20}", str(key))
            ):
                out[str(key)] = {
                    "label": v["label"][:60],
                    "voice_id": v["voice_id"][:40],
                    "gender": "female" if v.get("gender") == "female" else "male",
                }
    return out


def voice_gender(chosen: "AssistantSettings | None", presets: dict[str, dict[str, str]]) -> str:
    """The gender ("male"/"female") of the preset the family picked (unknown = the default)."""
    key = chosen.voice if chosen else "default"
    return (presets.get(key) or presets["default"]).get("gender", "male")

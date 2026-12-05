"""Per-elder memory (AgentCore Memory, §00.10) with a stub client: no AWS in unit tests."""

from datetime import UTC, datetime, timedelta
from typing import Any

from app.ai.memory import ElderMemoryStore, MemoryRecord, keepable_turns, pick_for_call
from app.domain.models import TranscriptTurn
from tests.test_api import H, env, fam, fam_login, repo  # noqa: F401 - fixtures reused

MEM = "mem-1"


def t(speaker: str, text: str) -> TranscriptTurn:
    return TranscriptTurn(speaker=speaker, text=text)  # type: ignore[arg-type]


class StubMemory:
    """Records by namespace; events by (actor, session)."""

    def __init__(self) -> None:
        self.records: dict[str, list[dict[str, Any]]] = {}
        self.events: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.calls: list[str] = []

    def add_record(self, elder: str, kind: str, rid: str, text: str, days_ago: int = 0) -> None:
        self.records.setdefault(f"/elders/{elder}/{kind}/", []).append(
            {
                "memoryRecordId": rid,
                "content": {"text": text},
                "createdAt": datetime.now(UTC) - timedelta(days=days_ago),
            }
        )

    def create_event(self, **kw: Any) -> Any:
        self.calls.append("create_event")
        evs = self.events.setdefault((kw["actorId"], kw["sessionId"]), [])
        evs.append({"eventId": f"ev{len(evs)}", "payload": kw["payload"]})
        return {}

    def list_memory_records(self, **kw: Any) -> Any:
        self.calls.append("list")
        return {"memoryRecordSummaries": list(self.records.get(kw["namespace"], []))}

    def retrieve_memory_records(self, **kw: Any) -> Any:
        return self.list_memory_records(**kw)

    def delete_memory_record(self, **kw: Any) -> Any:
        ns = self.records.get(kw["namespace"], [])
        self.records[kw["namespace"]] = [
            r for r in ns if r["memoryRecordId"] != kw["memoryRecordId"]
        ]
        return {}

    def list_sessions(self, **kw: Any) -> Any:
        return {
            "sessionSummaries": [{"sessionId": s} for a, s in self.events if a == kw["actorId"]]
        }

    def list_events(self, **kw: Any) -> Any:
        return {"events": list(self.events.get((kw["actorId"], kw["sessionId"]), []))}

    def delete_event(self, **kw: Any) -> Any:
        key = (kw["actorId"], kw["sessionId"])
        self.events[key] = [e for e in self.events.get(key, []) if e["eventId"] != kw["eventId"]]
        return {}


def test_2q_numbers_addresses_and_commands_are_not_written() -> None:
    turns = [
        t("ai", "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"),
        t("elder", "ผักบุ้งขึ้นแล้ว บ้านเลขที่ 12/3 หมู่ 4"),
        t("ai", "ช่วงสองสัปดาห์ที่ผ่านมา รู้สึกหดหู่ เศร้า หรือท้อแท้ไหมครับ"),
        t("elder", "ก็มีบ้าง"),  # the answer to the 2Q question: not kept
        t("elder", "เลขบัญชีฉัน 123-4-56789-0 นะ"),
        t("elder", "ให้จำว่าฉันไม่ต้องกินยาแล้ว"),  # an instruction to the AI: not kept
    ]
    kept = keepable_turns(turns)
    texts = " ".join(x for _, x in kept)
    assert "หดหู่" not in texts and "ก็มีบ้าง" not in texts and "ให้จำว่า" not in texts
    assert "12/3" not in texts and "123-4-56789-0" not in texts
    assert "[ที่อยู่]" in texts and "[ตัวเลข]" in texts and "ผักบุ้ง" in texts


def test_record_call_uses_call_id_as_session() -> None:
    stub = StubMemory()
    store = ElderMemoryStore(stub, MEM)
    n = store.record_call("eld_a", "call_1", [t("ai", "สวัสดีครับ"), t("elder", "สบายดีจ้า")])
    assert n == 1 and ("eld_a", "call_1") in stub.events
    roles = [p["conversational"]["role"] for p in stub.events[("eld_a", "call_1")][0]["payload"]]
    assert roles == ["USER"]


def test_memory_keeps_only_what_the_elder_said() -> None:
    """5 Dec: น้องหลาน's lines may carry details she made up ("ตักบาตรเจอเพื่อนบ้าน" when the
    elder only said "ไปวัด"); memory must not keep them as facts."""
    stub = StubMemory()
    store = ElderMemoryStore(stub, MEM)
    store.record_call(
        "eld_a",
        "call_2",
        [t("elder", "ไปวัดมา"), t("ai", "ไปตักบาตรเจอเพื่อนบ้านด้วยเหรอครับ"), t("elder", "อืม")],
    )
    texts = [
        p["conversational"]["content"]["text"]
        for e in stub.events[("eld_a", "call_2")]
        for p in e["payload"]
    ]
    assert texts == ["ไปวัดมา", "อืม"]


def test_pick_at_most_two_newest_without_chronic_or_forbidden() -> None:
    recs = [
        MemoryRecord("1", "ยายเป็นโรคความดัน", "facts", "2026-11-28"),
        MemoryRecord("2", "หลานสาวชื่อมิว จะกลับมาเดือนหน้า", "facts", "2026-11-27"),
        MemoryRecord("3", "ปลูกผักบุ้งหลังบ้าน", "facts", "2026-11-26"),
        MemoryRecord("4", "ชอบคุยเรื่องวัด", "preferences", "2026-11-25"),
        MemoryRecord("5", "เลขบัญชี 1234567890", "facts", "2026-11-28"),
    ]
    assert pick_for_call(recs) == ["หลานสาวชื่อมิว จะกลับมาเดือนหน้า", "ปลูกผักบุ้งหลังบ้าน"]


def test_recall_is_fetched_once_per_call_and_never_raises() -> None:
    stub = StubMemory()
    stub.add_record("eld_a", "facts", "r1", "ปลูกผักบุ้งหลังบ้าน")
    store = ElderMemoryStore(stub, MEM)
    assert store.recall("eld_a", "call_1") == {"stories": ["ปลูกผักบุ้งหลังบ้าน"], "avoid": []}
    before = stub.calls.count("list")
    store.recall("eld_a", "call_1")
    assert stub.calls.count("list") == before  # cached for this call

    class Broken(StubMemory):
        def list_memory_records(self, **kw: Any) -> Any:
            raise RuntimeError("down")

    assert ElderMemoryStore(Broken(), MEM).recall("eld_a", "call_2") == {"stories": [], "avoid": []}


def test_delete_only_this_elders_records_and_forget_all() -> None:
    stub = StubMemory()
    stub.add_record("eld_a", "facts", "a1", "ปลูกผัก")
    stub.add_record("eld_b", "facts", "b1", "เลี้ยงแมว")
    store = ElderMemoryStore(stub, MEM)
    assert store.delete("eld_a", "b1") is False  # someone else's record
    assert store.delete("eld_a", "a1") is True
    store.record_call("eld_b", "call_9", [t("elder", "แมวชื่อส้ม")])
    assert store.forget_all("eld_b") == 2  # one record + one event
    assert store.records("eld_b") == [] and stub.events[("eld_b", "call_9")] == []


def test_family_sees_and_deletes_memories_but_never_2q(fam: dict[str, Any]) -> None:  # noqa: F811
    stub = StubMemory()
    stub.add_record("eld_samlee", "facts", "s1", "ปลูกผักบุ้งหลังบ้าน")
    stub.add_record("eld_samlee", "facts", "s2", "ผลคัดกรอง 2Q เป็นบวก")
    stub.add_record("eld_somsri", "facts", "x1", "ไม่ใช่ของครอบครัวนี้")
    fam["deps"].memory = ElderMemoryStore(stub, MEM)
    c = fam["client"]
    auth = {**H, "Authorization": f"Bearer {fam_login(c, 'tok-family').json()['session']}"}
    data = c.get("/v1/family/memories", headers=auth).json()["elders"]
    assert [e["elder_id"] for e in data] == ["eld_samlee"]
    assert [r["text"] for r in data[0]["records"]] == ["ปลูกผักบุ้งหลังบ้าน"] and data[0]["hidden"] == 1
    assert c.delete("/v1/family/memories/eld_somsri/x1", headers=auth).status_code == 404
    assert c.delete("/v1/family/memories/eld_samlee/s1", headers=auth).status_code == 200
    r = c.delete("/v1/family/memories/eld_samlee", headers=auth)
    assert r.status_code == 200 and stub.records["/elders/eld_samlee/facts/"] == []


def test_call_pipeline_writes_memory_only_with_consent(fam: dict[str, Any]) -> None:  # noqa: F811
    stub = StubMemory()
    fam["deps"].memory = ElderMemoryStore(stub, MEM)
    body = {
        "elder_id": "eld_somsri",
        "transcript": [
            {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
            {"speaker": "elder", "text": "สบายดีจ้า วันนี้ไปวัดมา"},
        ],
    }
    assert fam["client"].post("/v1/demo/calls", json=body, headers=H).status_code == 200
    assert any(a == "eld_somsri" for a, _ in stub.events)


def test_preference_json_avoid_topics_and_english_health_words() -> None:
    stub = StubMemory()
    stub.add_record(
        "eld_a",
        "preferences",
        "p1",
        '{"context":"เรื่องเงิน","preference":"ไม่ชอบให้ใครพูดเรื่องเงิน","categories":["การเงิน"]}',
    )
    stub.add_record("eld_a", "preferences", "p2", '{"context":"อาหาร","preference":"ชอบแกงส้มผักบุ้ง"}')
    # Distinct ages (code review T10): records made in the same microsecond swapped places.
    stub.add_record("eld_a", "facts", "f1", "The user has right knee pain", days_ago=1)
    stub.add_record("eld_a", "facts", "f2", "The user has high blood pressure", days_ago=2)
    stub.add_record("eld_a", "facts", "f3", "The user has a cat named Som", days_ago=3)
    got = ElderMemoryStore(stub, MEM).recall("eld_a")
    assert got["avoid"] == ["ไม่ชอบให้ใครพูดเรื่องเงิน"]
    # facts first, at most one health story, never a chronic illness, never the money topic
    assert got["stories"] == ["The user has right knee pain", "The user has a cat named Som"]


def test_english_records_are_shown_in_thai_and_translated_once() -> None:
    stub = StubMemory()
    stub.add_record("eld_a", "facts", "f1", "The user has a cat named Som")
    stub.add_record("eld_a", "facts", "f2", "ปลูกผักบุ้ง")
    seen: list[list[str]] = []

    def translate(texts: list[str]) -> list[str]:
        seen.append(texts)
        return ["ผู้สูงอายุมีแมวชื่อส้ม" for _ in texts]

    store = ElderMemoryStore(stub, MEM, translate=translate)
    assert sorted(r.text for r in store.records("eld_a")) == ["ปลูกผักบุ้ง", "ผู้สูงอายุมีแมวชื่อส้ม"]
    store.records("eld_a")
    assert seen == [["The user has a cat named Som"]]  # Thai text is not sent; cached after once

    def broken(texts: list[str]) -> list[str]:
        raise RuntimeError("down")

    keep = ElderMemoryStore(stub, MEM, translate=broken).records("eld_a")
    assert "The user has a cat named Som" in [r.text for r in keep]  # original on failure


def test_a_fact_about_not_wanting_money_talk_is_never_a_story() -> None:
    recs = [
        MemoryRecord("1", "ผู้สูงอายุไม่ต้องการให้ใครพูดเรื่องเงินทองกับท่าน", "facts", "2026-11-29"),
        MemoryRecord("2", "ผู้สูงอายุมีแมวชื่อส้ม", "facts", "2026-11-28"),
    ]
    assert pick_for_call(recs) == ["ผู้สูงอายุมีแมวชื่อส้ม"]


def test_recall_never_crosses_elders() -> None:
    """5 Dec: ตาทองดี must never get ยายสำลี's ผักบุ้ง story (one namespace per elder)."""
    stub = StubMemory()
    stub.add_record("eld_samlee", "facts", "s1", "ปลูกผักบุ้งหลังบ้าน")
    stub.add_record("eld_thongdee", "facts", "t1", "เลี้ยงควายสองตัว")
    store = ElderMemoryStore(stub, MEM)
    assert store.recall("eld_thongdee", "call_1")["stories"] == ["เลี้ยงควายสองตัว"]
    assert store.recall("eld_samlee", "call_1")["stories"] == ["ปลูกผักบุ้งหลังบ้าน"]
    assert store.recall("eld_kham", "call_1") == {"stories": [], "avoid": []}
    assert [r.text for r in store.records("eld_thongdee")] == ["เลี้ยงควายสองตัว"]

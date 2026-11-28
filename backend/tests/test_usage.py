from app.repo.memory import MemoryRepo
from app.services import usage


def test_add_outside_recording_does_nothing() -> None:
    usage.add(agent_calls=1)  # no scope: no error, nothing kept


def test_converse_tokens_and_guardrail_chars_are_counted_and_saved() -> None:
    repo = MemoryRepo()
    resp = {
        "usage": {"inputTokens": 1200, "outputTokens": 150},
        "output": {"message": {"content": [{"text": "สวัสดีครับ"}]}},
    }
    with usage.recording(repo, "call_x") as counters:
        usage.add_converse("live", resp, guardrail=True)
        usage.add_converse("live", resp, guardrail=False)
    assert counters["live_calls"] == 2 and counters["live_in"] == 2400
    assert counters["guardrail_calls"] == 1 and counters["guardrail_chars"] == len("สวัสดีครับ")
    with usage.recording(repo, "call_x"):
        usage.add(agent_calls=1, agent_ms=900)
    saved = repo.get_usage("call_x")
    assert saved["live_out"] == 300 and saved["agent_calls"] == 1


def test_a_failing_store_never_breaks_the_call() -> None:
    class Broken(MemoryRepo):
        def add_usage(self, call_id: str, counters: object) -> None:  # type: ignore[override]
            raise RuntimeError("down")

    with usage.recording(Broken(), "call_y"):
        usage.add(tts_chars=10)

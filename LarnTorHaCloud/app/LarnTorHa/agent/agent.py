"""หลานโทรหา: the daily call as text, on your own machine.

Run from the project folder:  uv run python -m agent.agent [elder_id]     (e1 or e2, default e1)
You type as the elder. Type วางสาย (or exit) to hang up; the app then prints the LINE card.
Needs your AWS sign-in. Telephone, voice and LINE are stubbed.
"""
import os
import sys

from strands import Agent
from strands.models import BedrockModel
from strands.models.model import CacheConfig

from agent import tools
from agent.prompts import DEFAULT_VOICE, system_prompt

HANG_UP = ("วางสาย", "exit", "quit")
DEFAULT_CHAT_MODEL = "anthropic.claude-sonnet-5"  # in ap-southeast-1, no cross-region inference
CALL_STARTS = f"{tools.SYSTEM_TAG} รับสายแล้ว เริ่มการโทร"


def build_agent(voice: str = DEFAULT_VOICE, quiet: bool = False, messages: list | None = None) -> Agent:
    """One agent per call. voice is what the family chose at sign-up: "female" or "male".
    messages: the conversation so far (Converse format), when another app replays a call it owns."""
    model = BedrockModel(
        # 5 Dec (speed): the chat model can be set per runtime (CHAT_MODEL_ID); the summary after
        # the call is the website's own Bedrock call and stays on Sonnet.
        model_id=os.environ.get("CHAT_MODEL_ID") or DEFAULT_CHAT_MODEL,
        region_name="ap-southeast-1",
        # The system prompt + tools (~6.5k tokens) are the same every turn: caching them is the
        # biggest cost lever (docs/COST.md). "auto" places the cache points.
        cache_config=CacheConfig(strategy="auto"),
        # No max_tokens cap (4 Dec): 400 stopped tool rounds half way (MaxTokensReachedException in
        # eval_health). Replies stay ~1 sentence through the prompt and the backend's listening rules.
    )
    quiet_kwargs = {"callback_handler": None} if quiet else {}  # quiet: the scenario runner prints its own report
    return Agent(
        model=model,
        system_prompt=system_prompt(voice),
        tools=[tools.get_elder_profile, tools.record_medication, tools.record_2q,
               tools.flag_urgent, tools.save_call_summary, tools.health_tips],
        messages=messages or [],
        **quiet_kwargs,
    )


def prepare_turn(said: str) -> str:
    """What the person on the line said -> the text the model gets. An urgent word raises 🔴 here, in code,
    before the model answers, so the alert does not depend on the model."""
    text = tools.clean_elder_text(said)
    hit = tools.detect_urgent(text)
    if hit:
        word, mental_health = hit
        tools.raise_urgent(f'พูดคำว่า "{word}": {text}', mental_health)
        text = f"{tools.SYSTEM_TAG} ส่งแจ้งเตือนเร่งด่วนถึงลูกหลานและ อสม. แล้ว\n{text}"
    return text


def handle_turn(agent: Agent, said: str) -> str:
    """One thing the person on the line said -> the agent's reply. The CLI and the scenario runner both use this."""
    return str(agent(prepare_turn(said))).strip()


def main(elder_id: str) -> None:
    tools.start_call(elder_id)
    agent = build_agent(tools.CALL["elder"].get("voice", DEFAULT_VOICE))
    print(f"หลานโทรหา: สายถึง {tools.CALL['elder']['name']} (จำลองเป็นข้อความ) พิมพ์ 'วางสาย' เพื่อจบ\n")
    agent(CALL_STARTS)
    print()
    while True:
        said = input("\nคนรับสาย > ").strip()
        if said.lower() in HANG_UP:
            break
        if said:
            handle_turn(agent, said)
            print()
    print(f"\nวางสายแล้ว สถานะ {tools.end_call()}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "e1")

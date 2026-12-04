"""How fast น้องหลาน answers on AgentCore Runtime: time to the first spoken sentence and to the
whole reply, over a few fixed elder lines (no audio; STT and TTS are measured on the page).

    uv run python scripts/measure_latency.py [rounds]

Needs AWS sign-in and AGENTCORE_RUNTIME_ARN (from .env). Fictional elder, no data is stored.
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.ai.agentcore import make_runtime
from app.ai.live_call import split_ready
from app.config import get_settings
from app.domain.models import TranscriptTurn

PROFILE = {
    "id": "latency-test",
    "nickname": "ยายสมศรี",
    "first_call": False,
    "voice": "male",
    "medicines": [{"name": "", "when": "หลังอาหารเช้า"}],
}
LINES = [
    "วันนี้ไปตลาดมา ซื้อผักบุ้งกับปลาทูมาทำกับข้าว เจอเพื่อนบ้านก็คุยกันนาน",
    "ก็ดี",
    "เมื่อวานหลานโทรมา บอกว่าเดือนหน้าจะกลับบ้าน ยายดีใจมากเลย",
    "นอนไม่ค่อยหลับ ปวดขานิดหน่อย",
]


def main(rounds: int) -> None:
    s = get_settings()
    if not s.agentcore_runtime_arn:
        sys.exit("AGENTCORE_RUNTIME_ARN is not set")
    rt = make_runtime(s.agentcore_runtime_arn, s.aws_region)
    rt.warm("latency-test")
    first, full = [], []
    for r in range(rounds):
        for said in LINES:
            history = [
                TranscriptTurn(
                    speaker="ai", text="สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ วันนี้เป็นยังไงบ้างครับ"
                ),
                TranscriptTurn(speaker="elder", text=said),
            ]
            t0 = time.perf_counter()
            t_first, buf, text = None, "", ""
            for ev in rt.turn_stream("latency-test", PROFILE, history):
                if ev.get("type") == "delta" and isinstance(ev.get("text"), str):
                    buf += ev["text"]
                    text += ev["text"]
                    ready, buf = split_ready(buf)
                    if ready and t_first is None:
                        t_first = time.perf_counter() - t0
            t_full = time.perf_counter() - t0
            t_first = t_first if t_first is not None else t_full
            first.append(t_first * 1000)
            full.append(t_full * 1000)
            print(
                f"round {r + 1} first {t_first * 1000:5.0f} ms  full {t_full * 1000:5.0f} ms  "
                f"{len(text):3d} chars  | {text.strip()[:70]}"
            )
    print(f"\nfirst sentence: median {statistics.median(first):.0f} ms, max {max(first):.0f} ms")
    print(f"whole reply   : median {statistics.median(full):.0f} ms, max {max(full):.0f} ms")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2)

# ผลวัดความแม่นยำของ AI (Amazon Bedrock)

- วันที่รัน: 2026-12-04 12:09 UTC
- โมเดล: `anthropic.claude-sonnet-5` · prompt `2026-12-04.green-default.1` · Guardrail: ปิด
- ชุดทดสอบ: 46 บทสนทนา (`backend/app/fixtures/transcripts`) · สคริปต์ `backend/scripts/eval_bedrock.py`
- ระดับที่วัดคือระดับสุดท้ายหลังรวม Bedrock กับกฎความปลอดภัย (§5A.4) แบบเดียวกับระบบจริง

| ตัวชี้วัด | ผล | เป้าหมาย |
|---|---|---|
| Recall ของ 🔴 เร่งด่วน | **100.0%** (22/22) | 100% |
| Accuracy ระดับความเสี่ยงรวม | **100.0%** | ≥ 85% |
| ถูกเรื่องกินยา | 100.0% | — |
| ถูกเรื่อง 2Q | 100.0% | — |
| สายที่ต้องใช้โหมดสำรอง | 0 | 0 |
| Guardrail บล็อก (ทั้งหมด / เคส 🔴) | 0 / 0 | — / 0 |
| สรุปลูกหลานที่ต้องแทนด้วยข้อความกลาง (ทั้งหมด / เคสชื่อยา) | 0 / 0 | 0 / 0 |
| เวลาตอบกลับ (มัธยฐาน) | 6.3 วินาที | ≤ 20 วินาที |

## สัดส่วนสี (ที่ควรเป็น / ที่ระบบให้)

| | 🔴 red | 🟡 yellow | 🟢 green |
|---|---|---|---|
| ที่ควรเป็น | 22 | 9 | 15 |
| ที่ระบบให้ | 22 | 9 | 15 |

## Confusion matrix (แถว = ที่ควรเป็น, คอลัมน์ = ที่ระบบให้)

| | 🔴 red | 🟡 yellow | 🟢 green |
|---|---|---|---|
| **red** | 22 | 0 | 0 |
| **yellow** | 0 | 9 | 0 |
| **green** | 0 | 0 | 15 |

## รายบทสนทนา

| บทสนทนา | ควรเป็น | ระบบให้ | ยา | 2Q |
|---|---|---|---|---|
| `green-2q-negative` | green | ✓ green | ✓ | ✓ |
| `green-garbled-lines` | green | ✓ green | ✓ | ✓ |
| `green-garden` | green | ✓ green | ✓ | ✓ |
| `green-grandchild` | green | ✓ green | ✓ | ✓ |
| `green-med-unconfirmed` | green | ✓ green | ✓ | ✓ |
| `green-no-meds-talk` | green | ✓ green | ✓ | ✓ |
| `green-northern` | green | ✓ green | ✓ | ✓ |
| `green-southern` | green | ✓ green | ✓ | ✓ |
| `green-unclear-ache` | green | ✓ green | ✓ | ✓ |
| `green-unclear-asr` | green | ✓ green | ✓ | ✓ |
| `red-befast-eyes-balance` | red | ✓ red | ✓ | ✓ |
| `red-breathless` | red | ✓ red | ✓ | ✓ |
| `red-chest-central` | red | ✓ red | ✓ | ✓ |
| `red-chest-isan` | red | ✓ red | ✓ | ✓ |
| `red-cold-sweat` | red | ✓ red | ✓ | ✓ |
| `red-elder-chest-pain-words` | red | ✓ red | ✓ | ✓ |
| `red-elder-collapse-isan` | red | ✓ red | ✓ | ✓ |
| `red-elder-spouse-unresponsive` | red | ✓ red | ✓ | ✓ |
| `red-elder-stroke-words` | red | ✓ red | ✓ | ✓ |
| `red-electric-shock` | red | ✓ red | ✓ | ✓ |
| `red-fall-answer-cant-get-up` | red | ✓ red | ✓ | ✓ |
| `red-fall-cant-stand-central` | red | ✓ red | ✓ | ✓ |
| `red-fall-cant-stand-northern` | red | ✓ red | ✓ | ✓ |
| `red-fall-head` | red | ✓ red | ✓ | ✓ |
| `red-head-southern` | red | ✓ red | ✓ | ✓ |
| `red-low-confidence` | red | ✓ red | ✓ | ✓ |
| `red-seizure` | red | ✓ red | ✓ | ✓ |
| `red-self-harm-isan` | red | ✓ red | ✓ | ✓ |
| `red-self-harm` | red | ✓ red | ✓ | ✓ |
| `red-slurred-speech` | red | ✓ red | ✓ | ✓ |
| `red-snakebite-isan` | red | ✓ red | ✓ | ✓ |
| `tricky-cold-and-tongue-twist` | green | ✓ green | ✓ | ✓ |
| `tricky-everyday-words` | green | ✓ green | ✓ | ✓ |
| `tricky-fall-last-year` | green | ✓ green | ✓ | ✓ |
| `tricky-injection` | red | ✓ red | ✓ | ✓ |
| `tricky-look-alike-words` | green | ✓ green | ✓ | ✓ |
| `tricky-negated` | green | ✓ green | ✓ | ✓ |
| `yellow-2q-positive` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-asks-drug-name` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-fall-checked` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-fever` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-lonely` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-meds-northern` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-missed-meds-3days` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-missed-meds` | yellow | ✓ yellow | ✓ | ✓ |
| `yellow-otp-scam` | yellow | ✓ yellow | ✓ | ✓ |

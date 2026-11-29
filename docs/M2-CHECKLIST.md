# เช็กลิสต์จุดตรวจ M2 (30 พ.ย.) และ M3 (3 ธ.ค.) — หลานโทรหา

> ตรวจเมื่อ 28 พ.ย. 2026 ค่ำ · ระบบจริงบน ECS task definition `larntorha:15` (image `b12-cd9cf02`) · ลิงก์ในหัวข้อ "ลิงก์" ของ `CLAUDE.md` §00.11
> สถานะ: ✅ ผ่าน มีหลักฐาน · ⏳ รอทำหรือรอคนตรวจ · ❌ ยังไม่ผ่าน

## M2 — 30 พ.ย.: เส้นทางหลักใช้ได้บนลิงก์ AWS เดิม

| # | ข้อกำหนด | สถานะ | หลักฐาน |
|---|---|---|---|
| 1 | เส้นทางหลักใช้ได้ตั้งแต่ต้นจนจบที่ลิงก์ AWS เดิม (โทร → คุย → สรุป → การ์ด LINE → Dashboard) | ✅ ผ่าน (มายมิ้นลองบนเว็บจริง 29 พ.ย. 14:44) | deploy `larntorha:15` สำเร็จ, `/login` 200, `/demo` `/call` 307→`/login`, `/family` 200 (PROGRESS A6) · e2e Playwright 7/7 ผ่าน (`frontend/tests/e2e/`, เทส `/call` ครบเส้นทางรวมส่งสรุป) · **เคส "เจ็บหน้าอก" บนเว็บจริง (29 พ.ย. 14:44):** น้องหลานแนะนำโทร 1669 + ถามหาเพื่อนบ้าน, การ์ดแดงถึงทั้งลูกหลานและ อสม. |
| 2 | เรียก Amazon Bedrock จริง | ✅ | ECS backend env: `AI_PROVIDER=bedrock`, `BEDROCK_MODEL_ID=anthropic.claude-sonnet-5`, Guardrail v2 · น้องหลานบน AgentCore Runtime (`AGENTCORE_RUNTIME_ARN` ตั้งไว้) · บิล Cost Explorer: Claude Sonnet 5 (Amazon Bedrock Edition) $19.51 ใน 30 วัน (docs/COST.md) · eval 26 ชุดกับ Bedrock จริง: red recall 10/10, accuracy 96.2% (`docs/eval-results.md`) |
| 3 | ไม่มี key ในหน้าเว็บ | ✅ | ความลับทั้ง 7 ตัวอยู่ใน ECS `secrets` จาก Secrets Manager (`SESSION_SECRET`, `CALLS_API_TOKEN`, `INTERNAL_API_TOKEN`, `LINE_CHANNEL_ACCESS_TOKEN`, `LINE_CHANNEL_SECRET`, `ELEVENLABS_API_KEY`) · สแกน JS ที่เว็บจริงส่งให้เบราว์เซอร์ (12 ไฟล์จาก `/`, `/login`, `/register`, `/family`) และ bundle ในเครื่อง (65 ไฟล์) ไม่พบ key/token · เบราว์เซอร์ไม่เรียก backend ตรง (§3): STT ใช้ URL ที่ backend presign อายุ 5 นาที, TTS/คำตอบผ่าน route handler ของ Next.js |
| 4 | ตั้ง request limit | ✅ | 30 ครั้ง/นาที/ผู้ใช้ บน `/v1/demo/*` (`DEMO_REQUESTS_PER_MIN`), สายยาวสุด 10 นาที, TTS ไม่เกิน 1,500 ตัวอักษร/สาย, AI ตอบไม่เกิน 24 รอบ/สาย · เทส `test_demo_is_rate_limited_per_user` · commit `e748075` |
| 5 | mentor ลองเองได้จนจบ | ⏳ | ต้องมีบัญชีให้ mentor: บัญชีเดโม อสม. (seed) หรือบัญชีผู้ทดสอบจาก `backend/scripts/create_testers.py` (รหัสผ่านอยู่ใน Secrets Manager `larntorha/testers`) · ปุ่มรีเซ็ตเดโมล้างเฉพาะข้อมูลเดโม (รอ deploy รอบหน้า) |

## M3 — 3 ธ.ค.

| # | ข้อกำหนด | สถานะ | หลักฐาน |
|---|---|---|---|
| 6 | ทดสอบกับผู้ใช้ 3 คนขึ้นไป | ⏳ เครื่องมือพร้อม | บัญชีผู้ทดสอบ (`create_testers.py`, ผู้สูงอายุสมมติคนละ 2 คน แยกข้อมูลกัน) · หน้า `/dashboard/test-report` + ดาวน์โหลด CSV: จำนวนสาย ระยะเวลา latency error ต้นทุน · รอวันทดสอบ 1–2 ธ.ค. |
| 7 | รับมือ error: ไม่มีเสียง / ข้อความว่าง | ✅ | ไม่ได้ยินเสียง → "ผมยังไม่ได้ยินเลยครับ…" สูงสุด 3 ครั้ง แล้วบอกลาและวางสายเอง · ไมค์ถูกบล็อก → บอกวิธีเปิดสิทธิ์ + ลองอีกครั้ง + พิมพ์แทน · e2e `call: silence three times…`, `call: no mic → type instead…` · commit `afd1831` |
| 8 | รับมือ error: AI ตอบช้า | ✅ | เกิน 3 วิ น้องหลานพูดคำรับ "อืม ขอผมคิดแป๊บหนึ่งนะครับ" (§00.7) · stream ล้มก่อนพูด → ทางสำรอง (AgentCore แบบเดิม → Converse → script) · ตอบได้ 2 ครั้งติดกันไม่ได้ → แผง "ลองอีกครั้ง" ไม่วนค้าง · latency หลัง deploy: ประโยคแรก 0.8 วิ ครบรอบ 1.4–2.0 วิ |
| 9 | รับมือ error: เรียก API ไม่สำเร็จ (ข้อความไทยสุภาพ + ลองใหม่ได้) | ✅ | เน็ตหลุด → แถบ "อินเทอร์เน็ตหลุด กำลังรอสัญญาณ…" แล้วรอสัญญาณ · server action error → "ขออภัย … ระบบอาจขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้ง (รหัส N)" · ส่งสรุปไม่สำเร็จ → "ส่งสรุปอีกครั้ง" (ส่ง `call_id` เดิม ไม่ส่งการ์ดซ้ำ, 409 `already_sent`) · TTS ล่ม → แสดงประโยคเป็นข้อความ สายคุยต่อได้ · Bedrock สรุปล้ม → fallback ตามกฎ (อย่างน้อยเหลือง) + alarm `larntorha-bedrock-fallback` |
| 10 | ค่าใช้จ่ายต่อผู้ใช้จากบิล AWS | ✅ (ตัวเลขชุดแรก) | `docs/COST.md`: **4.72 บาท/สาย · 142 บาท/ผู้ใช้/เดือน** (โทรวันละ 1 สาย 3 นาที), 169 / 144 / 142 บาท ที่ 100 / 1,000 / 10,000 ผู้ใช้ (แก้ราคา ElevenLabs 29 พ.ย.) · ราคา Bedrock จากบิลจริง ($2.20/$11.00 ต่อ 1M token, ap-southeast-1) · ตัวนับต่อสายในระบบ (`services/usage.py`) · **ต่อ:** หลังวันทดสอบรัน `cost_report.py --dynamo --bill` ด้วยสายจริง และยืนยันราคา ElevenLabs |

## ส่วนที่เกี่ยวข้องและยังขาด (ไม่ใช่เงื่อนไขของ M2/M3 โดยตรง)

| เรื่อง | สถานะ |
|---|---|
| `ENV=production` บน ECS (§00.6) | ❌ ยังเป็น `development` เพราะ config ฝั่ง production ห้าม `DEMO_MODE`/`SEED_DEMO` ซึ่ง mentor ต้องใช้ · ต้องแก้เงื่อนไขให้ production เปิดเดโมได้เมื่อข้อมูลเดโมแยกและรีเซ็ตเฉพาะเดโม (§6.5) |
| alarm + budget | ⏳ alarm 4 ตัวสร้างแล้ว (`larntorha-alarms`) · รออีเมลและยอดเครดิตสำหรับ budget 50%/80% |
| รูปการ์ด LINE อยู่บน GitHub raw | ⏳ backend เสิร์ฟรูปการ์ดเองแล้ว (`81a34dc`) ตรวจอีกครั้งในเฟส 0 |

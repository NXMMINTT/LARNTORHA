# หลานโทรหา (LarnTorHa)

สเปกฉบับเต็มอยู่ใน [CLAUDE.md](CLAUDE.md) · การตัดสินใจของทีมวันที่ 21 พ.ย. อยู่ใน [.kiro/steering/tech.md](.kiro/steering/tech.md)

## รันแบบ dev (ไม่ต้องมี Docker)

```bash
# backend (:8000)
cd backend && cp .env.example .env && uv sync && uv run uvicorn app.main:app --reload --port 8000
# frontend (:3000)
cd frontend && cp .env.example .env && npm install && npm run dev
```

- ตั้ง `INTERNAL_API_TOKEN` ให้เป็นค่าเดียวกันทั้งสองฝั่ง และตั้ง `SESSION_SECRET` / `CALLS_API_TOKEN` (สุ่มค่าได้ด้วย `python -c "import secrets;print(secrets.token_urlsafe(32))"`)
- **ใช้ Bedrock จริง:** ตั้ง `AI_PROVIDER=bedrock` และ `BEDROCK_MODEL_ID=anthropic.claude-sonnet-5` แล้ว `aws sso login` ก่อน ถ้าไม่มี AWS ให้ใช้ `AI_PROVIDER=fake` (ใช้กฎ + template)
- **โหมดเดโม:** ตั้ง `DEMO_MODE=true` ทั้ง backend และ frontend ระบบจะเปิด `/v1/demo/*` และแสดงบัญชีเดโมในหน้า login (เบอร์ `0812345678` · รหัสผ่าน `demo-password`)
- ข้อมูล seed เป็นบุคคลสมมติทั้งหมด และอยู่ในหน่วยความจำ ถ้า restart backend ข้อมูลจะกลับเป็นค่าเริ่มต้น

หรือใช้ `docker compose up --build` (frontend + backend + DynamoDB Local)

## ตรวจคุณภาพ

```bash
cd backend && uv run ruff check . && uv run mypy app tests && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
# e2e: ต้องเปิด backend (DEMO_MODE=true) และ frontend ไว้ก่อน
cd frontend && INTERNAL_API_TOKEN=<ค่าเดียวกับ .env> npx playwright test
```

## จำลองสายเดโม (pipeline เดียวกับสายจริง รวม Bedrock)

```bash
curl -X POST localhost:8000/v1/demo/calls -H "X-Internal-Token: $TOKEN" -H "content-type: application/json" \
  -d '{"elder_id":"eld_somsri","scenario_id":"red-chest-isan"}'
```

รายการ scenario: `GET /v1/demo/scenarios` (ไฟล์อยู่ใน `backend/app/fixtures/transcripts/`) · ล้างข้อมูลแล้ว seed ใหม่: `POST /v1/demo/reset`

## ตั้งค่า LINE Official Account (ส่งการ์ดจริง)

1. สร้าง Messaging API channel ที่ [LINE Developers Console](https://developers.line.biz/console/) แล้วคัดลอก **Channel secret** (แท็บ Basic settings) และ **Channel access token (long-lived)** (แท็บ Messaging API)
2. ใส่ใน `backend/.env`: `LINE_CHANNEL_SECRET=...` และ `LINE_CHANNEL_ACCESS_TOKEN=...` แล้ว restart backend (ถ้าไม่ตั้ง token ระบบจะ log `[LINE dry-run]` แทนการส่งจริง)
3. ตั้ง `APP_BASE_URL` เป็น URL ของ frontend (ใช้ในปุ่ม "เปิด Dashboard" ในการ์ดของ อสม.)
4. Webhook ต้องเป็น HTTPS ที่ LINE เรียกถึงได้ ตอน dev ใช้ tunnel เช่น `ngrok http 8000` แล้วตั้ง Webhook URL เป็น `https://<tunnel>/v1/line/webhook` เปิด **Use webhook** แล้วกด **Verify** (ต้องได้ 200)
5. ใน LINE Official Account Manager ให้ปิด auto-reply และ greeting message ของ OA เพราะ backend ตอบเอง
6. เพิ่มเพื่อน OA ด้วยมือถือ แล้วพิมพ์รหัสเชื่อม:
   - ลูกหลานของ seed ใช้รหัส `LTH-100001` … `LTH-100007` ตามลำดับ: ตาสมชาย, ยายมาลี, ยายบัวลอย, ยายสมศรี, ตาทองดี, ยายสำลี, ยายคำ (ใช้ได้ครั้งเดียว และใช้ได้ใหม่ทุกครั้งหลัง reset)
   - อสม. กด "สร้างรหัสเชื่อม LINE" ใน Dashboard แล้วพิมพ์รหัสนั้นใน LINE
7. จำลองสาย (หัวข้อด้านบน) แล้วการ์ด 🟢🟡🔴 จะเข้า LINE ปุ่ม "รับทราบ" และ "แจ้ง อสม." จะกลับมาที่ webhook
8. ภาพหัวการ์ด: ตั้ง `CARD_IMAGE_BASE_URL` (ดูวิธีเปลี่ยนภาพ ทดสอบ และข้อจำกัดของ LINE ใน [docs/line-cards.md](docs/line-cards.md))

## สร้างบัญชี อสม.

```bash
cd backend
uv run python scripts/create_osm.py --name "สมใจ ใจดี" --phone 0891234567 --tambon "ต.บ้านดง"
```

- ระบบจะถามรหัสผ่าน 2 ครั้ง (อย่างน้อย 8 ตัวอักษร) ไม่รับรหัสผ่านทาง argument เพื่อไม่ให้ค้างใน history ของ shell
- ได้ **รหัส อสม.** (`OSM-XXXX`) ไว้ให้ครอบครัวกรอกตอนสมัครที่ `/register`
- บัญชีถูกเก็บที่ `backend/data/osm_accounts.json` (เก็บแค่ hash ของรหัสผ่าน และไม่ถูก commit) แล้ว **restart backend** เพื่อให้ล็อกอินได้
- ตอนนี้ repo ยังเป็นแบบหน่วยความจำ เมื่อทำ DynamoDB แล้ว สคริปต์นี้ต้องเปลี่ยนไปเขียนลงตาราง

## ย้ายขึ้นโดเมนจริง: เช็กลิสต์ LINE

| ค่า | ตอนทดสอบ (ngrok) | ตอน deploy |
|---|---|---|
| LIFF endpoint + `LIFF_ID` (frontend) | `https://<ngrok>/family` | `https://<โดเมนจริง>/family` (แก้ endpoint หรือสร้าง LIFF ตัวใหม่ใน LINE Login channel เดิม) |
| `LINE_LOGIN_CHANNEL_ID` (backend) | 2012737129 | ค่าเดิม (ถ้าใช้ channel เดิม) |
| Webhook URL ใน LINE OA | `https://<ngrok>/v1/line/webhook` (frontend ส่งต่อให้ backend) | `https://<โดเมนจริง>/v1/line/webhook` (ผ่าน frontend หรือชี้ backend ตรงก็ได้) |
| เมนู LINE | LIFF ตัวทดสอบ | `uv run python scripts/setup_rich_menu.py --liff-id <LIFF ID ตัวจริง>` |
| `CARD_IMAGE_BASE_URL` | branch ทดสอบ | `main` หรือ S3/CloudFront |
| `LINE_TO_USER_IDS` | userId ของทีม | ลบออก (production ไม่ใช้) |

## Decisions

- **Demo reset supports both memory and DynamoDB:** `/v1/demo/reset` clears every item in the configured table and reseeds it when using DynamoDB. The route is available only with `DEMO_MODE=true`, which configuration forbids in production. Startup seeds only when the demo OSM is absent, so restarts preserve existing data.
- **แดชบอร์ดลูกหลาน `/family` (ผู้ใช้สั่งเพิ่ม 2026-11-21 นอกขอบเขต §0 เดิม):** เข้าผ่าน LINE Login (LIFF) จากปุ่ม "ข้อมูลผู้สูงอายุ" ในเมนู LINE · backend ตรวจ ID token กับ LINE (`LINE_LOGIN_CHANNEL_ID`) แล้วออก session แยกจากของ อสม. (cookie `ltr_family`, path `/family`) · แสดงเฉพาะข้อมูลฉบับครอบครัว: สถานะ, summary_family, ยา, ตารางยา, อสม. ที่ดูแล **ไม่แสดง 2Q/9Q, เหตุผลความเสี่ยง, หลักฐานจากบทสนทนา, สรุปฉบับ อสม. และอารมณ์** · LINE Login channel ต้องอยู่ provider เดียวกับ Messaging API ไม่อย่างนั้น userId ไม่ตรงกัน
- **Rich menu ของ LINE OA (6 ปุ่ม):** ปุ่มส่ง postback `menu=<key>` บอทตอบจากข้อมูลจริงเฉพาะลูกหลานที่เชื่อม LINE แล้ว (`app/services/line_menu.py`) ไม่แสดงเรื่อง 2Q/9Q หรือเหตุผลความเสี่ยง ปุ่ม "ตั้งค่าการแจ้งเตือน" ตอบว่า "เร็ว ๆ นี้" เพราะยังไม่มีฟีเจอร์ ปุ่ม "ติดต่อเจ้าหน้าที่" แสดงแค่ชื่อและตำบลของ อสม. **ไม่แสดงเบอร์ อสม.** (เลือกทางที่ปลอดภัยด้าน privacy) สร้าง/เปลี่ยนเมนูด้วย `uv run python scripts/setup_rich_menu.py`
- **ปิด `cacheComponents` ของ Next.js 16:** ทุกหน้าที่มีข้อมูลเป็นข้อมูลส่วนตัวรายบัญชีและต้อง `no-store` จึงใช้ dynamic rendering ล้วน ลดความเสี่ยงที่ข้อมูลสุขภาพจะถูก cache ข้ามผู้ใช้
- **Tailwind v4 ผ่าน `@tailwindcss/postcss`** ตาม CLAUDE.md §1 (create-next-app รุ่นนี้ตั้งค่าเริ่มต้นเป็น `@tailwindcss/turbopack` แต่ PostCSS ยังเป็นวิธีที่เอกสาร Next.js รองรับ และใช้ได้กับ vitest ด้วย)
- **Dashboard อสม. ทำตามแบบ "Caregiver & Staff Command Center" ของทีม (2026-11-21):** โทนแดง ฟอนต์ Plus Jakarta Sans + Sarabun และแบรนด์ True 5G / MorDee ตามที่ทีมแจ้งว่าเป็นพาร์ทเนอร์ ส่วนที่ระบบยังไม่ได้วัดจริง (Acoustic Tremor, อสม. ประจำการ, 5G SLA, กราฟ 30 วัน, แผนที่ GPS) ติดป้าย "ข้อมูลตัวอย่าง" และปุ่มของฟีเจอร์ที่ยังไม่ได้ทำ (Broadcast, ส่งออก สสจ., MorDee, ฟังเสียง, เมนูอื่น) เป็นปุ่ม disabled ที่มีป้าย "เร็ว ๆ นี้" ข้อมูลส่วนที่เหลือมาจาก backend จริงทั้งหมด ตารางผู้สูงอายุไม่ทาสีพื้นหลังทั้งแถวตามแบบ (ยังมี badge สถานะ + จุดสีที่รูป และแถวที่ติดตามแล้วยังจางลง) และใช้ไอคอน lucide แทน Material Symbols
- **หน้าสมัคร `/register` ทำตามแบบ "Senior & Medication Setup" ของทีม (2026-11-21):** ใช้ header/footer และสีเดียวกับ Dashboard ฟิลด์ทั้งหมดตาม §7.1 (รวม consent 4 ข้อ, honeypot, ค่าไม่หายเมื่อ validation ไม่ผ่าน) แผงจำลองสายด้านขวาอัปเดตตามชื่อ ยา และเวลาที่กรอก ส่วนที่แบบมีแต่ระบบยังไม่มี (AI OCR ซองยา, สายรอบเย็น, เลือกสำเนียงอื่น, บุคลิก "น้องต้นกล้า", Test Call) เป็น "เร็ว ๆ นี้" **ตัดออกจากแบบ:** ขนาดยา/สรรพคุณยา และประโยคเตือนที่แนะนำวิธีกินยา (ขัดกับ "AI จะไม่แนะนำยาหรือขนาดยา"), "1669 Auto Dispatch" และ "โทรคู่สายฉุกเฉินอัตโนมัติ/ส่งพิกัด GPS" (ระบบไม่ได้เรียกรถพยาบาลเอง ใช้ "แนะนำ 1669 ทันที" แทน), ช่องพิกัดบ้านและปีเกิด (ไม่จำเป็นต่อบริการ เก็บข้อมูลเท่าที่จำเป็นตาม PDPA) และเบอร์ 1242/True iService (ช่องทางช่วยเหลือจริงคือ อสม. ในพื้นที่)
- **หน้าสาธารณะใช้โทนขาว-แดง ส่วน Dashboard ใช้น้ำเงิน:** ตามที่ผู้ใช้เลือก (อ้างอิงแบบหน้าแรกที่ทีมส่งมา) ทำผ่าน class `theme-public` ที่ override `--color-brand-*` แยก Dashboard ไว้เป็นน้ำเงินเพื่อให้สีแดงที่นั่นหมายถึง 🔴 เร่งด่วนอย่างเดียว
- **`npm test` เรียกผ่าน `scripts/vitest.mjs`:** บน Windows ถ้า terminal เปิดด้วยตัวอักษรไดรฟ์ตัวเล็ก (`c:\`) vitest จะโหลดตัวเองซ้ำสองชุดแล้ว crash สคริปต์นี้แก้ cwd ให้ตรงกับดิสก์ก่อนเรียก vitest
- **โมเดล `anthropic.claude-sonnet-5` ใน ap-southeast-1** (กติกางาน ดู `.kiro/steering/tech.md`) ไม่ใช้ cross-region inference profile ข้อมูลจึงประมวลผลใน Singapore เท่านั้น
- **ไม่ส่ง `temperature`:** CLAUDE.md กำหนด `temperature=0` แต่ claude-sonnet-5 ปฏิเสธพารามิเตอร์นี้ (deprecated) ผลลัพธ์ที่คงที่มาจากการบังคับ tool + Pydantic validation แทน
- **`maxTokens=2000` แทน 800:** คำตอบภาษาไทยใช้โทเคนมาก ที่ 800 โทเคน เคส red ถูกตัดกลางคำตอบ (`stopReason=max_tokens`) แล้วตกไป fallback
- **Guardrail ใส่เฉพาะเมื่อตั้ง `BEDROCK_GUARDRAIL_ID`:** ตอน dev ยังไม่ได้สร้าง guardrail ส่วน production จะไม่ยอมเริ่มถ้าไม่ได้ตั้ง
- **กฎ "ล้ม" อย่างเดียวเป็นแค่ 🟡:** 🔴 เฉพาะล้มแล้วศีรษะกระแทกหรือลุกไม่ได้ (ตาม §5A.3) เพื่อไม่ให้ "เมื่อปีก่อนเคยล้ม" เป็น 🔴 ส่วนคำปฏิเสธดูจากข้อความที่ยังมีวรรณยุกต์ ("ทำไม" ไม่นับเป็นคำปฏิเสธ)
- **การ์ด 🔴 ของลูกหลานใช้ `summary_family`** (ผ่านตัวกรองคำต้องห้ามแล้ว) ส่วนกรณีทำร้ายตัวเองใช้ข้อความกลางเท่านั้น ไม่มีถ้อยคำจาก transcript
- **`notify_osm` push ครั้งเดียว:** บันทึก `osm_request_notified_at` ก่อน push เพื่อให้กดซ้ำแล้วไม่ส่งซ้ำ
- **Request limit (M2, 2026-11-28):** `/v1/demo/*` ทุกตัว (คุยสดกับ Bedrock/AgentCore, TTS ElevenLabs, STT, จำลองสาย) จำกัด **30 ครั้ง/นาที/ผู้ใช้** (`DEMO_REQUESTS_PER_MIN`) ผู้ใช้ระบุด้วย hash ของ session ที่ Next.js ส่งมาใน `X-Client-Key` (ไม่ส่ง session จริง) ถ้าไม่ได้ล็อกอินใช้ IP · **สายละไม่เกิน 10 นาที** (`MAX_CALL_SEC`): หน้าเว็บวางสายเอง และ TTS หยุดพูดหลัง 10 นาที · TTS ต่อสายไม่เกิน `TTS_MAX_CHARS_PER_CALL` ตัวอักษร · login 5 ครั้ง/15 นาที · สมัคร 10 ครั้ง/ชั่วโมง · ทั้งหมดอยู่ในหน่วยความจำต่อ task จึงต้องเสริมด้วย AWS WAF เมื่อ scale หลาย task
- **Rate limit ใช้ IP ที่ Next.js ส่งมาใน `X-Client-IP`** (เชื่อได้เพราะต้องมี internal token) production ต้องเสริมด้วย AWS WAF
- **ยังไม่เก็บ transcript ถาวร** (`RETAIN_TRANSCRIPT_DAYS` ยังไม่ได้ทำ ค่าเริ่มต้น 0 จึงไม่มีผล)
- **หน้า `/call` (เฟส 1, 2026-11-28):** ตอนนี้เปิดเฉพาะ `DEMO_MODE=true` และต้องล็อกอินเป็น อสม. (แบบเดียวกับ `/demo`) ใช้ข้อมูลสมมติเท่านั้น ทางเข้าจาก LINE ของผู้สูงอายุ (LIFF) ยังไม่ทำ เพราะต้องมีวิธียืนยันตัวผู้สูงอายุก่อน · เสียงเข้าใช้ Transcribe แบบ presigned URL เดิม เสียงออกผ่าน `/call/tts` → backend → ElevenLabs ทีละประโยค · ระหว่างเสียงเรียกเข้า หน้าเว็บขอคำทักทายและเสียงไว้ก่อน รับสายแล้วจึงพูดได้ทันที · ตอบช้าเกิน 3 วินาทีพูดคำรับสั้น ๆ · พูดแทรกด้วยปุ่ม (VAD อัตโนมัติระหว่างเล่นเสียงยังไม่ทำ) · กฎใน backend บังคับให้ประโยคแรกของทุกสายบอกว่าเป็น AI (§00.2) ไม่พึ่งโมเดล
- **TTS: โมเดล `eleven_v4_turbo` (2026-11-28):** ถูกที่สุดในรุ่นที่รองรับภาษาไทย ($0.04/1K ตัวอักษร) Flash/Turbo v2.5 ไม่มีไทย · กฎประหยัดเครดิตใน `app/ai/tts.py`: ทีละประโยค ≤ 300 ตัวอักษร, cache ประโยคซ้ำ (S3 หรือหน่วยความจำ), เพดานต่อสาย `TTS_MAX_CHARS_PER_CALL`, log จำนวนตัวอักษรต่อสาย (id แบบ hash ไม่มีข้อความ) · ElevenLabs ล่ม/ช้า/เกินเพดาน → `/v1/demo/tts` ตอบ 204 แล้วหน้าเว็บแสดงเป็นข้อความ สายไม่ค้าง · **แผนฟรีของ ElevenLabs เรียกเสียงจาก Voice Library ผ่าน API ไม่ได้ (402 `paid_plan_required`)** ต้องใช้แผนที่จ่ายเงิน หรือเสียง premade
- **TTS ใช้ ElevenLabs (บริการนอก AWS, ผู้ใช้อนุมัติ 2026-11-28):** AWS ยังไม่มีเสียงภาษาไทย (Amazon Polly และ Amazon Nova Sonic ไม่รองรับภาษาไทย) ผู้จัดอนุญาตให้ใช้บริการเสียงนอก AWS ได้ ทำเป็น adapter ใน `backend/app/ai/tts.py` เพื่อสลับไปใช้โมเดลบน SageMaker ได้ภายหลัง API key อยู่ใน AWS Secrets Manager เท่านั้น ไม่อยู่ในหน้าเว็บหรือ repo · STT ยังใช้ Amazon Transcribe (streaming, th-TH)
- **ElevenLabs ล่มแล้วไม่สลับไป Polly (2026-11-28):** Polly ไม่มีเสียงไทย จึงให้น้องหลานแสดงประโยคบนจอแทน และสายคุยต่อได้ (`/call/tts` ตอบ 204) · error อื่นในสาย (ไมค์ไม่อนุญาต, เงียบ, เน็ตหลุด, AI ล้ม, ส่งสรุปไม่สำเร็จ) ขึ้นข้อความไทยพร้อมปุ่ม "ลองอีกครั้ง" · ปุ่ม "ส่งสรุปอีกครั้ง" ส่ง `call_id` เดิม ทำให้ไม่ส่งการ์ด LINE ซ้ำ

## ยังไม่ได้ทำ

- หน้า `/demo` บนเว็บ และการต่อ `agent.py` เข้ากับ `/v1/demo/calls`
- fixtures ให้ครบ 24 ชุด + `scripts/eval_bedrock.py` + `docs/eval-results.md` (ตอนนี้มี 8 ชุด)
- Bedrock Guardrail จริง, Dockerfile/deploy

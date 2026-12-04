# หลานโทรหา (LarnTorHa)

> **เพื่อนคุยคือวิธี การดูแลคือเป้าหมาย**

"น้องหลาน" ผู้ช่วย AI โทรคุยกับผู้สูงอายุที่อยู่คนเดียววันละครั้งด้วยเสียงภาษาไทย ชวนคุยแบบเพื่อน แทรกเรื่องการกิน การนอน และการกินยา หลังวางสาย Amazon Bedrock สรุปสายและจัดระดับ 🟢🟡🔴 แล้วส่งการ์ดเข้า **LINE ของลูกหลาน** และขึ้น **Dashboard ของ อสม.** เรียงตามความเสี่ยง

- ระบบไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินแนะนำโทร **1669** (สุขภาพจิต **1323**) ระบบไม่เรียกรถพยาบาลเอง
- น้องหลานบอกทุกสายว่าเป็น AI · ไม่บอกชื่อยาหรือขนาดยา · ไม่ถามเรื่องเงิน บัญชี หรือ OTP
- ข้อมูลในระบบเป็นข้อมูลสมมติ หรือผู้ทดสอบที่ยินยอม PDPA แล้วเท่านั้น

| ลิงก์ | |
|---|---|
| ระบบจริง (ECS) | https://la-9f0c86215a594b23b4c8d9bb2ea44061.ecs.ap-southeast-1.on.aws/ |
| Microsite นำเสนอ (CloudFront) | https://d19qx3motyr2j4.cloudfront.net |
| LINE OA | @231vdspj |
| สเปก / สถานะงาน | [CLAUDE.md](CLAUDE.md) · [docs/PROGRESS.md](docs/PROGRESS.md) · [docs/M2-CHECKLIST.md](docs/M2-CHECKLIST.md) |
| ต้นทุน / ผล eval | [docs/COST.md](docs/COST.md) · [docs/eval-results.md](docs/eval-results.md) · [docs/dialect-eval.md](docs/dialect-eval.md) |
| เอกสารนำเสนอ | [docs/MVP-PACK.md](docs/MVP-PACK.md) · [docs/DEMO-SCRIPT.md](docs/DEMO-SCRIPT.md) |

## สถาปัตยกรรมบน AWS

```mermaid
flowchart LR
  subgraph Users["ผู้ใช้"]
    E["ผู้สูงอายุ<br/>หน้า /call (เบราว์เซอร์มือถือ)"]
    F["ลูกหลาน<br/>LINE + LIFF /family"]
    O["อสม.<br/>Dashboard"]
  end

  subgraph AWS["AWS ap-southeast-1"]
    ALB["ALB (HTTPS)<br/>ECS Express Mode"]
    subgraph ECS["ECS Fargate task"]
      N["Next.js 16<br/>หน้าเว็บ + Route Handlers"]
      B["FastAPI backend<br/>pipeline + กฎความปลอดภัย"]
    end
    T["Amazon Transcribe<br/>streaming th-TH"]
    AC["Bedrock AgentCore Runtime<br/>น้องหลาน (Strands)"]
    MEM["AgentCore Memory<br/>ความจำรายคน"]
    BR["Amazon Bedrock<br/>Claude Sonnet 5 + Guardrails"]
    DDB[("DynamoDB<br/>single table")]
    S3["S3<br/>TTS cache 30 วัน"]
    SM["Secrets Manager"]
    CW["CloudWatch<br/>logs + EMF metrics + alarms"]
  end

  EL["ElevenLabs TTS<br/>(AWS ยังไม่มีเสียงไทย)"]
  LINE["LINE Messaging API"]

  E -- "เสียง (presigned URL 5 นาที)" --> T
  E --> ALB
  F --> ALB
  O --> ALB
  ALB --> N --> B
  B -- "คำตอบทีละประโยค (stream)" --> AC
  AC --> BR
  B -- "บทสนทนาหลังวางสาย / ดึงความจำ ≤ 2 เรื่อง" --> MEM
  B -- "สรุป + ระดับความเสี่ยง" --> BR
  B -- "ทีละประโยค" --> EL
  B <--> S3
  B <--> DDB
  B -- "การ์ด 🟢🟡🔴" --> LINE
  LINE -- "webhook" --> ALB
  SM -. "ความลับทั้งหมด" .-> ECS
  ECS -. "log / metric" .-> CW
```

**หนึ่งสาย:** ไมค์ → Transcribe → backend ตรวจคำอันตรายทุกประโยค (บังคับแนะนำ 1669) → น้องหลานบน AgentCore ตอบแบบ stream → ElevenLabs พูดทีละประโยค (พูดแทรกได้) → วางสาย → Bedrock สรุป 2 ฉบับ + จัดระดับ (กฎความปลอดภัยยกระดับได้ ห้ามลด) → การ์ด LINE ลูกหลาน + Dashboard อสม. + ความจำสำหรับสายถัดไป

## ฟีเจอร์หลัก

| ส่วน | มีอะไร |
|---|---|
| สายผ่านเว็บ `/call` | เสียงเรียกเข้า, มาสคอต 3 สถานะ (ฟัง/คิด/พูด), ป้าย "น้องหลานเป็น AI", ตอบทีละประโยค (ประโยคแรก ~0.8 วิ), พูดแทรกอัตโนมัติ + ปุ่ม, คำรับเมื่อช้าเกิน 3 วิ, รับมือ error ทุกแบบด้วยข้อความไทย + ลองใหม่ |
| น้องหลาน (AgentCore) | เพื่อนคุยไม่ใช่พยาบาล, ถามยา 1 ครั้ง + นุ่ม ๆ อีก 1 ครั้งใกล้จบ (นับในโค้ด), ตอบความรู้สุขภาพจาก 20 เรื่องที่เขียนไว้ (ไม่แต่งเอง), ปฏิเสธเรื่องยา, ความจำรายคน ≤ 2 เรื่อง/สาย, ทำตามค่าที่ครอบครัวตั้ง |
| สรุปหลังวางสาย (Bedrock) | สรุปลูกหลาน + สรุป อสม., ระดับ 🟢🟡🔴 + เหตุผล + หลักฐานจากบทสนทนา, "วันนี้เล่าว่า…", "สังเกตว่า…" เทียบ 7 สาย (กฎตัดสิน), คำตอบเรื่องที่ลูกหลานฝากถาม · eval 26 ชุด: red recall 100%, accuracy 96.2% |
| ลูกหลาน (LINE + `/family`) | การ์ดทุกสาย, ดู/ลบความจำ, ฝากเรื่องให้ถามวันละ 1 เรื่อง, ตั้งค่าน้องหลาน (ชื่อ เสียงสำเร็จรูป คำเรียก ภาษาถิ่น เรื่องที่ไม่ให้พูดถึง) · ไม่มี 2Q/9Q ทุกช่องทาง |
| อสม. (Dashboard) | เรียงตามความเสี่ยง, สรุปรายวัน 14 วัน, อ่านบทสนทนา (เมื่อเปิดเก็บ), "AI สรุปไม่ตรง", บันทึกการติดตามแบบเลือกประเภท + นับรายสัปดาห์, ผลการทดสอบ + CSV |
| ความปลอดภัย / ค่าใช้จ่าย | ความลับใน Secrets Manager, `ENV=production`, request limit, Guardrail, alarm 4 ตัว, ตัวนับต้นทุนต่อสาย (142 บาท/ผู้ใช้/เดือน) |

## รันแบบ dev (ไม่ต้องมี Docker)

```bash
# backend (:8000)
cd backend && cp .env.example .env && uv sync && uv run uvicorn app.main:app --reload --port 8000
# frontend (:3000)
cd frontend && cp .env.example .env && npm install && npm run dev
```

- ตั้ง `INTERNAL_API_TOKEN` ให้เป็นค่าเดียวกันทั้งสองฝั่ง และตั้ง `SESSION_SECRET` / `CALLS_API_TOKEN` (สุ่มค่าได้ด้วย `python -c "import secrets;print(secrets.token_urlsafe(32))"`)
- **ใช้ Bedrock จริง:** ตั้ง `AI_PROVIDER=bedrock` และ `BEDROCK_MODEL_ID=anthropic.claude-sonnet-5` แล้ว `aws sso login` ก่อน ถ้าไม่มี AWS ให้ใช้ `AI_PROVIDER=fake` (กฎ + template)
- **โหมดเดโม:** ตั้ง `DEMO_MODE=true` ทั้งสองฝั่ง ระบบจะเปิด `/v1/demo/*` และบัญชีเดโม (เบอร์ `0812345678` · รหัสผ่าน `demo-password` **เฉพาะในเครื่อง** · ระบบจริงใช้รหัสจาก Secrets Manager ดู docs/PROGRESS.md)
- ข้อมูล seed เป็นบุคคลสมมติทั้งหมด

หรือใช้ `docker compose up --build` (frontend + backend + DynamoDB Local)

## ตรวจคุณภาพ

```bash
cd backend && uv run ruff check . && uv run mypy app && uv run pytest
cd frontend && npm run lint && npx tsc --noEmit && npm test && npm run build
# e2e: เปิด backend (DEMO_MODE=true) และ frontend ไว้ก่อน
cd frontend && INTERNAL_API_TOKEN=<ค่าเดียวกับ .env> E2E_BASE_URL=http://localhost:3000 npx playwright test
# Bedrock จริง (มีค่าใช้จ่าย): eval 26 ชุด / ความรู้สุขภาพ / คลังคำภาษาถิ่น
cd backend && uv run python scripts/eval_bedrock.py --write
cd LarnTorHaCloud/app/LarnTorHa && uv run python eval_health.py
cd backend && uv run python scripts/eval_dialects.py --write
```

## Deploy (ใช้วิธีนี้เท่านั้น)

1. **agent:** `cd LarnTorHaCloud && agentcore deploy --diff -y` (ตรวจว่าเปลี่ยนแค่ที่ตั้งใจ) แล้ว `agentcore deploy -y`
2. **เว็บ:** `git archive` → S3 `source/larntorha.zip` (bucket ของ stack `larntorha-build`) → CodeBuild `larntorha-images` (`TAG=bNN-<sha>`) → update stack `larntorha-app` เปลี่ยน `ImageTag` (พารามิเตอร์อื่นใช้ค่าเดิม)
3. หลัง deploy: `/login` ต้อง 200 · `/demo` `/call` ต้อง 307 → `/login` · ดู CloudWatch `/ecs/larntorha` ว่าไม่มี error · ถ้าพังให้ rollback `ImageTag` ก่อนหน้าทันที
4. วันละไม่เกิน 5 รอบ (`.kiro/steering/working-rules.md`) · stack อื่น: `larntorha-alarms`, `larntorha-tts-cache`, `AgentCore-LarnTorHaCloud-default`

## เครื่องมือ

```bash
cd backend
uv run python scripts/create_osm.py --name "สมใจ ใจดี" --phone 0891234567 --tambon "ต.บ้านดง"  # บัญชี อสม. (ถามรหัสผ่าน)
uv run python scripts/create_testers.py --table <ตาราง> --count 5    # บัญชีผู้ทดสอบ (รหัสใน Secrets Manager larntorha/testers)
uv run python scripts/cost_report.py --dynamo --table <ตาราง> --bill  # ต้นทุนต่อผู้ใช้จากสายจริง + บิล
uv run python scripts/setup_rich_menu.py --liff-id <LIFF ID>          # เมนู LINE OA
```

## ตั้งค่า LINE Official Account

1. สร้าง Messaging API channel ที่ [LINE Developers Console](https://developers.line.biz/console/) แล้วเก็บ **Channel secret** และ **Channel access token (long-lived)** ไว้ใน Secrets Manager (dev ใส่ใน `backend/.env`)
2. Webhook URL: `https://<โดเมน>/v1/line/webhook` เปิด **Use webhook** แล้วกด **Verify** (ต้องได้ 200) และปิด auto-reply/greeting ของ OA
3. เพิ่มเพื่อน OA แล้วพิมพ์รหัสเชื่อม: ลูกหลานของ seed ใช้ `LTH-100001` … `LTH-100007` · ผู้ทดสอบใช้ `LTH-9000N0`/`LTH-9000N1` · อสม. กด "สร้างรหัสเชื่อม LINE" ใน Dashboard
4. รูปการ์ดเสิร์ฟจาก backend (`/static/cards`, ตั้ง `CARD_IMAGE_BASE_URL`) ดูรายละเอียดใน [docs/line-cards.md](docs/line-cards.md)

## Decisions

- **AWS ก่อนเสมอ (§00.0):** บริการนอก AWS มี 2 ตัว คือ **ElevenLabs** (TTS: AWS ยังไม่มีเสียงไทย ทั้ง Polly และ Nova Sonic, ผู้ใช้อนุมัติ 28 พ.ย.) และ **LINE Messaging API** (ไม่มีทางเลือกบน AWS) · key ทั้งหมดอยู่ใน Secrets Manager
- **TTS `eleven_v4_turbo`:** ถูกที่สุดในรุ่นที่รองรับภาษาไทย ($0.04/1K ตัวอักษร) · ทีละประโยค ≤ 300 ตัวอักษร, cache S3 30 วัน, เพดานต่อสาย · ล่ม/ช้า/เกินเพดาน = แสดงประโยคเป็นข้อความ สายคุยต่อได้ (ไม่สลับไป Polly เพราะไม่มีเสียงไทย) · แผนฟรีเรียกเสียงจาก Voice Library ผ่าน API ไม่ได้ · ห้ามโคลนเสียงคนจริง เลือกจากเสียงสำเร็จรูปเท่านั้น (`TTS_VOICE_PRESETS`)
- **โมเดล `anthropic.claude-sonnet-5` ใน ap-southeast-1** ไม่ใช้ cross-region inference ข้อมูลประมวลผลใน Singapore · ไม่ส่ง `temperature` (รุ่นนี้ปฏิเสธ) ความคงที่มาจากการบังคับ tool + Pydantic · `maxTokens=2000` เพราะคำตอบไทยใช้โทเคนมาก
- **Prompt caching ของน้องหลาน:** ลดค่า Bedrock ตอนคุยสด 70% และเร็วขึ้น (docs/COST.md)
- **Claude Haiku สำหรับรอบคุยสด: ทดลองแล้ว ไม่ใช้ (5 ธ.ค.):** ใน ap-southeast-1 Haiku 5.5 เรียกได้เฉพาะ inference profile แบบ `global.` (ข้อมูลอาจถูกประมวลผลนอก Singapore) และใน eval ช้ากว่า Sonnet 5 ที่รันใน region (ประโยคแรก median 1814/1600 ms เทียบ 1326/1238 ms) จึงคง Sonnet ใน region ไว้ · โค้ด agent รองรับ `CHAT_MODEL_ID` ไว้ (ว่าง = Sonnet) ถ้าจะเปลี่ยนต้องจด region ที่ประมวลผลในหัวข้อ PDPA ก่อน
- **ความจำ AgentCore Memory เก็บเฉพาะคำพูดของผู้สูงอายุ (5 ธ.ค.):** ไม่เก็บประโยคของน้องหลาน เพราะอาจมีรายละเอียดที่ AI เติมเอง
- **กฎความปลอดภัยไม่ฝากไว้กับโมเดล:** คำอันตรายตรวจด้วยโค้ดทุกประโยค (บังคับแนะนำ 1669), ประโยคแรกต้องบอกว่าเป็น AI, การถามยา/สุขภาพซ้ำนับในโค้ด, คำถามเรื่องยาถูกตัดที่เครื่องมือ, การรวมระดับ "กฎยกได้ ห้ามลด"
- **กฎ "ล้ม" อย่างเดียวเป็นแค่ 🟡:** 🔴 เฉพาะล้มแล้วศีรษะกระแทกหรือลุกไม่ได้ เพื่อไม่ให้ "เมื่อปีก่อนเคยล้ม" เป็น 🔴
- **โหมดเดโมใน production (§6.5, ผู้ใช้ตัดสินใจ 28 พ.ย.):** mentor ต้องลองที่ลิงก์จริงได้ · `ENV=production` เปิดเดโมได้เมื่อใช้ DynamoDB, ต้องล็อกอิน, มี request limit · **ปุ่มรีเซ็ตลบเฉพาะบัญชีเดโมและผู้สูงอายุของบัญชีนั้น** บัญชีผู้ทดสอบและข้อมูลอื่นไม่ถูกลบ · การ์ดสำรองไป LINE ผู้นำเสนอใช้ได้เฉพาะผู้สูงอายุของบัญชีเดโม
- **ความจำรายคน (AgentCore Memory):** strategy สำเร็จรูป SEMANTIC + USER_PREFERENCE แยก namespace ต่อคน · ก่อนเขียนตัดคำถาม/คำตอบ 2Q, ตัวเลขยาว, ที่อยู่ละเอียด และประโยคที่สั่ง AI · strategy เขียนเป็นอังกฤษจึงแปลไทยด้วย Bedrock ก่อนแสดง · ความจำเชิงปฏิเสธและเรื่องเงินไม่ใช้ชวนคุย · ลูกหลานไม่เห็นความจำที่เกี่ยวกับ 2Q
- **ไม่เก็บบทสนทนาเป็นค่าเริ่มต้น (§5A.6):** เก็บเฉพาะเมื่อ `RETAIN_TRANSCRIPT_DAYS > 0` และมี consent ข้อ (1) เป็น item แยกที่มี TTL
- **ความรู้สุขภาพ 20 เรื่องแทน Knowledge Base ชั่วคราว (§00.7 อนุญาต):** ทำเป็นเครื่องมือที่คืนข้อความที่เขียนไว้แล้ว โมเดลห้ามแต่งเอง · ต้องให้ทีมตรวจกับเอกสารกรมอนามัย/กรมการแพทย์ก่อนใช้จริง
- **ภาษาถิ่น:** คลังคำเป็นไฟล์ JSON ต่อภาค โหลดเข้ากฎตอนเริ่มระบบ ไฟล์เสีย/ป้ายผิดไม่มีทางลบกฎเดิม
- **แดชบอร์ดลูกหลาน `/family`:** LINE Login (LIFF) ตรวจ ID token กับ LINE แล้วออก session แยก (`ltr_family`) · แสดงเฉพาะข้อมูลฉบับครอบครัว ไม่มี 2Q/9Q เหตุผลความเสี่ยง หลักฐาน สรุป อสม. และอารมณ์
- **Rich menu 6 ปุ่ม:** ปุ่ม "ข้อมูลผู้สูงอายุ" เปิด LIFF `/family` · "ติดต่อเจ้าหน้าที่" แสดงชื่อและตำบลของ อสม. ไม่แสดงเบอร์
- **Request limit:** `/v1/demo/*` 30 ครั้ง/นาที/ผู้ใช้ (hash ของ session) · สายละไม่เกิน 10 นาที · login 5 ครั้ง/15 นาที · สมัคร 10 ครั้ง/ชั่วโมง · อยู่ในหน่วยความจำต่อ task จึงต้องเสริม AWS WAF เมื่อ scale หลาย task
- **Log ราย request ของ Next.js:** preload `request-log.cjs` (Next.js log เฉพาะตอน dev) บันทึก method/route/status/ms ในรูป EMF ไม่บันทึก query, header, cookie, body หรือ IP
- **ปิด `cacheComponents` ของ Next.js 16:** ทุกหน้าเป็นข้อมูลส่วนตัวรายบัญชี ใช้ dynamic rendering + `no-store`
- **`npm test` ผ่าน `scripts/vitest.mjs`:** บน Windows ถ้าไดรฟ์เป็นตัวเล็ก vitest จะโหลดตัวเองซ้ำแล้ว crash
- **ธีม:** หน้าสาธารณะโทนขาว-แดง (`theme-public`), Dashboard โทนแดงตามแบบ "Caregiver & Staff Command Center" ของทีม · ไอคอน lucide · ตัวเลขที่ระบบยังไม่ได้วัดจริงติดป้าย "ข้อมูลตัวอย่าง" ปุ่มที่ยังไม่ทำเป็น "เร็ว ๆ นี้" (หน้า `/dashboard` แสดงเฉพาะข้อมูลจริง)
- **หน้าสมัคร `/register`:** ฟิลด์ตาม §7.1 ครบ ตัดขนาดยา/คำแนะนำยา, "1669 Auto Dispatch", พิกัดบ้าน และปีเกิดออกจากแบบ (ขัดกฎหรือไม่จำเป็นตาม PDPA)

## ยังไม่ได้ทำ

- โทรเข้ามือถือจริง (Amazon Connect หรือ Twilio) — รอตัดสินใจเรื่องเบอร์และค่าใช้จ่าย
- Bedrock Knowledge Bases จากเอกสารต้นฉบับ (ตอนนี้ใช้ความรู้ 20 เรื่อง)
- หน้า `/call` ใน LIFF สำหรับผู้สูงอายุ (ตอนนี้เปิดผ่านบัญชี อสม. ในโหมดเดโม) · การ์ดแดงระหว่างสาย + รอรับทราบ 5 นาที (EventBridge)
- ภาษาอังกฤษทั้งเว็บ · หน้า consent ผู้ทดสอบ + ลบข้อมูลผู้ทดสอบคำสั่งเดียว · คลังคำภาษาถิ่นฉบับเต็ม

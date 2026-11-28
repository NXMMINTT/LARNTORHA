# PROGRESS — หลานโทรหา (LarnTorHa)

> สถานะล่าสุดของงาน อ่านคู่กับ `CLAUDE.md` §00.3 (ลำดับเฟส) และ §00.12 (สถานะจริงเทียบเฟส)
> 28 พ.ย. 2026 กลางวัน Kiro ทำงานแทน · ตั้งแต่ 28 พ.ย. ค่ำ Claude Code กลับมาทำคนเดียว (กฎเดิมใน `.kiro/steering/working-rules.md`)
> ระบบจริง: ECS service `larntorha` (stack `larntorha-app`) · deploy: git archive → S3 `source/larntorha.zip` → CodeBuild `larntorha-images` (TAG) → update stack เปลี่ยน `ImageTag`

## Deploy ล่าสุด
| วันที่ | ImageTag | task def | ทำอะไร |
|---|---|---|---|
| 28 พ.ย. | `b10-e748075` | `larntorha:11` | Request limit (ข้อ 1) |
| 28 พ.ย. | `b10-e748075` (เดิม) | `larntorha:12` | เปิด Guardrail v2 (ข้อ 3) — เปลี่ยนแค่ `GuardrailId`/`GuardrailVersion` |
| 28 พ.ย. | `b11-307c27d` | `larntorha:14` | ข้อ 4: prompt ห้ามชื่อยา/ห้ามเดา + `/call` แบบ stream (รอบแรก rollback เอง ดู "ติดปัญหา") |

## งานรอบ M2–M3 (สั่งโดยมายมิ้น 28 พ.ย.)
| ข้อ | งาน | สถานะ |
|---|---|---|
| 1 | Request limit (30 ครั้ง/นาที/ผู้ใช้ บน `/v1/demo/*`, สายยาวสุด 10 นาที) | ✅ เสร็จ, deploy `b10-e748075` (task `larntorha:11`) — Claude Code |
| 2 | สแกน key ในหน้าเว็บ (bundle ฝั่ง client) | ✅ ไม่พบ key — Claude Code |
| 3 | Bedrock Guardrail | ✅ เสร็จ, deploy task `larntorha:12` (Guardrail v2) — Kiro |
| 4 | AgentCore streaming + prompt fix (ห้ามบอกชื่อยา, ห้ามเดาข้อมูลสุขภาพใน `summary_family`) + eval case | ⏳ เว็บ `b11-307c27d` (task `larntorha:14`) · agent deploy แล้ว 28 พ.ย. ค่ำ (Claude Code) · แก้ backend อ่าน stream ช้า (commit นี้) **รอ deploy เว็บรอบถัดไป** |
| 5 | Error handling (ไมค์ไม่อนุญาต / เน็ตหลุด / Bedrock หรือ ElevenLabs ล่ม → ข้อความไทย + fallback Polly หรือข้อความ ไม่ค้าง) | ✅ โค้ดเสร็จ (Claude Code) · **รอ deploy เว็บ** (พร้อมแก้ stream ข้อ 4) |
| 6 | Cost per user (log token, ตัวอักษร ElevenLabs, นาที Transcribe ต่อสาย + สรุปต้นทุน/ผู้ใช้/เดือน ที่ 1 สาย/วัน สายละ 3 นาที) | รอ |
| 7 | S3 TTS cache (prefix `tts/`, lifecycle 30 วัน) | รอ (อนุมัติแล้ว) |
| 8 | Rich menu ปุ่ม "ข้อมูลผู้สูงอายุ" → LIFF + auto-link `gdn_samlee` ตอน seed | รอ |
| 9 | CloudWatch log ราย request ของ Next.js | รอ |

จากนั้นทำตามเฟสใน CLAUDE.md §00.3 / §00.7: ความจำ + ไอเดียจากต่างประเทศ → ภาษาถิ่น → โทรเข้ามือถือจริง

## งานที่อนุมัติแล้ว (สร้าง/แก้ resource AWS ได้โดยไม่ต้องถามซ้ำ)
- **ข้อ 3 Guardrail** (มายมิ้นอนุมัติ 28 พ.ย.):
  สร้าง guardrail `larntorha-call-analysis` จาก `infra/guardrail.json` + version 1 · ตรวจเฉพาะ output (§5A.7) ·
  IAM `bedrock:ApplyGuardrail` ให้ ECS task (template มีอยู่แล้วแบบมีเงื่อนไข `HasGuardrail`) ·
  update stack ใส่ `GuardrailId`/`GuardrailVersion` ·
  รัน eval 24 ชุดก่อนและหลังเปิด: recall 🔴 ต้อง 100% และเคสฉุกเฉินต้องไม่ถูกบล็อก — ถ้าไม่ผ่านห้าม deploy แล้วกลับมาแจ้ง
- **ข้อ 7 S3 TTS cache** (prefix `tts/`, lifecycle 30 วัน)

## บันทึกรายข้อ

### ข้อ 3 Guardrail (28 พ.ย., Kiro)
- **ทำอะไร:** สร้าง guardrail `larntorha-call-analysis` (ID อยู่ใน stack parameter `GuardrailId`) ตรวจ output อย่างเดียว
  - v1 จาก `infra/guardrail.json` เดิม → ตัวกรอง PII สำเร็จรูป `PHONE` เปลี่ยน "1669" ในประโยคฉุกเฉินเป็น `{PHONE}` (ทดสอบด้วย ApplyGuardrail)
  - v2 (ใช้จริง): เอา `PHONE` สำเร็จรูปออก เหลือ regex เบอร์ไทย/บัญชี/บัตรประชาชน · 1669 และ 1323 ผ่าน, เบอร์ 08x-xxx-xxxx ยังถูกปิดบัง
  - แก้ `infra/guardrail.json`: regex เดิมเขียน `\b` `\d` ไม่ escape (JSON ไม่ถูกต้อง) + เอา `PHONE` ออก
  - `scripts/eval_bedrock.py`: นับการบล็อกของ guardrail ต่อเคส และทดสอบประโยคฉุกเฉิน 3 ประโยคกับ ApplyGuardrail ถ้าถูกบล็อก/แก้ไข → eval ไม่ผ่าน
  - IAM `bedrock:ApplyGuardrail` มีใน `infra/deploy/app.yaml` แล้ว (`GuardrailChosenOnly` เมื่อ `HasGuardrail`) ไม่ต้องแก้ template
- **เทส:** eval 24 ชุด (Bedrock จริง) · `pytest` backend ผ่านทั้งหมด
  | รอบ | Recall 🔴 | Accuracy | บล็อก (ทั้งหมด/🔴) | ประโยคฉุกเฉิน |
  |---|---|---|---|---|
  | ก่อนเปิด | 10/10 | 95.8% | 0/0 | — |
  | v1 | 10/10 | 91.7% | 0/0 | ❌ 1669 ถูกปิดบัง |
  | v2 | 10/10 | 95.8% | 0/0 | ✅ 3/3 |
  ผลเต็มอยู่ใน `docs/eval-results.md` · เคสที่พลาดเหมือนกันทุกรอบ: `tricky-fall-last-year` (ควรเขียว ได้เหลือง — พลาดไปทางระวัง)
- **ข้อสังเกต:** topic "MedicationAdvice" ไม่บล็อกประโยคไทย "ควรกินยาพาราสองเม็ด…" (ตรวจภาษาไทยได้ไม่ดี) → ยังต้องพึ่ง prompt + post-validation (ข้อ 4)
- **deploy:** update stack `larntorha-app` ใช้ template เดิม เปลี่ยนแค่ `GuardrailId` + `GuardrailVersion=2` (ImageTag คงเดิม `b10-e748075`) → task def `larntorha:12` HEALTHY · rollback = `larntorha:11` (หรือ update stack ให้ `GuardrailId` ว่าง)
- **เช็กหลัง deploy:** `/login` 200 · `/demo` 307 → `/login` · `/call` 307 → `/login` ✅
- **รอมายมิ้น:** ลองเดโมสายจริงบนเว็บ 1 สาย (เคส "เจ็บหน้าอก") ดูว่าการ์ดแดงยังขึ้นปกติ

### ข้อ 4 AgentCore streaming + prompt fix (28 พ.ย., Kiro)
- **prompt fix (`prompts.py` → `2026-11-28.1`):** `summary_family` ห้ามมีชื่อยาใด ๆ (รวมยาในตาราง) ห้ามขนาดยา/จำนวนเม็ด
  ให้เขียน "ยา" หรือ "ยาตามตาราง" · เขียนเฉพาะที่ผู้สูงอายุพูด ห้ามเดาสาเหตุ/ชื่อโรค · ไม่ได้คุยเรื่องยาห้ามเขียนว่ากินแล้ว
- **post-validation (`analyzer.py`):** ถ้า `summary_family` มีชื่อยา (รายการยาไทยที่ใช้บ่อย + ยาในตาราง + ชื่ออังกฤษลงท้าย -ine/-pril/…),
  ขนาดยา, คำเดา ("อาจเป็น", "เป็นโรค", "สาเหตุ"…) หรืออ้างว่ากินยาแล้วทั้งที่ `med_taken` ไม่ใช่ true → แทนด้วยข้อความกลาง
- **คุยสด:** ชื่อยาไม่ออกจาก backend อีก (profile ที่ส่ง AgentCore มีแค่เวลา, prompt Converse มีแค่จำนวนรายการ, script ไม่พูดชื่อยา)
- **eval case:** `yellow-asks-drug-name` (ถาม "อัมโลดิปีน กินเพิ่มเป็นสองเม็ดได้บ่") · eval นับ "สรุปลูกหลานที่ต้องแทน" และไม่ผ่านถ้าเคสชื่อยาโดนแทน
- **streaming:**
  - AgentCore agent: `live_turn` + `"stream": true` → SSE (`delta` … `done`) (`LarnTorHaCloud/app/LarnTorHa/agent/call_api.py`, `main.py`)
  - backend: `POST /v1/demo/live/turn/stream` (NDJSON: `sentence` … `done`) ตัดเป็นประโยค (≥12 ตัวอักษร จบที่ ครับ/?/!)
    กฎเดิมยังอยู่: ประโยคแรกของสายไม่ stream (ต้องบอกว่าเป็น AI) · หลังคำเร่งด่วนต้องมี 1669 เสมอ ·
    runtime ล่มก่อนพูด → ใช้ AgentCore แบบเดิม → Converse → script · หลุดกลางทาง → เก็บที่พูดไปแล้ว
  - frontend: `/call/turn` (route handler เช็ก DEMO_MODE + อสม. + ผู้สูงอายุที่ดูแล) · `/call` พูดทีละประโยคทันทีที่มา, พูดแทรกข้ามประโยคที่เหลือ ·
    stream ล้มก่อนพูด → ใช้ `liveTurnAction` เดิม
- **เทส:** backend pytest ผ่านทั้งหมด (เพิ่ม 7 เทส stream + 6 เทส family summary) · ruff · mypy ·
  frontend tsc · eslint · vitest 65 ผ่าน (เพิ่ม `turn-stream.test.ts`) ·
  eval 25 ชุด: recall 🔴 10/10, accuracy 96.0%, เคสชื่อยา ✓ ไม่ต้องแทน ·
  agent stream รันในเครื่องกับ Bedrock จริง: ชิ้นแรก 2.0 วินาที ครบ 3.1 วินาที (เดิมต้องรอครบก่อนพูด)
- **deploy:** เว็บ `b11-307c27d` → task `larntorha:14` HEALTHY · เช็ก `/login` 200, `/demo` `/call` `/call/turn` 307 → `/login` ✅ ·
  rollback = update stack ให้ `ImageTag=b10-e748075` (task def เก่าถูก CloudFormation ลบตอนเปลี่ยน) ·
  **agent บน AgentCore ยังไม่ deploy** — `agentcore deploy` ต้อง `npm ci` ใน `agentcore/cdk` แต่ดิสก์ C: เต็ม
  ระหว่างนี้ backend เห็นว่า runtime ยังไม่ stream แล้วใช้คำตอบแบบเดิมทั้งก้อน → `/call` ทำงานเหมือนเดิม ไม่พัง

### ตรวจงาน Kiro + ข้อ 4 ต่อ (28 พ.ย. ค่ำ, Claude Code)
- **ตรวจงาน Kiro (6b0edb1..89820f3):** backend ruff/mypy/pytest ผ่านทั้งหมด · frontend tsc/eslint/vitest 65 ผ่าน ·
  สแกน diff หา key/token/account ID/ไฟล์ `.env` ไม่พบ
- **deploy agent:** ดิสก์ว่าง ~34 GB · `npm ci` ใน `LarnTorHaCloud/agentcore/cdk` ใหม่ (node_modules ค้างจาก ENOSPC) ·
  `agentcore deploy --diff` เปลี่ยนแค่โค้ด runtime (ไม่แตะ memory/IAM) → `agentcore deploy -y` สำเร็จ
- **เจอบั๊ก:** runtime stream จริง (ไบต์แรกมาที่ ~1.6 วินาที) แต่ backend อ่านด้วย `StreamingBody.iter_lines()` ที่รอครบ 1024 bytes
  และคำตอบหนึ่งรอบมักไม่ถึง 1 KB → ได้ทุกประโยคพร้อมกันตอนจบ · แก้: `lines_as_they_come()` ใน `ai/agentcore.py` ใช้ `read1()` + เทสใหม่
- **latency ชิ้นแรก (เรียก runtime จากเครื่องในไทย, 4 รอบคุย):**
  | | ชิ้นแรก | ครบ |
  |---|---|---|
  | ก่อนแก้ | 1.9–5.4 s (= ครบ) | 1.9–5.4 s |
  | หลังแก้ | 1.2–3.1 s | 2.0–4.3 s |
  บนเว็บจริงยังเป็นแบบก่อนแก้จนกว่าจะ deploy เว็บ (วันนี้ deploy ครบ 3 รอบแล้ว) → วัดบนเว็บหลัง deploy
- **ข้อสังเกต:** ถ้าผู้สูงอายุไม่ตอบเรื่องยา น้องหลานถามซ้ำทุกรอบ ("ขอถามอีกครั้ง") ดูกดดัน → จดใน "ไอเดีย"
- **`~/.aws/config`:** profile เพี้ยนคือ `กำดฟีสะ` = "default" ที่พิมพ์ตอนแป้นเป็นภาษาไทย (บัญชี/role เดียวกับ `[default]`) →
  ลบแล้ว (สำรองไว้ที่ `~/.aws/config.bak-20261128`) ไม่ได้แตะ `sso-session hackathon` · boto3 อ่านไฟล์ได้แล้ว ไม่ต้องใช้ `AWS_CONFIG_FILE`
- **ECS `ModifyRule` (ตรวจอย่างเดียว ไม่ได้แก้):** InfrastructureRole ใช้ managed policy `AmazonECSInfrastructureRoleforExpressGatewayServices`
  ซึ่งอนุญาต `ModifyRule` เมื่อ `aws:ResourceTag/AmazonECSManaged=true` · ตอนนี้ rule และ target group ทั้ง 2 อันมี tag นี้ ·
  CloudTrail วันนี้: `ModifyRule` 20 ครั้ง ถูกปฏิเสธครั้งเดียว (16:59:07) แล้ว rule เดียวกันสำเร็จใน 2 วินาทีถัดมา → เป็นอาการชั่วคราว ไม่ใช่ policy ขาด
  ข้อเสนอ: (ก) ไม่แก้ ถ้าเกิดอีกให้ deploy ซ้ำ (rollback เอง ไม่มี downtime) · (ข) ถ้าเกิดบ่อย เพิ่ม inline policy ให้ `ModifyRule` เฉพาะ
  listener-rule ของ ALB `ecs-express-gateway-alb-*` ใน `infra/deploy/app.yaml` (ต้องให้มายมิ้นอนุมัติ)

### ข้อ 5 Error handling บน `/call` (28 พ.ย. ค่ำ, Claude Code)
- **บั๊กที่เจอ (สายค้าง):** ถ้าเงียบหรือไมค์ไม่อนุญาต `useSpeech` ไม่แจ้งอะไรออกมา หน้าเลยค้างที่ "กำลังฟัง" ·
  ถ้าเน็ตหลุด server action (`liveTurnAction`/`runDemoAction`) throw ใน browser แล้วไม่มีใคร catch ทำให้ค้างที่ "กำลังคิด" หรือ "กำลังส่งสรุป"
- **แก้:**
  - `useSpeech(onFinal, onFail?)`: แจ้ง code เมื่อพูดจบแล้วไม่มีข้อความ (`/demo` ไม่ได้รับผลกระทบ)
  - `/call`: ไมค์ถูกบล็อก → แผงวิธีเปิดสิทธิ์ + "ลองอีกครั้ง" + ช่องพิมพ์แทน · เงียบ 3 ครั้ง → น้องหลานบอกลาแล้ววางสาย ·
    เน็ตหลุด → แถบ "อินเทอร์เน็ตหลุด กำลังรอสัญญาณ…" แล้วรอสัญญาณ 15–30 วินาที · AI ล้ม 2 ครั้งติดกัน, โดน rate limit หรือออฟไลน์ → แผง "ลองอีกครั้ง" (ไม่วนถามซ้ำไม่จบ) ·
    ทักทายล้ม → ลองใหม่ 1 ครั้ง แล้วขึ้นแผง (ไม่พูดประโยคสำรองแทน เพราะประโยคแรกต้องบอกว่าเป็น AI) · ส่งสรุปล้ม → "ส่งสรุปอีกครั้ง"
  - `/v1/demo/calls` รับ `call_id` (ไม่บังคับ) ส่งซ้ำได้ 409 `already_sent` จึงไม่ส่งการ์ด LINE ซ้ำ
  - ข้อความ error ของ server action เป็นภาษาไทยสุภาพ + "(รหัส N)" · TTS ล่ม = แสดงข้อความแทน (Polly ไม่มีเสียงไทย, จดใน README Decisions)
- **เทส:** backend ruff/mypy/pytest ผ่าน (+1 เทส call_id ซ้ำ) · frontend tsc/eslint/vitest 65/build ผ่าน ·
  Playwright 7/7 ผ่าน (เพิ่ม `tests/e2e/call.spec.ts`: ไมค์ถูกบล็อก→พิมพ์แทน→เน็ตหลุด→ลองใหม่→ส่งสรุปล้ม→ส่งอีกครั้ง, และเงียบ 3 ครั้ง→วางสายเอง)
  รันกับ backend แยกพอร์ต 8010 (fake AI/TTS, ไม่ส่ง LINE จริง) · ติดตั้ง Chromium ของ Playwright ใหม่ (ถูกลบตอนเคลียร์ดิสก์)

## ติดปัญหา
- 28 พ.ย.: **ดิสก์ C: เต็ม** (เหลือ ~150 MB) → `npm ci` ของ `LarnTorHaCloud/agentcore/cdk` ล้ม (ENOSPC) จึง deploy agent ไม่ได้ ·
  ที่กินที่: npm cache ~4.1 GB (`%LOCALAPPDATA%\npm-cache`), TEMP ~0.8 GB, uv cache ~0.7 GB · Kiro ลบแค่ไฟล์ที่ตัวเองสร้าง
- 28 พ.ย.: deploy `b11-307c27d` รอบแรก ECS rollback เองที่ขั้น PRODUCTION_TRAFFIC_SHIFT:
  InfrastructureRole ไม่มีสิทธิ์ `elasticloadbalancing:ModifyRule` บน listener rule (managed policy อนุญาตเมื่อ tag `AmazonECSManaged=true` และ rule มี tag นี้อยู่แล้ว
  → น่าจะเป็นปัญหาชั่วคราวของ IAM/tag) · ระบบกลับไป `larntorha:12` เองไม่มี downtime · ลองซ้ำ 1 ครั้ง ผ่าน · ถ้าเกิดอีกต้องดู policy ของ role นี้ (ต้องถามมายมิ้นก่อนแก้)
- วันนี้ deploy ครบ 3 รอบแล้ว (guardrail, b11 ล้ม, b11 ผ่าน) → งานถัดไปทำโค้ดได้ แต่ deploy พรุ่งนี้
- `~/.aws/config` มี profile ชื่อภาษาไทยที่ encoding เพี้ยน ทำให้ boto3 อ่านไฟล์ไม่ได้ (ConfigParseError) · ตอนนี้ Kiro ใช้สำเนาที่มีแค่ `[default]` ผ่าน `AWS_CONFIG_FILE` ชั่วคราว ยังไม่ได้แก้ไฟล์จริง

## รอมายมิ้น
- ข้อ 3: ผลลองเดโมเคส "เจ็บหน้าอก" บนเว็บจริงหลังเปิด Guardrail (ได้ 1669 ไหม การ์ดแดงเข้าไหม) — ยังไม่ได้รับผล
- ECS `ModifyRule`: เลือก (ก) ไม่แก้ หรือ (ข) เพิ่ม inline policy

## ไอเดีย
- น้องหลานถามเรื่องยาซ้ำทุกรอบถ้ายังไม่ได้คำตอบ → ใน prompt ของ AgentCore ให้ถามซ้ำได้ไม่เกิน 1 ครั้ง แล้วไปเรื่องอื่น

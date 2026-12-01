# PROGRESS — หลานโทรหา (LarnTorHa)

> สถานะล่าสุดของงาน อ่านคู่กับ `CLAUDE.md` §00.3 (ลำดับเฟส) และ §00.12 (สถานะจริงเทียบเฟส)
> 28 พ.ย. 2026 กลางวัน Kiro ทำงานแทน · ตั้งแต่ 28 พ.ย. ค่ำ Claude Code กลับมาทำคนเดียว (กฎเดิมใน `.kiro/steering/working-rules.md`)
> ระบบจริง: ECS service `larntorha` (stack `larntorha-app`) · deploy: git archive → S3 `source/larntorha.zip` → CodeBuild `larntorha-images` (TAG) → update stack เปลี่ยน `ImageTag`

## Deploy ล่าสุด
| วันที่ | ImageTag | task def | ทำอะไร |
|---|---|---|---|
| 30 พ.ย. | `b19-2618b87` | `larntorha:22` | เปิด Inline Audio Tags เฉพาะ `/demo` → พูดเองด้วยเสียง: `[warmly]` กับคำทักทายมาตรฐาน, `[gently]`/`[cheerfully]` เมื่อเข้ากับประโยคเท่านั้น · ข้อความฉุกเฉินและ `/call`/`/family/call` ไม่ใส่แท็ก · ตรวจเว็บจริงว่าล็อกอินด้วยบัญชีสมมติ รับสายและเล่นเสียงเปิดพร้อมคำแนะนำตัวว่าเป็น AI; เสียงเปิดเดโมและเสียงเดิมไม่ใช้ไฟล์เดียวกัน · AgentCore DEFAULT v15 เดิม · rollback `ImageTag=b18-c90b71e-web` |
| 30 พ.ย. | `b18-c90b71e-web` | `larntorha:21` | เอาเสียงพูดคั่นระหว่างรอออกจาก `/call`, `/family/call`, `/demo`; คงคำแนะนำตัวว่าเป็น AI และคำถามสำรองเวลาเปิดสายค้าง · `/call/voice-preview` หลังล็อกอินไว้ฟังเสียง A/B สมมติ 3 คู่ ยังไม่ใส่แท็กในสาย · local unit 79/79, Chrome E2E 4/4; ECS healthy, ตรวจเสียงบนเว็บครบ 6 ไฟล์ · backend digest เดิมและ AgentCore DEFAULT v15 เดิม · rollback: `ImageTag=b17-ef45567` |
| 29 พ.ย. ค่ำ | `b17-ef45567` | `larntorha:20` | รอบ 4/5 ของวัน: E1 ประโยคแรกภายใน 1 วิหลังกดรับ (อุ่นเครื่องตอนเสียงเรียกเข้า, คำทักทาย 2 ท่อน, คำคั่น 1.5 วิ, `answer_ms` ในหน้าผลทดสอบ) · agent deploy ก่อน (action `warm`, คำกำกับท่อนสอง) · template ไม่เปลี่ยน · ตรวจแล้ว: `/login` 200, `/demo` `/call` 307, `/family/call` 200, `/family/call/warm` ไม่มี session 401, log ไม่มี error · rollback = `ImageTag=b16-86e9baa` |
| 29 พ.ย. | `b16-86e9baa` | `larntorha:19` | รอบ 3/5 ของวัน: D2 ภาษาอังกฤษ (959 คำ), D3 consent ผู้ทดสอบ, D4 สายน้องหลานใน LINE (`/family/call`, template เพิ่ม `LIFF_ID` ให้ backend) · agent deploy ก่อน (health_tips, ตั้งค่าน้องหลาน, เรื่องที่ลูกหลานฝาก) · ตรวจแล้ว: `/login` 200, `/demo` `/call` 307, `/family/call` 200, webhook ไม่มี signature 401, log ไม่มี error · rollback = `ImageTag=b15-cebf851` + template ก่อนหน้า |
| 29 พ.ย. | `b15-cebf851` | `larntorha:18` | รอบ 2/5 ของวัน: D1 การ์ดแดงระหว่างสาย + EventBridge 5 นาที (`EscalationLambdaArn`/`EscalationRoleArn`) |
| 28 พ.ย. | `b10-e748075` | `larntorha:11` | Request limit (ข้อ 1) |
| 28 พ.ย. | `b10-e748075` (เดิม) | `larntorha:12` | เปิด Guardrail v2 (ข้อ 3) — เปลี่ยนแค่ `GuardrailId`/`GuardrailVersion` |
| 28 พ.ย. | `b11-307c27d` | `larntorha:14` | ข้อ 4: prompt ห้ามชื่อยา/ห้ามเดา + `/call` แบบ stream (รอบแรก rollback เอง ดู "ติดปัญหา") |
| 29 พ.ย. | `b14-d63a426` | `larntorha:17` | รอบ 1/5 ของวัน: B1 ความจำ (`ElderMemoryId` + IAM), B2 ไอเดีย 8 ข้อ · agent deploy ก่อน · rollback = `ImageTag=b13-5a194e6` + `ElderMemoryId` ว่าง |
| 28 พ.ย. ค่ำ | `b13-5a194e6` | `larntorha:16` | รอบ 5/5 ของวัน: `ENV=production` (template เปลี่ยน), A8 หน้าผลทดสอบ + CSV, รีเซ็ตเฉพาะเดโม, การ์ดหน้าแรกไม่ใช้ GitHub · rollback = `ImageTag=b12-cd9cf02` + template ก่อนหน้า (`ENV: development`) |
| 28 พ.ย. ค่ำ | `b12-cd9cf02` | `larntorha:15` | A6 รวม: error handling, แก้อ่าน stream, A1 เพื่อนคุย/ยา, A2 ตัวนับต้นทุน, A3 TTS cache (`TtsCacheBucket`), A5 log ราย request · agent บน AgentCore deploy ก่อน (caching + guide + usage) · rollback = `ImageTag=b11-307c27d` + `TtsCacheBucket` ว่าง |

## สถานะเฟส (§00.3)
- **เฟส 0: ✅ ปิดแล้ว (29 พ.ย.)** Secrets Manager, webhook บน ECS, รูปไม่ใช้ GitHub, CloudWatch alarm 4 ตัว, `ENV=production` · อีเมล alarm + budget alert: **ข้ามโดยมายมิ้นตัดสินใจ** (template `infra/deploy/alarms.yaml` รองรับไว้ ไม่ได้ deploy)

## ยอดใช้จ่ายสะสม (ก่อนหักเครดิต, Cost Explorer) — รายงานทุกครั้งที่สรุปงาน
| วันที่ดู | พ.ย. สะสม | หมายเหตุ |
|---|---|---|
| 29 พ.ย. ค่ำ | $48.26 | ก่อนเปิด keep-warm ช่วงแข่ง · คาดถึง 9 ธ.ค. เพิ่ม ~$115–195 (`docs/COST.md`) |
| 30 พ.ย. 16:40 | $48.26 | Cost Explorer ยังไม่มีตัวเลขของ 30 พ.ย. (ล่าช้าหลายชั่วโมง) ค่า keep-warm วันนี้จะเห็นรอบหน้า |

## งานรอบ M2–M3 รอบแรก (สั่งโดยมายมิ้น 28 พ.ย.)
| ข้อ | งาน | สถานะ |
|---|---|---|
| 1 | Request limit | ✅ deploy `b10-e748075` |
| 2 | สแกน key ในหน้าเว็บ | ✅ ไม่พบ key |
| 3 | Bedrock Guardrail v2 | ✅ task `larntorha:12` (Kiro) |
| 4 | AgentCore streaming + prompt fix | ✅ agent deploy แล้ว · แก้ backend อ่าน stream (`4903730`) **รอ deploy เว็บ (A6)** |
| 5–9 | ย้ายไปเป็น A2–A5 ด้านล่าง (error handling เสร็จแล้ว `afd1831` รอ deploy) | — |

## งานรอบ 2: โหมดทำงานยาว (สั่งโดยมายมิ้น 28 พ.ย. ค่ำ) — ลำดับห้ามข้าม
| ข้อ | งาน | สถานะ |
|---|---|---|
| A1 | ถามยาซ้ำ → ยา 1 ครั้ง + นุ่ม ๆ อีก 1 ครั้งใกล้จบ, เช็กสุขภาพเดิม ≤ 2 ครั้ง, เพื่อนคุย, ไม่ตอบ = "ไม่ได้ยืนยันเรื่องยา" + eval | ✅ โค้ด + eval ผ่าน · รอ deploy (A6) |
| A2 | Cost per user + `docs/COST.md` | ✅ **142 บาท/ผู้ใช้/เดือน** (4.72 บาท/สาย, แก้ราคา ElevenLabs 29 พ.ย.) · ตัวนับต่อสาย deploy แล้ว |
| A3 | S3 TTS cache (`tts/`, 30 วัน) | ✅ bucket สร้างแล้ว (stack `larntorha-tts-cache`) · ผูกตอน deploy (A6) |
| A4 | Rich menu "ข้อมูลผู้สูงอายุ" → LIFF + auto-link `gdn_samlee` | ✅ มีอยู่แล้ว ตรวจบนของจริง (ไม่ต้องแก้) |
| A5 | CloudWatch log ราย request ของ Next.js | ✅ `frontend/request-log.cjs` · รอ deploy (A6) |
| A6 | Deploy รวม + วัด latency | ✅ `b12-cd9cf02` / `larntorha:15` · ประโยคแรก 0.8 วิ ครบรอบ 1.4–2.0 วิ (runtime ที่ deploy) · **วัดผ่านหน้าเว็บจริงต้องล็อกอิน → รอมายมิ้น** |
| A7 | `docs/M2-CHECKLIST.md` | ✅ 10 ข้อ: ✅ 7 · ⏳ 3 (ลองบนเว็บจริง, mentor, ทดสอบผู้ใช้ 3 คน) · หน้าแรกเลิกดึงรูปจาก GitHub |
| A8 | เครื่องมือวันทดสอบผู้ใช้จริง (บัญชีผู้ทดสอบ, หน้าสรุปผลทดสอบ, CSV) | ✅ deploy `larntorha:16` · บัญชีผู้ทดสอบ 5 บัญชีสร้างแล้ว (รหัสใน Secrets Manager `larntorha/testers`) |
| B1 | ความจำรายคน (AgentCore Memory long-term §00.10) | ✅ deploy `larntorha:17` · ต้องลองสาย 1 → สาย 2 บนเว็บจริง (เกณฑ์ §00.7) |
| B2 | ไอเดียต่างประเทศ 8 ข้อ (§00.7 เฟส 3) | ✅ 8/8 deploy `larntorha:17` |
| B3 | mascot + เพื่อนคุย + ตอบสุขภาพจากแหล่งทางการ | ⏳ ความรู้ 20 เรื่อง (ทางเลือก §00.7 เมื่อ KB ไม่ทัน) + เครื่องมือ `health_tips` · eval สุขภาพ 9/10 ยา 5/5 · **ข้อความต้องให้ทีมตรวจกับเอกสารกรมอนามัย/กรมการแพทย์** · รอ deploy agent |
| B4 | พูดแทรกอัตโนมัติด้วย VAD | ⏳ โค้ด + เทส · รอ deploy · ต้องลองบนมือถือจริง (เสียงสะท้อนจากลำโพง) |
| B5 | ภาษาถิ่น 4 ภาค: โครงคลังคำ + ตัวโหลด + eval + ภาคละ 10 คำ | ✅ โค้ด + eval 44/44 · รอไฟล์คลังคำจากกาย (2 ธ.ค.) · รอ deploy |
| B6 | โทรเข้ามือถือจริง | ⏸ ต้องถามก่อนซื้อเบอร์/เปิดบริการ (ดู "รอมายมิ้น") · ระหว่างรอทำ C ก่อน |
| C | README + Mermaid, MVP-PACK, DEMO-SCRIPT, ตรวจความปลอดภัยรอบสุดท้าย | ✅ `README.md`, `docs/MVP-PACK.md`, `docs/DEMO-SCRIPT.md`, `docs/SECURITY-REVIEW.md` · ช่อง [ทีมเติม] ใน MVP pack รอผลวันทดสอบ |
| D1 | การ์ดแดงระหว่างสาย + รอรับทราบ 5 นาที → รพ.สต. (เฟส 2) | ✅ deploy แล้ว (`b15`) · stack `larntorha-escalation` สร้างแล้ว (Lambda ทดสอบกับตารางจริงผ่าน) |
| D2 | สลับภาษาอังกฤษทั้งเว็บ (เฟส 4) | ✅ deploy แล้ว (`b16`) · ควรให้ทีมไล่ตรวจคำแปลใน `frontend/src/i18n/en.json` |
| D3 | consent ผู้ทดสอบ + ลบข้อมูลคำสั่งเดียว (เฟส 5) | ✅ deploy แล้ว (`b16`) |
| D4 | `/call` ใน LIFF สำหรับผู้สูงอายุ (เฟส 1) | ✅ deploy แล้ว (`b16`) · ต้องทดสอบบนมือถือจริงใน LINE |

## F1 ผลทดสอบมือถือจริงใน LINE + แก้ก่อนวันทดสอบ 1 ธ.ค. (สั่งโดยมายมิ้น 30 พ.ย., Kiro)
- **เกณฑ์เฟส 1 ✅ ปิด (30 พ.ย. ~14:25–14:30, ยายสมศรี, มือถือรุ่น: _รอมายมิ้นระบุ iPhone/Android_):** ไมค์ใน LINE ใช้ได้ · คุยต่อเนื่องครบ 5 นาที · การ์ดสรุปเข้า LINE
- **วัดจากสายนี้** (DynamoDB metrics + log ECS + บทสนทนาจาก AgentCore Memory, ผู้สูงอายุสมมติ): กดรับจนได้ยินเสียง **0.29 วิ** · 9 รอบคุย · ประโยคแรก avg **2.2 วิ** max 5.3 วิ · ครบรอบ avg 2.9 วิ · TTS ประโยคแรก 0.2–0.5 วิ แต่ประโยคยาว 172 ตัวอักษรใช้ 1.3 วิ (ช่องว่างกลางคำตอบ) · ไม่ได้ยินเสียง 2 ครั้ง · พูดแทรก 1 ครั้ง
  - ช้าสุด = **รอโมเดลเขียนประโยคแรก** (avg 2.2 วิ; รอบลา 5.3 วิ เพราะเรียกเครื่องมือบันทึกสรุปก่อนพูดลา) > รอ VAD ตัดประโยค (0.8–2.0 วิ) > TTS
- **ฟังผิด:** Transcribe ถอดผิดแบบคำเพี้ยน/เสียงซ้ำ ("กินยง", "หรอกรัช", "มียายดกดกดกด…", "คือซื้อเครื่องบอกอีสานละๆ") และ VAD ตัดเร็วที่ 0.8 วิเมื่อ Transcribe ปิดประโยคแล้ว · น้องหลานตอบเหมือนเข้าใจ และประโยคสุดท้ายที่ฟังไม่ออก**ลาวางสายเลย**
- **หลายเรื่องรวมกัน:** สาเหตุคือ **(ค)** prompt agent อนุญาต "ไม่เกินสามประโยค" + ให้ใช้ "ขอบคุณที่เล่าให้ผมฟัง" → "ขอบคุณ+ชม+เปลี่ยนเรื่องไปยา" ในคำตอบเดียว · บวกตัวนับยาไม่รู้ว่ายายตอบแล้ว ("ยายไม่มียาให้กิน") จึงถามยาซ้ำ · (ก) ไม่ใช่ (1 รอบ = 1 ประโยคของยาย) · (ข) ไม่เกินในสายนี้ (ผักบุ้ง, ละคร = 2) แต่โปรไฟล์ส่ง "เรื่องที่เคยคุย" เพิ่มอีกหลายเรื่องได้
- **แก้ (โค้ด + agent deploy แล้ว 30 พ.ย. 16:29, เว็บยังไม่ deploy ดู "ติดปัญหา"):**
  - คำตอบ 1–2 ประโยค ถาม 1 เรื่อง (prompt agent + Converse สำรอง) และ**ตัดในโค้ด**หลังคำถามแรก (ยกเว้นหลังคำเร่งด่วน) · ประโยคยาว > 70 ตัวอักษรแบ่งที่ช่องว่างให้ TTS เร็วขึ้น · พูดคำลาก่อนแล้วจึงบันทึกสรุป
  - ยายตอบเรื่องยาแล้ว (แบบใดก็ได้) → ห้ามพูด/ถามเรื่องยาอีก (ทั้ง `guide.py` และ `call_guide.py`)
  - เรื่องเก่าที่ส่งให้ agent ≤ 2 รวมกัน (เรื่องที่จำได้ก่อน แล้วเติมด้วยหัวข้อสายก่อน)
  - ฟังไม่ชัด (ความมั่นใจของ Transcribe < 0.55 หรือเสียงซ้ำแบบ "ดกดกดก") → agent ได้ `[ระบบ]` ให้**ถามทวนสั้น ๆ** ห้ามตอบเหมือนเข้าใจ ห้ามลา · หน้าเว็บส่งค่าความมั่นใจต่อคำ (Transcribe ภาษาไทยส่งให้จริง วัดได้ 0.12–0.95)
  - VAD: รอเงียบ 2.2 วิ (เดิม 2.0) · ตัดเร็ว 1.2 วิ (เดิม 0.8) **เฉพาะเมื่อลงท้ายด้วยคำปิดประโยค** (จ้ะ ค่ะ ครับ นะ เด้อ บ่ …)
  - Custom vocabulary `larntorha-th` (61 คำ, `backend/scripts/transcribe_vocab.py`, `app/data/transcribe_vocab_th.txt`) READY · ผูกด้วย stack parameter `TranscribeVocabulary` · **ทดสอบ A/B ด้วยเสียงสังเคราะห์ 6 ประโยค: ผลเหมือนกันทุกประโยค** (เสียงสังเคราะห์ชัดอยู่แล้ว ต้องดูจากสายจริง) · เจอบั๊กระหว่างทำ: Transcribe เขียน "ำ" เป็น ํ+า → คำอันตราย "ทำร้ายตัวเอง" **จับไม่ได้** → แก้ให้รวมเป็น "ำ" ทั้งหน้าเว็บและ backend (`TranscriptTurn`) + เทส
  - ช่วงเงียบแบบหลาน: คำรับตามเรื่องที่ยายพูด ("อ๋อ ไปตลาดเหรอครับ" 12 หัวข้อ จับคำ ไม่เรียกโมเดล ไม่รับถ้ามีคำปฏิเสธหรือคำบอกอาการ) หรือคำคั่นตามอารมณ์ 11 แบบ (ทั่วไป/เรื่องดี/ไม่สบาย) ที่ 1.5 วิ ครั้งเดียวต่อรอบ ไม่ซ้ำติดกัน · **ไม่ใช้ Claude Haiku** (กฎทีมใช้ได้แค่ `anthropic.claude-sonnet-5`; Sonnet ช้ากว่า 0.8 วิ) · ยายเงียบ 7 วิ → ชวนต่อ (4 แบบ ใช้คำเรียกที่ลูกหลานตั้ง ไม่ซ้ำในสาย) → อีก 7 วิ "ยังได้ยินผมอยู่ไหมครับ" → ครั้งที่ 3 ลาอบอุ่นแล้ววางสาย · หน้า test-report + CSV มี "คำคั่น / คำรับตามเรื่อง / ชวนต่อเมื่อเงียบ"
- **เทส:** backend pytest ทั้งชุดผ่าน (+`test_turn_shape.py` 9, guide 2) · frontend tsc/eslint/vitest 84/84 · Playwright 10/10 (เพิ่มเทสยายเงียบ) · agent eval (Bedrock จริง) `eval_turns.py` ใหม่: หลายเรื่อง 4/4, ถามทวน 2/2, ไม่ถามยาซ้ำ 1/1 · `eval_health.py` สุขภาพ 10/10 (เดิม 9/10) ปฏิเสธยา 5/5

## E1 ประโยคแรกภายใน 1 วินาทีหลังกดรับ (สั่งโดยมายมิ้น 29 พ.ย., Kiro) — deploy `larntorha:20`
- **วัดก่อนแก้:** หน้า `/dashboard/test-report` ยังไม่มีตัวเลข latency เลย: สายใน DynamoDB มี metrics แค่ 2 สาย (เดโม `/demo` ไม่ส่งค่าที่วัดได้) และไม่มีใครวัดเวลาทักทาย → วัดจากของจริงแทน (runtime ที่ deploy เรียกจากเครื่องในไทย + CloudWatch ของเว็บ 2 วัน)
- **สาเหตุที่เงียบ:** (1) `/family/call` ไม่ได้เตรียมอะไรไว้เลย กดรับแล้วจึงเริ่มขอคำทักทาย · (2) คำทักทายไม่ stream (ต้องรอทั้งก้อนเพื่อเช็กว่าบอกว่าเป็น AI) · (3) session ของผู้สูงอายุว่างเกิน 15 นาทีก็ cold start ใหม่ · (4) ต่อด้วย TTS ของประโยคใหม่ทุกครั้ง
- **แก้:**
  - ระหว่างเสียงเรียกเข้า (`/call`, `/demo` ตอนกดให้โทรมา · `/family/call` ตั้งแต่เปิดหน้า): `POST …/warm` → ping session AgentCore ของผู้สูงอายุคนนั้น (`{"action":"warm"}` ไม่เรียกโมเดล ไม่สร้างสาย) + ดึงความจำเก็บ cache ของสาย + คืน "ท่อนแรก"
  - คำทักทาย 2 ท่อน: ท่อนแรกตายตัว `สวัสดีครับ ผม{ชื่อที่ลูกหลานตั้ง} ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ` (เสียงอยู่ใน S3 TTS cache ดึงไว้ตอนเรียกเข้า) · ท่อนสองใช้ความจำ stream ไว้ตั้งแต่ตอนเรียกเข้า (agent ได้คำกำกับ "แนะนำตัวแล้ว ห้ามแนะนำตัวซ้ำ") · กดรับ → เล่นท่อนแรกทันที แล้วต่อท่อนสอง · ท่อนแรกไม่ถูกตัด และถ้าท่อนสองล้มใช้ "วันนี้เป็นยังไงบ้างครับ"
  - คำคั่น 3 แบบ (สุ่ม ไม่ซ้ำติดกัน, เสียงอยู่ใน cache) เริ่มที่ 1.5 วิ (เดิม 3 วิ) ทั้งระหว่างคุยและตอนรอท่อนสอง
  - หน้าผลทดสอบ + CSV: "กดรับจนได้ยินเสียง" (`answer_ms` = กดรับ → เสียงแรกเริ่มเล่น หรือข้อความแรกขึ้นจอถ้าไม่มีเสียง)
- **ผลวัด:**
  | | ก่อน | หลัง |
  |---|---|---|
  | กดรับจนได้ยินเสียง `/family/call` | ~5–6.5 วิ (ทักทาย cold 3.7–4.7 + TTS 0.7–1.4 + เครือข่าย) | ท่อนแรกเตรียมไว้แล้ว เล่นทันที · e2e ในเครื่อง < 1 วิ (เทสใหม่ใน `call.spec.ts`) · **ของจริงรอดูใน test-report หลังมีสายจริง** |
  | กดรับจนได้ยินเสียง `/call` `/demo` (กดรับเร็ว) | ทักทายทั้งก้อน warm 2.5 วิ / cold 3.7–4.7 วิ + TTS | เหมือนด้านบน |
  | ท่อนสองของคำทักทาย (ชิ้นแรก) | — | session ที่ ping แล้ว 0.9–3.0 วิ · cold 2.5–5.1 วิ (ซ้อนกับเวลาเรียกเข้าและเวลาเล่นท่อนแรก ~4 วิ) |
  | ping `warm` | — | session ใหม่ 1.5–1.8 วิ · session อุ่นแล้ว 0.12–0.18 วิ |
  | ระหว่างคุย ประโยคแรก / ครบรอบ | 0.77–0.86 / 1.4–2.0 วิ (A6) | ไม่เปลี่ยน (เกิน 1.5 วิ มีคำคั่น) |
  | TTS ประโยคใหม่ (CloudWatch `/call/tts`) | p50 1.6 วิ · p90 2.9 วิ | ท่อนแรกและคำคั่นมาจาก cache |
- **EventBridge ping ทุก 5 นาที 07:00–21:00:** stack `larntorha-agent-warm` (`infra/deploy/agent-warm.yaml`: Scheduler → Lambda อ่านแค่ PK/SK → ping session ของผู้สูงอายุ ≤ `MaxSessions`) · ทดสอบแล้ว 29/29 session (cold สูงสุด 3.8 วิ, รอบสองสูงสุด 0.46 วิ) ·
  **ค่าที่วัดจริงจาก CloudWatch: ~1.8 GB ต่อ session ที่ว่าง → ~$8–14/วัน ที่ 29 session เกินเกณฑ์ $5/วัน จึงปิด schedule แล้ว (`Enabled=DISABLED`, stack ยังอยู่ ไม่มีค่าใช้จ่าย) รอมายมิ้นตัดสินใจ** ดู `docs/COST.md`
  - **29 พ.ย. ค่ำ มายมิ้นเปลี่ยนการตัดสินใจ:** เปิดตลอดช่วงแข่ง (เครดิตฟรี) → `Enabled=ENABLED`, ปิดเองที่ `EndDate` 9 ธ.ค. 23:59 (Scheduler `EndDate`), ข้ามผู้สูงอายุที่ไม่มี consent ข้อ 1 และบัญชีผู้ทดสอบที่ถอน consent (ระบบยังไม่มีสถานะ "ปิดการใช้งาน" ของผู้สูงอายุ จึงใช้ 2 ข้อนี้), พารามิเตอร์ `OnlyElders` สำหรับลดเหลือเดโม · ทดสอบเรียก Lambda: eligible 29, warmed 29 · เช็กกฎข้ามด้วยข้อมูลปลอม (ไม่มี consent, ถอน consent, OnlyElders) ผ่าน · IAM: Scan ได้เฉพาะ PK/SK/data แบบ projection (โค้ดอ่านแค่ consent, osm_id, withdrawn_at)
- **เทส:** backend pytest ทั้งชุดผ่าน (+warm 4, ท่อนสอง stream, Converse fallback, elder warm, `answer_ms`) · frontend tsc/eslint/vitest 78 ผ่าน · Playwright `call.spec` + `family-call.spec` + `app.spec` 10/10 (backend ปลอมพอร์ต 8010)
- **ยังไม่ได้ทำ:** การวิเคราะห์หลังวางสาย 9.1 วิ (ไม่ด่วน การ์ดแดงส่งระหว่างสายแล้ว) → จดใน "ไอเดีย"

## งานที่อนุมัติแล้ว (สร้าง/แก้ resource AWS ได้โดยไม่ต้องถามซ้ำ)
- **ข้อ 3 Guardrail** (มายมิ้นอนุมัติ 28 พ.ย.):
  สร้าง guardrail `larntorha-call-analysis` จาก `infra/guardrail.json` + version 1 · ตรวจเฉพาะ output (§5A.7) ·
  IAM `bedrock:ApplyGuardrail` ให้ ECS task (template มีอยู่แล้วแบบมีเงื่อนไข `HasGuardrail`) ·
  update stack ใส่ `GuardrailId`/`GuardrailVersion` ·
  รัน eval 24 ชุดก่อนและหลังเปิด: recall 🔴 ต้อง 100% และเคสฉุกเฉินต้องไม่ถูกบล็อก — ถ้าไม่ผ่านห้าม deploy แล้วกลับมาแจ้ง
- **ข้อ 7 S3 TTS cache** (prefix `tts/`, lifecycle 30 วัน)
- **กฎ deploy ใหม่ (28 พ.ย. ค่ำ):** วันละไม่เกิน 5 รอบ รวมงานหลายชิ้นต่อรอบ (แก้ใน `.kiro/steering/working-rules.md` แล้ว)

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

### D4 สายน้องหลานใน LINE สำหรับผู้สูงอายุ (29 พ.ย., Claude Code) — §00.1 "ข้อความ LINE น้องหลานโทรมา → หน้าสายเรียกเข้าใน LIFF"
- **เชื่อม LINE ของผู้สูงอายุ:** อสม. กด "สร้างรหัสเชื่อม LINE ของผู้สูงอายุ" ในหน้า `/dashboard/elders/[id]` → รหัส `LTE-123456` (ใช้ครั้งเดียว 7 วัน) → พิมพ์รหัสในแชต OA บนมือถือของผู้สูงอายุ → webhook ผูก LINE นั้นกับผู้สูงอายุ (`ELDER#id/LINE` + lookup `ELDERLINE`/`ELDERCODE`)
- **ให้น้องหลานโทร:** ปุ่ม "ให้น้องหลานโทรผ่าน LINE" → push การ์ด "📞 น้องหลานโทรมา" ปุ่ม "รับสาย" ไป `https://liff.line.me/<LIFF_ID>/call` (LIFF เดิมของ `/family` จึงเปิด `/family/call`) · ปุ่มจะแสดงเมื่อ backend ตั้ง `LIFF_ID` แล้ว (เพิ่มใน `app.yaml` ให้ container backend)
- **หน้า `/family/call`:** LIFF ล็อกอิน → `POST /v1/elder/login` ตรวจ ID token กับ LINE + ต้องเป็น LINE ที่ผูกไว้ + consent ข้อ (1) → session `role=elder` 2 ชม. (cookie `ltr_elder` เฉพาะ path `/family/call`, ใช้กับ อสม./ลูกหลานไม่ได้ และกลับกัน) → หน้าสายเดียวกับ `/call` (`CallScreen mode="elder"`): ปุ่ม รับสาย/ไม่รับ ตัวใหญ่, ป้าย "น้องหลานเป็น AI", ไม่มีตัวเลือกผู้สูงอายุ/ลิงก์ Dashboard/ป้ายข้อมูลสมมติ, วางสายแล้ว "ขอบคุณ… พรุ่งนี้จะโทรมาใหม่"
- backend `/v1/elder/*` (login, me, stt/session, live/turn, live/turn/stream, tts, calls) ใช้ฟังก์ชันเดียวกับ `/v1/demo/*` ทุกขั้น (การ์ดแดงระหว่างสาย, ความจำ, ตัวนับต้นทุน, สรุปเข้า pipeline เดิม) โดยเอา elder จาก session เท่านั้น · rate limit ต่อผู้สูงอายุ · เปิดได้แม้ `DEMO_MODE=false`
- เทส: `backend/tests/test_elder_call.py` (ผูก LINE, ใช้รหัสซ้ำไม่ได้, ส่งข้อความโทร, ล็อกอิน, คุย, วางสาย, ส่งซ้ำได้ 409, session แยกบทบาท, ไม่มี consent ใช้ไม่ได้, อสม. คนอื่นทำไม่ได้, memory + moto) · e2e `frontend/tests/e2e/family-call.spec.ts` (ต้องตั้ง `E2E_SESSION_SECRET`) · e2e ทั้งชุด 11/11 ผ่าน
- **ยังต้องทำ:** ทดสอบใน LINE บนมือถือจริง (ไมค์ใน LIFF browser ของ LINE: iOS ต้องเป็น LINE เวอร์ชันใหม่ ถ้าไมค์ใช้ไม่ได้ มีช่องพิมพ์แทนและแนะนำให้เปิดด้วยเบราว์เซอร์) · ตั้งเวลาโทรอัตโนมัติด้วย EventBridge ตาม `call_time` (ตอนนี้ อสม. กดส่งเอง)

### D3 consent ผู้ทดสอบ + ลบข้อมูลคำสั่งเดียว (29 พ.ย., Claude Code)
- หน้า `/dashboard/consent` (PDPA ของผู้ทดสอบ: ข้อมูลสมมติเท่านั้น, เสียงถูกแปลงเป็นข้อความไม่เก็บไฟล์, เก็บสรุป + ตัวเลขการใช้งาน, ประมวลผลที่ AWS สิงคโปร์ + ElevenLabs, ถอนได้) · บัญชีผู้ทดสอบ (`09900000NN`) ที่ยังไม่ยินยอมเห็นแถบเตือนบน Dashboard ·
  backend `GET/POST/DELETE /v1/osm/tester-consent` เก็บ `OSM#…/TESTERCONSENT` (ฉบับ `2026-11-29`)
- `backend/scripts/delete_tester.py --table <ตาราง> --phone 09900000NN [--memory-id <ElderMemory>] --yes` (หรือ `--all-testers`): ลบบัญชี, consent, ผู้สูงอายุสมมติและทุก item ใต้นั้น, lookup, ตัวนับต้นทุน, ความจำใน AgentCore Memory และรหัสผ่านใน Secrets Manager ·
  ค่าเริ่มต้นเป็นโหมดแสดงรายการ (ต้องใส่ `--yes`) · ลบได้เฉพาะบัญชีที่ขึ้นต้นด้วย `09900000` · ทดสอบ dry run กับระบบจริงแล้ว (5 บัญชี × 2 ผู้สูงอายุ) ยังไม่ได้ลบจริง
- เทส `tests/test_tester_tools.py` (ให้/ถอน consent, ลบแค่ผู้ทดสอบคนนั้น ไม่กระทบคนอื่นและเดโม, moto DynamoDB + Secrets Manager)

### D2 ภาษาอังกฤษทั้งเว็บ (29 พ.ย., Claude Code)
- `frontend/scripts/i18n_build.py`: ดึงข้อความไทยทุกข้อความจากโค้ดหน้าเว็บ (917 ข้อความ, ~28k ตัวอักษร) → แปลครั้งเดียวด้วย **Amazon Translate** (~$0.42) → `src/i18n/en.json` ·
  คำเฉพาะกำหนดก่อนแปล (อสม. = VHV, น้องหลาน = Nong Larn, รพ.สต., สาย = call, ชื่อผู้สูงอายุสมมติ) + คำแปลกำหนดเองสำหรับปุ่ม/เมนู (`OVERRIDES`) · รันซ้ำได้ เก็บของเดิมไว้ (แก้มือได้)
- เบราว์เซอร์ (`components/i18n/AutoTranslate.tsx`): เมื่อ cookie `lang=en` แทนข้อความบนหน้า + placeholder/aria-label/title/alt รวมข้อความที่เกิดทีหลัง ·
  **แทนเฉพาะเมื่อแปลได้ครบทั้งข้อความ** ข้อความที่ AI สร้าง (สรุป คำพูดน้องหลาน) จึงคงเป็นไทยไม่เพี้ยน · ปุ่ม TH/EN มุมล่างซ้ายทุกหน้า · `<html lang>` ตามภาษา
- เทส vitest 4 ข้อ + e2e สลับไปกลับ · **ข้อจำกัด:** เนื้อหาที่ AI สร้างและการ์ด LINE ยังเป็นไทย · คำแปลจากเครื่องยังมีที่แปลก ต้องให้ทีมไล่ตรวจ

### D1 การ์ดแดงระหว่างสาย (29 พ.ย., Claude Code) — เกณฑ์ §00.7 เฟส 2 "พูดเจ็บหน้าอกกลางสาย แล้วการ์ดแดงถึง LINE ลูกหลานก่อนวางสาย"
- `backend/app/services/alerts.py`: ทุกรอบคุย backend ตรวจประโยคล่าสุดของผู้สูงอายุด้วยกฎ (`red_flags`) **ก่อน** ให้ AI ตอบ · เจอแดงครั้งแรกของสาย → `UrgentAlert` (put-if-absent ตาม `call_id`) → ส่งการ์ดแดงให้ลูกหลาน (consent 2) และ อสม. (consent 3) ทันที ·
  การ์ดใช้ข้อความกลาง ไม่มีคำพูดของผู้สูงอายุ (เรื่องทำร้ายตัวเองใช้ข้อความกลางแบบ 1323) · มีปุ่ม "รับทราบ", โทร 1669, โทรหาผู้สูงอายุ · คำปฏิเสธ ("ไม่ได้เจ็บหน้าอก") ไม่ส่ง
- **5 นาที:** backend สร้าง EventBridge Scheduler แบบครั้งเดียว (group `larntorha`, ลบตัวเองหลังทำงาน) → Lambda (`infra/deploy/escalation.yaml`) ตั้ง `escalated_at` ถ้ายังไม่มีใครรับทราบ ·
  Dashboard มีแถบ "การ์ดแดงระหว่างสาย" สถานะ รอรับทราบ / รับทราบแล้ว / **ไม่มีผู้รับทราบใน 5 นาที — ส่งต่อ รพ.สต.** · ถ้าสร้าง schedule ไม่ได้ Dashboard คิดจากเวลาเอง
- ปุ่ม "รับทราบ" ใช้ได้ทั้งการ์ดระหว่างสาย (ยังไม่มีบันทึกสาย) และการ์ดหลังวางสาย · คนแปลกหน้ากดไม่ได้
- IAM: ECS task สร้าง schedule ได้เฉพาะใน group `larntorha` และส่งได้แค่ role ของ scheduler · Lambda แก้ได้เฉพาะ item `ELDER#…` ของตารางแอป
- **เทส:** `tests/test_alerts.py` 4 เทส × 2 driver (ส่งก่อนวางสาย ครั้งเดียวต่อสาย, ไม่มีคำพูดผู้สูงอายุ/คำต้องห้าม, รับทราบ/ส่งต่อ, คนแปลกหน้า, คำปฏิเสธ) · Lambda ทดสอบกับตารางจริง 4 กรณี (ยังไม่รับทราบ → ส่งต่อ, รับทราบแล้ว → ไม่ส่งต่อ, ไม่มี alert, input ผิด) แล้วลบข้อมูลทดสอบ
- ข้อจำกัด: การ์ดหลังวางสายยังส่งตามปกติ (ลูกหลานจะได้การ์ดแดง 2 ใบ: ระหว่างสาย + สรุปหลังวางสาย)

### B5 ภาษาถิ่น 4 ภาค (29 พ.ย., Claude Code)
- คลังคำ `backend/app/data/dialects/{central,isan,northern,southern}.json`: คำ · ความหมายภาษากลาง · ป้ายกฎ · ระดับ (red/yellow) · ประโยคตัวอย่าง · (บางคำ) ประโยคปฏิเสธ · `reviewed: false`
- ตัวโหลดใน `red_flags.py` (`load_dialects`) รวมเข้า `RED_TERMS`/`YELLOW_TERMS` ตอนเริ่มระบบ · ไฟล์เสีย/ป้ายที่ไม่มี/คำว่าง = ข้าม (ไม่มีทางลบกฎเดิม) · คำใหม่ 9 คำ เช่น อีสาน "เว้าบ่ชัด", เหนือ "อู้บ่จัด", ใต้ "แหลงไม่ชัด" (= พูดไม่ชัด)
- eval `scripts/eval_dialects.py --write` → `docs/dialect-eval.md`: **44/44 ผ่าน** (ทุกประโยคตัวอย่างถูกจับที่ระดับของคำ, รูปปฏิเสธไม่เป็นแดง) + pytest
- **รอ:** ไฟล์คลังคำ 50–100 คำจากกาย (2 ธ.ค.) → วางในรูปแบบเดียวกัน แล้วรัน eval · agent บน AgentCore มีรายการคำเร่งด่วนของตัวเอง (`tools.detect_urgent`) ยังไม่ได้ใช้ไฟล์นี้ → ไอเดีย: ส่งไฟล์เดียวกันไปกับ agent ตอน deploy

### B4 พูดแทรกอัตโนมัติ (29 พ.ย., Claude Code)
- `frontend/src/components/call/bargeIn.ts`: ตอนน้องหลานพูด ไมค์ฟังด้วย echo cancellation ของเบราว์เซอร์ (เปิดตอนกดรับสาย) ·
  `BargeDetector` ใช้ VAD ตัวเดิมแต่เข้มกว่า (เรียนรู้เสียงห้อง/เสียงสะท้อน 300 ms ต้นประโยค, ต้องพูดต่อเนื่อง ≥ 350 ms, ระดับ ≥ 0.03 และ ≥ 4 เท่าของเสียงพื้น) → หยุดเสียง + ข้ามประโยคที่เหลือ แล้วฟัง ·
  ไม่มีสิทธิ์ไมค์ = ใช้ปุ่ม "พูดแทรก" ได้เหมือนเดิม · นับจำนวนครั้งในค่าที่วัดของสาย (`barge_in`) ให้เห็นในหน้าผลทดสอบ · ปิดไมค์ตอนวางสาย
- เทส vitest 2 ข้อ (เสียงสะท้อนเบา/ไอสั้น ๆ ไม่นับ, พูดแทรกจริงนับครั้งเดียวต่อประโยค) · **ต้องจูนบนมือถือจริง** ถ้าลำโพงดังจนตัดสายเอง ให้เพิ่ม `minLevel`

### B3 ตอบความรู้สุขภาพจากแหล่งทางการ (29 พ.ย., Claude Code)
- ใช้ทางเลือกของ §00.7 ("ถ้า Knowledge Base ไม่ทัน ใส่ความรู้ 20 เรื่องก่อน") แต่ทำเป็น**เครื่องมือ** `health_tips` ของ agent แทนใส่ใน prompt:
  คืนคำตอบที่เขียนไว้แล้ว (`LarnTorHaCloud/app/LarnTorHa/data/health_tips.json`, 20 เรื่อง: น้ำ/อากาศร้อน, หกล้ม, นอน, ออกกำลัง, อาหาร, อาการเตือนอัมพาต/หัวใจ → 1669, ท้องเสีย, หวัด, ไข้เลือดออก, ล้างมือ, ฟัน, เหงา, เครียด → 1323, ท้องผูก, เข่า, ความดัน, เบาหวาน, วัคซีน, ฝุ่น) ·
  โมเดลพูดได้เฉพาะสิ่งที่เครื่องมือคืน 1–2 ประโยค + บอกว่าเป็นข้อมูลทั่วไปจากกระทรวงสาธารณสุข · คำถามเรื่องยาถูกตัดที่เครื่องมือ (ปฏิเสธ + ถามอาการอันตราย) · ไม่พบ = แนะนำถามหมอ/เภสัชกร/อสม.
- **เนื้อหาเขียนจากคำแนะนำทั่วไปที่เป็นที่รู้กัน ยังไม่ได้เทียบเอกสารต้นฉบับ** (`"verified": false`) → รอทีมตรวจ
- eval `eval_health.py` (agent จริง + Bedrock จริง): **สุขภาพทั่วไป 9/10, ปฏิเสธเรื่องยา 5/5** · ข้อที่ไม่ผ่าน: "อยู่คนเดียวบ่อย ๆ ควรทำกิจกรรมอะไรดี" น้องหลานถามกลับว่าเคยชอบทำอะไร (ตามกฎดูแลความเหงาที่ให้รับฟังก่อน) ไม่ได้ให้คำแนะนำในรอบแรก
- Bedrock Knowledge Bases + S3 Vectors ยังไม่ทำ (ต้องมีเอกสารต้นฉบับจากกรมอนามัย/กรมการแพทย์ก่อน) → ไอเดีย
- มาสคอต 3 สถานะ (ฟัง/คิด/พูด) + ป้าย "น้องหลานเป็น AI" มีอยู่แล้วในหน้า `/call`

### B2 ไอเดียจากต่างประเทศ (29 พ.ย., Claude Code) — 7 จาก 8 ข้อ รอ deploy
| ไอเดีย (ที่มา) | ทำแล้ว |
|---|---|
| ความจำข้ามวัน (CLOVA CareCall) | B1 |
| กฎใช้ความจำ ≤ 2 เรื่อง/สาย, ไม่ถามโรคประจำตัวซ้ำ (CareCall) | B1 + prompt agent |
| หน้า "น้องหลานจำอะไรได้บ้าง" ดู/ลบ | B1 `/family/memories` |
| การ์ดเขียว "วันนี้เล่าว่า…" (AloneAssist) | field `good_moment` (ผ่านตัวกรองเดียวกับสรุปลูกหลาน, เฉพาะสายเขียว) → บรรทัดในการ์ด |
| สังเกตสิ่งที่หายไปเทียบ 7 สาย (AloneAssist) | ส่งประวัติ 7 สาย (วัน, เรื่อง, อารมณ์, ยา) ให้การสรุป → `change_note` "สังเกตว่า…" (อสม. เห็น) · AI เสนอ `change_suggests_yellow` แต่ **`status.py` ตัดสิน**: เหลืองเมื่อมีสายก่อนหน้าที่รับแล้ว ≥ 3 ใน 7 |
| ลูกหลานฝากเรื่องให้ถาม 1 เรื่อง/วัน (ElderMate) | `POST /v1/family/question` (ตรวจ: ห้ามเงิน/บัญชี/OTP/รหัส, ห้ามแนะนำ/เปลี่ยนขนาดยา, ห้ามสั่ง AI) · เก็บ `ELDER#…/FAMQ#วัน` 30 วัน · ส่งในโปรไฟล์น้องหลาน + prompt สำรอง + ให้การสรุป → `family_answer` ในการ์ด · ฟอร์มใน `/family` |
| ลูกหลานตั้งค่าน้องหลาน | `/family/settings`: ชื่อ (ห้ามชื่อแบบ หมอ/ธนาคาร/AI), คำเรียก, ภาษาถิ่น 4 ภาค, เรื่องที่ไม่ให้พูดถึง ≤ 3, เสียงจาก preset (`TTS_VOICE_PRESETS`, ไม่มีโคลน) → โปรไฟล์ (`nickname`, `family_note`) + TTS ตามเสียงที่เลือก · ยังบอกว่าเป็น AI เสมอ |
| เครื่องมือ อสม. (CareCall staff) | `/dashboard/elders/[id]`: ประวัติ 14 วัน (แถบสีเดิม) + **อ่านบทสนทนา** (`/dashboard/elders/[id]/calls/[call]`) · ปุ่ม **"AI สรุปไม่ตรง"** (ระดับผิด / สรุปผิด / ฟังผิด + บันทึก, เก็บบนสาย + metric `ai_feedback`) · **บันทึกการติดตาม** โทรกลับ / เยี่ยมบ้าน / ส่งต่อ รพ.สต. / แจ้ง 1669 · หน้า `/dashboard` มีแผง "การติดตามสัปดาห์นี้" (จันทร์–อาทิตย์ เวลาไทย, เทียบสัปดาห์ก่อน + จำนวนแจ้ง AI ผิด) · ทุก endpoint ตรวจ อสม. เจ้าของ + consent ข้อ 3 |
- **บทสนทนา:** เก็บเฉพาะเมื่อ `RETAIN_TRANSCRIPT_DAYS > 0` และ consent ข้อ 1 (item `TRANSCRIPT#call` มี ttl) ตาม §5A.6 · ค่าเริ่มต้น 0 = ไม่เก็บ หน้าอ่านจะบอกว่าไม่ได้เก็บ · การเปิดบนระบบจริงรอมายมิ้นตัดสินใจ
- prompt สรุปหลังวางสาย `2026-11-29.1` · eval 26 ชุด (Bedrock จริง + Guardrail v2): **red recall 10/10, accuracy 96.2%** เท่าเดิม · สรุปลูกหลานที่ถูกแทนด้วยข้อความกลาง 3 เคส (เดิม 1) → ดูต่อ
- **ตามต่อ "สรุปลูกหลานถูกแทน 3 เคส" (29 พ.ย., Kiro):** สาเหตุคือโมเดลเขียนชื่อกลุ่มยาในตาราง ("ยาความดัน") ซึ่งตัวกรองนับเป็นชื่อยา (ถูกตามกฎ) · เจอในเคส `yellow-asks-drug-name` ซึ่งเป็นเคสที่ eval ห้ามพลาด ·
  แก้ prompt สรุปหลังวางสาย → `2026-11-29.2` (ห้ามชื่อกลุ่มยาในตาราง ให้เขียน "ถามเรื่องยา") ไม่แตะตัวกรอง · eval 26 ชุด + Guardrail v2: red 10/10, accuracy 96.2%, **ถูกแทน 0/0** · รอ deploy
- เสียง: บัญชี ElevenLabs มีเสียงไทยแค่ "Fee" (ผู้ชาย) · ทีมตัดสินใจให้น้องหลานเป็นผู้ชาย → รอมายมิ้นเลือกเสียงผู้ชายไทยจาก library เพิ่ม 1–2 เสียง (ใส่ `TTS_VOICE_PRESETS`)
- เทส `tests/test_phase3.py` 11 เทส (memory + DynamoDB)

### B1 ความจำรายคน — AgentCore Memory long-term (28 พ.ย. ค่ำ, Claude Code)
- **memory:** `ElderMemory` เพิ่ม strategy `ElderFacts` (SEMANTIC → `/elders/{actorId}/facts`) + `ElderPreferences` (USER_PREFERENCE → `/elders/{actorId}/preferences`) ·
  `agentcore deploy --diff` = แก้ในที่ (`[~]`, event เดิมไม่หาย) · ทั้งสอง ACTIVE · CLI ไม่รองรับ custom strategy → กรองฝั่ง server แทน
- **backend `app/ai/memory.py`:** หลังวางสาย (ใน `process_call`, เฉพาะ consent ข้อ 1) เขียนบทสนทนาเป็น event `actorId=elder_id`, `sessionId=call_id` ·
  ก่อนเขียนตัดคำถาม 2Q + คำตอบ, ปิดตัวเลขยาว (บัญชี/บัตร/เบอร์) และที่อยู่ละเอียด, ไม่เก็บประโยคที่สั่ง AI (กัน memory poisoning) ·
  ก่อนสาย: ดึง ≤ 2 เรื่อง (ใหม่สุด, เรื่องสุขภาพไม่เกิน 1, ไม่เอาโรคประจำตัวเป็นเรื่องชวนคุย, กรองคำต้องห้ามซ้ำ) ใส่ `last_story` ของโปรไฟล์ · cache ต่อสาย 15 นาที (ไม่เพิ่ม latency ทุกรอบ) · memory ล่มสายยังคุยต่อได้
- **ลูกหลาน:** `GET /v1/family/memories`, `DELETE /v1/family/memories/{elder}/{record}`, `DELETE /v1/family/memories/{elder}` (ลบ record + event ทั้งหมด) · หน้า `/family/memories` (ลิงก์จาก `/family`) ·
  เรื่องเกี่ยวกับ 2Q/ซึมเศร้า/คะแนนไม่แสดงให้ลูกหลานเห็น แต่ "ลบทั้งหมด" ลบให้ด้วย · `forget_all` ใช้ตอนถอน consent ได้
- **agent prompt:** หยิบเรื่องที่จำได้ ≤ 2 เรื่องเมื่อเข้ากับบทสนทนา, ไม่ถามโรคประจำตัวซ้ำทุกวัน, ไม่พูดเรื่องที่จำได้ให้คนอื่นที่รับสายฟัง
- **infra:** `app.yaml` พารามิเตอร์ `ElderMemoryId` → env `ELDER_MEMORY_ID` + IAM เฉพาะ memory นี้ (CreateEvent/List/Retrieve/Delete…) · ว่าง = ปิด
- **เทส:** `tests/test_memory.py` 9 เทส (กรอง 2Q/ตัวเลข/ที่อยู่/คำสั่ง, session = call_id, เลือก ≤ 2, cache, ลบได้เฉพาะของคนนั้น, forget_all, หน้าครอบครัวไม่เห็น 2Q, เขียนเฉพาะมี consent) ทั้ง memory และ DynamoDB
- **ทดสอบกับ memory จริง (ผู้สูงอายุทดสอบ `eld_memtest`, ข้อมูลสมมติ, ลบทิ้งแล้ว):** ดึงได้ภายใน ~90 วินาที 8 เรื่อง (ปวดเข่า, ผักบุ้ง, แมวชื่อส้ม, หลานชื่อมิว…) เลขบัญชีไม่ถูกเก็บ ·
  แต่ strategy สำเร็จรูปเขียนเป็น**ภาษาอังกฤษ**และความชอบเป็น JSON → แปลงเป็นไทยด้วย Bedrock (cache ต่อข้อความ, ล้มเหลว = แสดงต้นฉบับ) + อ่าน JSON ·
  ความจำเชิงปฏิเสธ ("ไม่อยากคุยเรื่องเงิน") และเรื่องเงินทุกแบบ → ไม่ใช้ชวนคุย แต่ส่งเป็น "เรื่องที่ไม่ควรพูดถึง" · namespace ต้องมี `/` ท้าย (ไม่งั้นลบไม่ได้)
- **ยังต้องทำหลัง deploy:** สายที่ 1 → รอ strategy ดึงความจำ (ใช้เวลาเบื้องหลัง) → สายที่ 2 ต้องถามต่อจากสายแรกได้ถูกเรื่อง (เกณฑ์ "เสร็จเมื่อ" §00.7) · ตรวจคุณภาพการดึงภาษาไทย

### เฟส 0: ENV=production (28 พ.ย. ค่ำ, Claude Code)
- §00.6 ต้องการ `ENV=production` แต่ config เดิมห้าม `DEMO_MODE`/`SEED_DEMO` ใน production → แก้ตาม §6.5 (ผู้ใช้ตัดสินใจ 28 พ.ย.):
  production เปิดเดโมได้เมื่อ `REPO_DRIVER=dynamodb` (รีเซ็ตเฉพาะบัญชีเดโม) และ `DEMO_REQUESTS_PER_MIN` 1–60 · `SEED_DEMO` ต้องมาพร้อม `DEMO_MODE` · หน้าเดโมยังต้องล็อกอิน (Next.js)
- การ์ดสำรองไป LINE ผู้นำเสนอ (`LINE_TO_USER_IDS`) ใช้ได้เฉพาะผู้สูงอายุของบัญชีเดโม (การ์ดของผู้ทดสอบ/คนจริงไม่ไปที่นั่น)
- ตรวจก่อน deploy: สร้าง `Settings(ENV=production)` จากค่าจริงของ task `larntorha:15` (ความลับจาก Secrets Manager, ไม่พิมพ์ค่า) → ผ่าน · เทส config 3 ข้อใหม่
- template: `infra/deploy/app.yaml` `ENV: production` (ครั้งนี้เปลี่ยน template ด้วย นอกจาก ImageTag)

### A7 M2-CHECKLIST (28 พ.ย. ค่ำ, Claude Code)
- `docs/M2-CHECKLIST.md`: M2 5 ข้อ + M3 5 ข้อ พร้อมหลักฐาน (task revision, env ของ ECS, ผลสแกน, เทส, commit, ไฟล์)
- สแกน key ซ้ำ: JS ที่เว็บจริงส่ง (12 ไฟล์) + bundle ในเครื่อง (65 ไฟล์) ไม่พบ key/token
- เจอระหว่างตรวจ: การ์ดตัวอย่างบนหน้าแรก (`frontend/src/components/home/line-cards.json`) ยังดึงรูปจาก GitHub raw → เปลี่ยนเป็น `/static/cards/` (รอ deploy)
- CLAUDE.md §00.12 อัปเดตตามสถานะจริง

### A6 Deploy รวม (28 พ.ย. ค่ำ, Claude Code)
- agent: `agentcore deploy` (diff = โค้ด runtime อย่างเดียว) · เว็บ: git archive → S3 → CodeBuild `b12-cd9cf02` SUCCEEDED → update stack (`ImageTag`, `TtsCacheBucket`; ที่เหลือ UsePreviousValue) → `larntorha:15` UPDATE_COMPLETE
- เช็กหลัง deploy: `/login` 200 · `/demo` `/call` `/call/turn` 307 → `/login` · `/family` 200 · CloudWatch มีบรรทัด `web_request_ms` · ไม่มี ERROR/Traceback 20 นาทีหลัง deploy
- **latency** (เรียก runtime ที่ deploy ผ่านโค้ด `AgentRuntime.turn_stream` ของ backend จากเครื่องในไทย, 4 รอบคุย):
  | | ประโยคแรก | ครบรอบ |
  |---|---|---|
  | ก่อน (28 พ.ย. เย็น, ไม่มี cache, อ่าน stream ทีละ 1 KB) | 1.9–5.4 วิ (= ครบรอบ) | 1.9–5.4 วิ |
  | หลัง (`larntorha:15`) รอบแรกหลัง deploy (cold start) | 7.1 วิ | 7.7 วิ |
  | หลัง รอบที่ 2–4 | **0.77–0.86 วิ** | **1.4–2.0 วิ** |
  ผ่านเป้า §00.3 (~2 วิ) · prompt caching ทำให้เร็วขึ้นด้วย · ค่าจริงผ่านหน้าเว็บจะถูกบันทึกในทุกสาย (`first_ms`/`full_ms`) และดูได้ที่ `/dashboard/test-report` หลัง deploy รอบถัดไป
- **alarm:** stack `larntorha-alarms` (`infra/deploy/alarms.yaml`): bedrock-fallback, web-5xx, web-slow (p90 > 8 วิ), tts-fallback · ยังไม่มีอีเมลแจ้ง/budget (รอมายมิ้น)

### A8 เครื่องมือวันทดสอบผู้ใช้จริง (28 พ.ย. ค่ำ, Claude Code) — โค้ดเสร็จ รอ deploy
- **รีเซ็ตเดโมเฉพาะข้อมูลเดโม (§00.6, ช่องว่างเฟส 4):** `/v1/demo/reset` เดิมลบทั้งตาราง DynamoDB → จะลบบัญชีผู้ทดสอบด้วย ·
  ตอนนี้ `clear_demo(OSM_ID)` ลบเฉพาะ อสม. ตัวอย่าง + ผู้สูงอายุของเขา + lookup ที่ชี้ไป · เก็บบัญชีอื่นและตัวนับต้นทุนไว้ (เทสทั้ง memory และ DynamoDB/moto)
- **บัญชีผู้ทดสอบ:** `backend/scripts/create_testers.py --table <ตาราง> --count 5` → อสม. `ผู้ทดสอบ N` (ชื่อผู้ใช้ `09900000NN`, เบอร์สมมติ) คนละ 2 ผู้สูงอายุสมมติ ·
  รหัสผ่านสุ่ม เก็บใน Secrets Manager `larntorha/testers` เท่านั้น (ไม่พิมพ์ ไม่ commit) · รันซ้ำได้ (ข้ามคนที่มีแล้ว)
- **หน้า `/dashboard/test-report`** (เมนู "ผลการทดสอบ"): 1/7/30 วัน · จำนวนสาย, ระยะเวลาเฉลี่ย, ประโยคแรก avg/p90, ครบรอบ, สายที่มีปัญหา + ชนิด, AI fallback, ต้นทุนเฉลี่ย/สาย · ตารางรายสาย (จอเล็กเป็นการ์ด) ·
  **ดาวน์โหลด CSV** (`/dashboard/test-report/csv`, มี BOM ให้ Excel อ่านไทย, กัน CSV injection) · ตัวเลขอย่างเดียว ไม่มีบทสนทนา สรุป หรือ 2Q · backend `GET /v1/osm/test-report`
- สูตรต้นทุนย้ายเป็น `app/services/cost.py` (สคริปต์และหน้าเว็บใช้สูตรเดียวกัน) ราคาอยู่ที่ `app/data/cost_prices.json`

### A4 Rich menu + auto-link (28 พ.ย. ค่ำ, Claude Code) — ตรวจแล้ว มีอยู่แล้ว
- LINE OA (อ่านผ่าน Messaging API ด้วย token จาก Secrets Manager ไม่ได้แก้อะไร): rich menu ค่าเริ่มต้น `larntorha-main` 6 ปุ่ม ·
  ปุ่ม "ข้อมูลผู้สูงอายุ" = URI `https://liff.line.me/2012737129-NzOCphou` · `/family` บน ECS ตอบ 200
- auto-link: `link_demo_line` รันตอน seed และตอนรีเซ็ตเดโม (ไม่รันเมื่อ `ENV=production`) · ใน DynamoDB ของจริง `GUARDIAN#gdn_samlee` เชื่อม LINE แล้ว
- สคริปต์สร้างใหม่ได้: `backend/scripts/setup_rich_menu.py --liff-id <LIFF>`

### A5 CloudWatch log ราย request ของ Next.js (28 พ.ย. ค่ำ, Claude Code)
- Next.js log request ให้เฉพาะตอน dev → `frontend/request-log.cjs` โหลดก่อน `server.js` (`node --require`, แก้ `Dockerfile`)
- 1 บรรทัด JSON ต่อ request: method, route (ตัด query string, รวม id เป็น `:id`), status, ms, เป็น server action ไหม · **ไม่ log header, cookie, body หรือ IP**
- อยู่ในรูป EMF จึงได้ metric `LarnTorHa/web_request_ms` และ `LarnTorHa/web_5xx` (dimension `service=web`) โดยไม่ต้องเพิ่มสิทธิ์ · ข้าม `/_next/static`
- ทดสอบกับ standalone build ในเครื่อง: `/login?token=…` → log เป็น `/login`, `/dashboard/elders/eld_samlee` → `/dashboard/elders/:id`

### A1 ถามยาซ้ำ / เพื่อนคุย (28 พ.ย. ค่ำ, Claude Code)
- **ตัวนับในโค้ด (ไม่ฝากกับ prompt อย่างเดียว):** `backend/app/domain/call_guide.py` + สำเนา `LarnTorHaCloud/app/LarnTorHa/agent/guide.py`
  นับคำถามของน้องหลานต่อหมวด (ยา / การนอน / การกิน) แล้วใส่คำกำกับ `[ระบบ]` ในรอบถัดไป:
  ถามยา 1 ครั้ง → "ห้ามถามซ้ำตอนนี้ คุยเรื่องที่ผู้สูงอายุเล่าต่อ" · ตั้งแต่รอบที่ 6 → "ถามซ้ำนุ่ม ๆ ได้อีกครั้งเดียว" · ครบ 2 → "ห้ามถามอีก ถือว่าไม่ได้ยืนยัน (unsure)" ·
  การนอน/การกิน ≥ 2 → ห้ามถามอีก · **คำถามอาการอันตรายไม่ถูกจำกัด** และถ้ามีคำเร่งด่วนในรอบนั้นไม่ใส่คำกำกับ
- **เจอบั๊กระหว่างทดสอบ:** regex "ยา" ไปจับ "ยาย" → เปลี่ยนเป็นวลีเรื่องยา (กินยา, ทานยา, ยาตาม…, …) + เทส
- **prompt:** agent (`prompts.py`) + Converse สำรอง (`live_call.py`): "เป็นเพื่อนคุย ไม่ใช่พยาบาล", ถามยาหลังคุยเล่น, แก้กฎ "ฟังไม่ชัดให้เปลี่ยนเป็นคำถามเรื่องยา" เป็น "ถามเรื่องเดิมให้สั้นลง" ·
  สรุปหลังวางสาย (`prompts.py` → `2026-11-28.2`): ถามแล้วไม่ตอบ = `med_taken: null` + "ไม่ได้ยืนยันเรื่องยา" ใน summary_osm (การ์ดแสดง "ยา: ไม่ได้ยืนยัน") และไม่ใช่เหตุผลให้เป็นเหลือง
- **เทส:** `tests/test_call_guide.py` 10 เทส · agent จริงในเครื่อง (Bedrock จริง) ผู้สูงอายุเลี่ยงเรื่องยา 2 ครั้ง → ถามยา 2 ครั้งพอดี (ครั้งที่ 2 ใกล้จบ) คุยเรื่องไก่/วัดแบบเพื่อน ·
  eval 26 ชุด (Bedrock จริง + Guardrail v2): **recall 🔴 10/10, accuracy 96.2%**, เคสใหม่ `green-med-unconfirmed` ✓ (green, ยา = null)

### A2 Cost per user (28 พ.ย. ค่ำ, Claude Code)
- **นับต่อสาย:** `backend/app/services/usage.py` (contextvar) — token Bedrock (สรุป/สำรอง/AgentCore + cache read/write), จำนวนและเวลา AgentCore, Guardrail, ตัวอักษร TTS ที่คิดเงิน, วินาที STT จากเบราว์เซอร์ ·
  เก็บ DynamoDB `USAGE#<call_id>` (ADD, TTL 180 วัน) + metric `LarnTorHa/usage_*` · ตอนวางสายติดไปกับสายเป็น `CallResult.metrics` (u_* + ค่าที่หน้า `/call` วัด: ระยะเวลา, latency ชิ้นแรก/เต็ม avg/p90/max, error แยกชนิด)
- **หน้า `/call`** ส่ง `call_id` กับทุกรอบคุยและ TTS แล้ว และส่งค่าที่วัดได้ตอนวางสาย · agent คืน `usage` (token) ทุกรอบ
- **ลดต้นทุน:** เปิด prompt caching ของ agent (`CacheConfig(strategy="auto")`) → Bedrock คุยสดลด 70%, รวมลดจาก 354 → 223 บาท/ผู้ใช้/เดือน
- **ราคา Bedrock จากบิลจริง:** ap-southeast-1 $2.20/$11.00 ต่อ 1M token (Cost Explorer) · ราคาอื่นใน `backend/app/data/cost_prices.json` (ช่อง verify = ต้องยืนยัน)
- **ผล (แก้ 29 พ.ย.):** `docs/COST.md` — **4.72 บาท/สาย · 142 บาท/ผู้ใช้/เดือน** · รวมค่าคงที่ 169 / 144 / 142 บาท ที่ 100 / 1,000 / 10,000 ผู้ใช้ · ก้อนใหญ่สุด Bedrock คุยสด (~42%) ตามด้วย Transcribe (~25%)
- **แก้ราคาผิด (29 พ.ย.):** ตอนแรกสมมติ ElevenLabs $0.00018/ตัวอักษร แต่ README (Kiro) จดไว้ว่า `eleven_v4_turbo` คิด $0.04/1,000 ตัวอักษร → ตัวเลขชุดแรก (223 บาท) สูงเกินจริง
- **เทส:** `tests/test_usage.py` + เทส API (memory + DynamoDB/moto) ว่าตัวนับรวมข้ามหลาย request แล้วไปอยู่บนสาย · ทั้งชุดผ่าน

### A3 S3 TTS cache (28 พ.ย. ค่ำ, Claude Code)
- `infra/deploy/tts-cache.yaml` → stack `larntorha-tts-cache` (bucket ส่วนตัว, SSE-S3, บังคับ TLS, lifecycle `tts/` 30 วัน, Retain) · โค้ด cache (`TtsS3Cache`, prefix `tts/`) และ IAM (Get/Put เฉพาะ `tts/*`) มีอยู่แล้ว ·
  ผูกโดยใส่ชื่อ bucket ใน stack parameter `TtsCacheBucket` ตอน deploy A6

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
- 30 พ.ย. **เว็บยังไม่ deploy (F1):** production รัน `b19-2618b87` (`larntorha:22`) จาก branch `feature/tester-voice-preview` ของ Hermes Agent ซึ่ง**ยังไม่ merge เข้า main** และเอาคำคั่นออกจากทุกหน้า (ขัดกับ F1 ข้อ 4) · deploy `main` ทับจะลบงานนั้น (Inline Audio Tags เฉพาะ `/demo`, `/call/voice-preview`, กันเสียงท่อนสองมาช้า) · merge ทดลองขัดกัน 3 ไฟล์ (`CallScreen.tsx`, `voice.ts`, `DemoRunner.tsx`) · image `b18-54c4831` build แล้วแต่ยังไม่ใช้ · agent deploy แล้ว (เข้ากับ `b19` ได้ ช่อง `unclear` ไม่บังคับ) → **รอมายมิ้นเลือก**
- 28 พ.ย.: **ดิสก์ C: เต็ม** (เหลือ ~150 MB) → `npm ci` ของ `LarnTorHaCloud/agentcore/cdk` ล้ม (ENOSPC) จึง deploy agent ไม่ได้ ·
  ที่กินที่: npm cache ~4.1 GB (`%LOCALAPPDATA%\npm-cache`), TEMP ~0.8 GB, uv cache ~0.7 GB · Kiro ลบแค่ไฟล์ที่ตัวเองสร้าง
- 28 พ.ย.: deploy `b11-307c27d` รอบแรก ECS rollback เองที่ขั้น PRODUCTION_TRAFFIC_SHIFT:
  InfrastructureRole ไม่มีสิทธิ์ `elasticloadbalancing:ModifyRule` บน listener rule (managed policy อนุญาตเมื่อ tag `AmazonECSManaged=true` และ rule มี tag นี้อยู่แล้ว
  → น่าจะเป็นปัญหาชั่วคราวของ IAM/tag) · ระบบกลับไป `larntorha:12` เองไม่มี downtime · ลองซ้ำ 1 ครั้ง ผ่าน · ถ้าเกิดอีกต้องดู policy ของ role นี้ (ต้องถามมายมิ้นก่อนแก้)
- วันนี้ deploy ครบ 3 รอบแล้ว (guardrail, b11 ล้ม, b11 ผ่าน) → งานถัดไปทำโค้ดได้ แต่ deploy พรุ่งนี้
- `~/.aws/config` มี profile ชื่อภาษาไทยที่ encoding เพี้ยน ทำให้ boto3 อ่านไฟล์ไม่ได้ (ConfigParseError) · ตอนนี้ Kiro ใช้สำเนาที่มีแค่ `[default]` ผ่าน `AWS_CONFIG_FILE` ชั่วคราว ยังไม่ได้แก้ไฟล์จริง

## รอมายมิ้น
- **E1 ลองโทรจริง 2–3 สาย** ผ่าน `/call` หรือ `/family/call` แล้วดู "กดรับจนได้ยินเสียง" ที่ `/dashboard/test-report` (เป้า < 1 วิ)
- **ลองสายน้องหลานใน LINE บนมือถือจริง (D4):** ล็อกอิน อสม. → หน้าผู้สูงอายุสมมติ (เช่น ยายสมศรี) → "สร้างรหัสเชื่อม LINE ของผู้สูงอายุ" → พิมพ์รหัส `LTE-…` ในแชต LINE OA จากมือถือที่จะรับสาย → กด "ให้น้องหลานโทรผ่าน LINE" → กด "รับสาย" ในข้อความ · บอกผมว่าไมค์ใน LINE ใช้ได้ไหม (iOS/Android) และคุยได้ต่อเนื่อง 5 นาทีไหม
- **ห้าม push branch `deploy/aws` ขึ้น GitHub** — commit `9be0ed2` ใน branch นั้นมี AWS account ID (`main` ไม่มี) ดู `docs/SECURITY-REVIEW.md`
- **MVP pack:** เติมช่อง [ทีมเติม] (สถิติผู้สูงอายุพร้อมแหล่งอ้างอิง, ผลผู้ใช้ 3 คน, ตัวเลขความสำเร็จ/ก่อน-หลังที่ทีมเลือก)
- **B6 โทรเข้ามือถือจริง (เฟสสุดท้าย, มีค่าใช้จ่าย):** เลือกทาง (ก) Amazon Connect + เบอร์ (ต้องขอ/ซื้อเบอร์, เบอร์ไทยอาจไม่ทัน) หรือ (ข) Twilio + เบอร์สหรัฐฯ (สมัครบัญชี + ซื้อเบอร์ ~$1–2/เดือน + ค่าโทรออกไปไทยต่อนาที) — ผมยังไม่ได้ซื้อหรือสมัครอะไร
- **คลังคำภาษาถิ่น:** ไฟล์จากกาย (2 ธ.ค.) ให้วางตามรูปแบบใน `backend/app/data/dialects/` หรือส่งมาให้ผมแปลง
- **ตรวจความรู้สุขภาพ 20 เรื่อง** ใน `LarnTorHaCloud/app/LarnTorHa/data/health_tips.json` กับเอกสารกรมอนามัย/กรมการแพทย์ (หรือส่งเอกสาร PDF มาเพื่อทำ Knowledge Base) แล้วเปลี่ยน `verified` เป็น true
- **เก็บบทสนทนาให้ อสม. อ่านย้อนหลังไหม** (`RETAIN_TRANSCRIPT_DAYS`, เช่น 7 วันช่วงทดสอบ) — §5A.6 ค่าเริ่มต้นไม่เก็บ ผมจึงยังไม่เปิด
- **เสียง preset เพิ่ม:** เลือกเสียงผู้ชายภาษาไทยจาก ElevenLabs Voice Library 1–2 เสียง (เพิ่มเข้าบัญชี) แล้วส่ง voice id มา → ใส่ `TTS_VOICE_PRESETS` (ตอนนี้มีแค่ Fee)
- **ล็อกอินเว็บจริงเพื่อวัด latency ผ่านหน้าเว็บ** (กฎ: ต้องถามก่อนล็อกอินเว็บจริง) — หรือมายมิ้นลองโทร `/call` เอง 2–3 สาย แล้วดูที่ `/dashboard/test-report` (หลัง deploy รอบถัดไป)
- **ราคา ElevenLabs ตามแพ็กเกจที่ใช้จริง** (ตอนนี้ใช้ $0.04/1,000 ตัวอักษรของ `eleven_v4_turbo`)
- ตาราง DynamoDB `larntorha` (ว่าง สร้าง 21 พ.ย.) ไม่ได้ใช้ ตารางจริงคือของ stack `larntorha-app` — ลบได้ไหม
- ข้อ 3: ผลลองเดโมเคส "เจ็บหน้าอก" บนเว็บจริงหลังเปิด Guardrail (ได้ 1669 ไหม การ์ดแดงเข้าไหม) — ยังไม่ได้รับผล
- ECS `ModifyRule`: เลือก (ก) ไม่แก้ หรือ (ข) เพิ่ม inline policy

## ไอเดีย
- การวิเคราะห์หลังวางสาย 9.1 วิ: ลองลด output (ฟิลด์ที่ยาว) หรือแยกส่วนที่ไม่เร่งด่วนไปทำทีหลัง ต้องรัน eval ให้ recall 🔴 ยัง 10/10
- `/demo` ไม่ส่งค่าที่วัดได้ตอนวางสาย จึงไม่ขึ้นในหน้าผลทดสอบ (มีแค่ `/call` และ `/family/call`)
- ~~น้องหลานถามเรื่องยาซ้ำทุกรอบ~~ → ทำแล้วใน A1

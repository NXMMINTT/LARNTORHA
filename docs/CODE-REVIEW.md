# รีวิวโค้ดและเก็บบั๊ก (1 ธ.ค. 2026)

> รีวิวโดย subagent 4 ตัวที่ไม่ได้เขียนโค้ดนี้ อ่านอย่างเดียว แบ่งตามความเสี่ยง: (1) ความปลอดภัยและข้อมูลส่วนบุคคล (2) ความปลอดภัยของผู้สูงอายุ (3) ผลจากการ merge (4–6) error handling, ค่า hardcode/โค้ดที่ไม่ได้ใช้, test
> commit ที่รีวิว: `568fc96` (main) · ระดับ: **ร้ายแรง** = รั่วข้อมูล/ข้ามสิทธิ์/ผู้สูงอายุพลาด 1669-1323 หรือการ์ดแดง/การ์ดหาย · **สำคัญ** · **เล็กน้อย**
> คอลัมน์ "สถานะ": ✅ แก้แล้ว (commit ในหัวข้อท้ายไฟล์) · ⏳ ยังไม่แก้ · ❓ รอมายมิ้นตัดสินใจ

## 1. ความปลอดภัยและข้อมูลส่วนบุคคล
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| S1 | frontend/src/app/demo/actions.ts:221 · backend/app/routers/demo.py:477-488 | `resetDemoAction` ไม่เช็ก session (proxy เช็กแค่ว่ามี cookie) · production เปิด DEMO_MODE → ใครก็ล้างข้อมูลเดโมได้ และ reset ล้าง `login_limiter`/`register_limiter` → ใช้ล้างตัวจำกัดการเดารหัสผ่านได้ | ร้ายแรง | action ต้อง `getMe()` และเป็น อสม. เดโมเท่านั้น · backend reset ห้ามล้าง limiter ของ login/register | ✅ |
| S2 | backend/app/repo/seed.py:98 | รหัสผ่านบัญชีเดโม `demo-password` อยู่ใน repo public และ production seed บัญชีนี้ → ใครก็ล็อกอินคอนโซลจริง ใช้ Bedrock/AgentCore/ElevenLabs/Transcribe ได้ (ข้อมูลในบัญชีเป็นข้อมูลสมมติ) | ร้ายแรง | production อ่านรหัสจาก env/Secrets Manager และเปลี่ยนรหัสบัญชีที่ deploy อยู่ | ✅ (2 ธ.ค.) รหัสสุ่มใน Secrets Manager `DemoOsmPassword` · production ไม่ยอมเริ่มถ้าเป็นรหัสเดิม · บัญชีเดิมใน DynamoDB เปลี่ยนตอนเริ่มระบบ |
| S3 | frontend/src/lib/api.ts:78-81 · backend/app/routers/common.py:50-52 | `clientIp()` ใช้ค่าซ้ายสุดของ `x-forwarded-for` ซึ่ง browser ปลอมได้ → ตัวจำกัด login/register ถูกหลบได้ | สำคัญ | ใช้ค่าขวาสุด (ALB เติม) + จำกัดต่อเบอร์โดยไม่ดู IP + WAF | ✅ (2 ธ.ค.) ใช้ค่าขวาสุดของ x-forwarded-for (load balancer ต่อท้าย) + test |
| S4 | backend/app/services/line_webhook.py:78-110 · routers/osm.py:128 | รหัสผูก LINE 6 หลัก ไม่จำกัดจำนวนครั้งที่ลองต่อ LINE userId · รหัส อสม. ไม่หมดอายุ → เดารหัสแล้วผูก LINE ตัวเองเป็น อสม./ลูกหลาน/ผู้สูงอายุได้ | สำคัญ | จำกัดครั้งที่พิมพ์ผิดต่อ userId, ใส่วันหมดอายุรหัส อสม., รหัสยาวขึ้น | ✅ (2 ธ.ค.) รหัสผิด 5 ครั้ง/15 นาที ต่อ LINE user (นับเฉพาะรหัสผิด) + test · รหัส อสม. ไม่หมดอายุ ยังค้าง |
| S5 | backend/app/services/line_menu.py:115-116 | เมนู LINE "ข้อมูลผู้สูงอายุ" ส่ง**ชื่อยา**ให้ลูกหลาน (ผิดกฎ §00.2) | สำคัญ | แสดงแค่เวลา เหมือน `/family` + test | ✅ |
| S6 | backend/app/routers/osm.py:297-299 · repo/dynamo.py:588-594 | รหัส LTE ไม่เช็กชนกัน (เขียนทับ pointer ของคนอื่นได้) · DynamoRepo ไม่ลบรหัสเก่าของผู้สูงอายุคนเดิม | สำคัญ | เขียนแบบ `attribute_not_exists` + retry และลบรหัสเก่า | ⏳ (2 ไฟล์) |
| S7 | backend/app/routers/demo.py (live/turn, stream, warm, tts) · frontend/src/app/call/tts/route.ts:26-30 | backend ไม่เช็กเจ้าของผู้สูงอายุ (พึ่ง Next.js) · `/call/tts` ไม่เช็กว่า อสม. ดูแลคนนั้น (รั่วแค่ preset เสียง) | สำคัญ | ส่ง session อสม. ไป backend และเช็ก `owned_elder` | ⏳ |
| S8 | backend/app/services/calls.py:131-160 | `process_call` วิเคราะห์บทสนทนาโดยไม่เช็ก consent (1) (ตอนนี้ยังถอน consent ไม่ได้ จึงยังไม่เกิด) | สำคัญ | ถ้า consent (1) ไม่มี ตอบ 403 ก่อนเรียก Bedrock + test | ✅ |
| S9 | backend/app/routers/elder.py:107-109 · demo.py:428-431 | `/tts` สร้างเสียงน้องหลานจากข้อความอะไรก็ได้ (เปลืองเครดิต, แอบอ้างเสียง) | สำคัญ | รับเฉพาะประโยคที่ backend ออกให้ call นั้น (HMAC grant) | ⏳ |
| S10 | backend/app/services/line_webhook.py:124 | postback (`ack`, `notify_osm`) ไม่เช็ก consent (2) | เล็กน้อย | ใช้ `linked_elders` | ⏳ |
| S11 | routers/family.py:38 · elder.py:47 | limiter LIFF login ต่อ IP → ผู้ใช้หลังเครือข่ายมือถือเดียวกันบล็อกกันเอง | เล็กน้อย | key ด้วย IP + sub ที่ยืนยันแล้ว | ⏳ |
| S12 | frontend/src/lib/testReport.ts (`cell`) | กัน CSV injection ไม่ครอบคลุม `\t` `\r` | เล็กน้อย | `/^[=+\-@\t\r]/` และ quote `\r` | ⏳ |
| S13 | login/actions.ts:45-48 · auth.py:59-63 | ออกจากระบบลบแค่ cookie session ยังใช้ได้ 12 ชม. เพิกถอนไม่ได้ | เล็กน้อย | `session_version` ต่อบัญชี | ⏳ |
| S14 | backend/app/line_client.py:50 | log dry-run มี LINE userId 6 ตัวแรก (production ไม่ใช้ dry-run) | เล็กน้อย | log เป็น hash | ⏳ |
- ตรวจแล้วไม่พบปัญหา: `/v1/osm/*` ทุกตัวเช็ก `owned_elder` · `/v1/family/*` เช็ก `linked_elders` · `/v1/elder/*` เอาผู้สูงอายุจาก token และเช็ก consent (1) · token ข้ามบทบาทใช้ไม่ได้ · backend bind 127.0.0.1 · log ไม่มีเบอร์/ข้อความ/token · request-log.cjs ไม่มี query/header/IP

## 2. ความปลอดภัยของผู้สูงอายุ (1669 / 1323 / การ์ดแดง)
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| E1 | backend/app/domain/red_flags.py:212 | คำปฏิเสธของ**วลีก่อนหน้า**ไปลบคำอันตราย: "นอนไม่ได้ เจ็บหน้าอก", "กินข้าวบ่ได้ เจ็บเอิกหลาย", "ข้าวก็กินไม่ได้ หายใจไม่ออก", "นอนไม่ได้ อยากตาย" (หาย self-harm), "แม่นบ่ เจ็บอกหลาย" → เขียว ไม่มี 1669 ไม่มีการ์ด | ร้ายแรง | ปฏิเสธได้เฉพาะคำปฏิเสธติดหน้าคำอันตรายในข้อความเดิม (ไม่มีช่องว่างคั่น) · ห้ามปฏิเสธคำทำร้ายตัวเอง + test 6 เคส | ✅ |
| E2 | backend/app/ai/live_call.py:307, 413, 318, 455, 502 | บังคับ 1669 แต่**ไม่เคยบังคับ 1323** (ทิ้ง flag self_harm) เช่น "ใค่ตาย", "บ่อยากอยู่แล้ว" | ร้ายแรง | `URGENT_1323` บังคับทุกเส้นทางเมื่อ self_harm | ✅ |
| E3 | backend/app/ai/live_call.py:257 (`_script_ai`) | บทสำรอง (AgentCore + Converse ล่ม) พูด 1669 แค่ครั้งแรกของสาย คำอันตรายครั้งที่สองไปลาและวางสาย · ไม่มี 1323 | ร้ายแรง | บทสำรองตอบคำอันตรายด้วย 1669 (+1323) เสมอ ห้ามวางสาย | ✅ |
| E4 | backend/app/ai/live_call.py:293 (`_fresh_urgent`) | เช็กแค่ประโยคล่าสุด ส่วนการ์ดเช็กทุกประโยคของผู้สูงอายุตั้งแต่ AI พูดครั้งล่าสุด → การ์ดไป แต่ไม่บังคับ 1669 (เช่น [ai, "เจ็บเอิกหลาย", "ครับ"]) | ร้ายแรง | ใช้ `urgent_in_last_line` ให้ตรงกัน | ✅ |
| E5 | frontend/src/components/call/CallScreen.tsx:421 · live_call.py:455 | 1669 ที่บังคับอยู่**ท้าย** stream ถ้า stream หลุดระหว่างทาง (เน็ต) ผู้สูงอายุไม่ได้ยิน 1669 | ร้ายแรง | ส่งประโยค 1669/1323 เป็นประโยค**แรก**ทันทีเมื่อเจอคำอันตราย | ✅ |
| E6 | frontend/src/components/call/CallScreen.tsx:677 | พูดแทรก (barge-in) ข้ามประโยคที่เหลือรวมถึง 1669 และ transcript บันทึกว่าพูดแล้ว | ร้ายแรง | ห้ามพูดแทรกตัดประโยค 1669/1323 | ✅ |
| E7 | frontend/src/components/call/bargeIn.ts:84 | คำที่ผู้สูงอายุพูดตอนพูดแทรกไม่ถูกถอดเสียง (เริ่มฟังหลังตรวจเจอเสียง) → "เจ็บหน้าอก" ที่พูดทับอาจหายบางส่วน | ร้ายแรง | เก็บเสียงจากไมค์ barge-in ส่งเข้า STT ต่อ หรือถามทวนหลังพูดแทรก | ✅ (2 ธ.ค.) เก็บเสียงตอนพูดแทรก (`HeldAudio`) ส่งเข้า Transcribe เป็นส่วนต้นของรอบฟังถัดไป + test |
| E8 | backend/app/services/alerts.py:131 · routers/demo.py:242, 344 | `raise_alert` throw ได้ (DynamoDB) และรันก่อนสร้างคำตอบ → turn 500 ผู้สูงอายุไม่ได้ยิน 1669 · LINE retry อาจหน่วงคำตอบ > 1 นาที | ร้ายแรง | ส่งการ์ดใน background thread และกัน error ไม่ให้ขวางคำตอบ | ✅ |
| E9 | backend/app/ai/agentcore.py:47 · agent tools.py:237,249 | ค่า `urgent` ที่ agent ตั้ง (flag_urgent) ไม่ถูกอ่าน · tool ตอบโมเดลว่า "ส่งถึงลูกหลานแล้ว" ทั้งที่ไม่ได้ส่ง → อันตรายที่กฎไม่เจอ ไม่มีการ์ดระหว่างสาย | ร้ายแรง | อ่าน `urgent` จาก agent แล้ว `raise_alert` · แก้ข้อความ tool ไม่ให้อ้างว่าส่งแล้ว | ✅ |
| E10 | backend/app/domain/red_flags.py:16-98 | คำอันตรายที่หลุด: "หายใจไม่ได้", "หายใจไม่ค่อยออก", "แขนขาไม่มีแรง", "เจ็บที่หน้าอก", "พูดไม่ค่อยชัด", "บ่อยากอยู่" | ร้ายแรง | เพิ่มคำ + test | ✅ |
| E11 | agent tools.py:28-30, 222 | `detect_urgent` ของ agent มีแค่ 10 คำ ไม่มีคำถิ่น (backend บังคับ 1669 ทับให้แล้ว) | สำคัญ | ใช้รายการคำเดียวกับ backend หรือ backend ส่ง flag ให้ | ⏳ |
| E12 | red_flags.py:126 | "ล้ม" เฉย ๆ เป็นเหลือง (ไม่บังคับ 1669 ไม่มีการ์ดระหว่างสาย) แต่ product.md บอก "ล้ม" = เร่งด่วน | สำคัญ | ทีมตัดสินใจ | ✅ (2 ธ.ค.) "ล้ม" = เหลือง + น้องหลานถามต่อทันที (บังคับในโค้ด) · คำตอบ ลุกไม่ได้/กระแทก/เจ็บมาก/เลือดออก = แดง + 1669 · eval 3 ชุดใหม่ |
| E13 | frontend/src/components/demo/DemoRunner.tsx:500, 566 | `/demo` โหมดเสียงและ AI คุยเองไม่ส่ง `call_id` → ไม่มีการ์ดแดงระหว่างสาย | สำคัญ | ส่ง call_id ต่อสาย | ✅ |
| E14 | DemoRunner.tsx:710 | `/demo` โหมดพิมพ์/เล่นบทไม่เรียก backend ระหว่างสาย → ไม่มี 1669 อัตโนมัติ (ผู้นำเสนอพิมพ์บท AI เอง) | สำคัญ | แสดงคำเตือนหรือเรียก alert ต่อบรรทัด | ⏳ |
| E15 | alerts.py:131 | 1 การ์ดแดงต่อสาย: เรื่องทำร้ายตัวเองหลังเจ็บหน้าอกไม่มีการ์ด 1323 · push ล้มไม่ retry | สำคัญ | dedupe ด้วย (call, self_harm) + retry เมื่อส่งไม่สำเร็จ | ✅ (retry + การ์ดแยกสำหรับ self-harm) |
| E16 | red_flags.py:224-227 | คำอันตรายถูกตัดข้าม 2 ท่อนของ STT ("ยายเจ็บ" / "หน้าอกมาก") | สำคัญ | เช็ก 2 ประโยคล่าสุดต่อกันด้วย | ✅ |
| E17 | live_call.py:459 | ตัด `text[:MAX_TEXT]` หลังเติม 1669 → 1669 หายจาก transcript ได้ | สำคัญ | ตัดก่อนเติม | ✅ (1669 อยู่หน้าแล้ว) |
| E18 | live_call.py:318, 455, 502 | เช็กแค่ว่ามี "1669" ในข้อความ (เช่น "ยังไม่ต้องโทร 1669" ก็ผ่าน) | สำคัญ | ใช้ประโยค 1669 ตายตัวเสมอ | ✅ |
| E19 | CallScreen.tsx:233 | TTS ล่ม: ประโยค 1669 ขึ้นจอแค่ไม่กี่วินาที | เล็กน้อย | แถบ 1669/1323 ค้างบนจอหลังเจอคำอันตราย | ⏳ |
- ตรวจแล้วปลอดภัย: `one_question` ไม่ตัดหลังคำอันตราย · stream หลุดฝั่ง server ยังเติม 1669 · "ำ" รวมตัวแล้ว · analyzer ยกระดับได้อย่างเดียว · การ์ดแดงหลังวางสายไปเสมอเมื่อแดง · `/family/call` ส่ง call_id

## 3. ผลจากการ merge
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| M1 | frontend/tests/e2e/call-no-filler.spec.ts:96 | เทสจาก branch Hermes (ไม่มีคำคั่น) merge มาแต่ขัดกับ F1 (มีคำคั่น) → fail บน main | สำคัญ | ไม่นับคำคั่น/คำรับในเทส | ✅ |
| M2 | frontend/src/components/demo/DemoRunner.tsx:633-637 | merge ทำคำคั่นตอนเปิดสายของ `/demo` (F1) หาย เหลือเงียบได้ถึง 3.5 วิ | สำคัญ | ใส่คืนแบบเดียวกับ `/call` | ✅ |
| M3 | CallScreen.tsx:528, 591-593 | comment จาก branch ไม่ตรงกับโค้ด (คำคั่น) | เล็กน้อย | แก้ comment | ✅ |
| M4 | docs/PROGRESS.md:371 | "ติดปัญหา" ยังบอกว่า branch ยังไม่ merge | เล็กน้อย | ปิดข้อนั้น | ✅ |
| M5 | frontend/src/lib/api.ts:257 (`runLiveTurn`, `runElderTurn`) | ไม่ส่ง `asr_confidence` ในทางสำรอง (ไม่ใช่ของที่ merge ทำหาย) | เล็กน้อย | เพิ่มถ้าต้องการ | ⏳ |
| M6 | branch `codecommit/deploy/aws` | มีไฟล์ที่มี AWS account ID (`aws-targets.json`, `deployed-state.json`) | เล็กน้อย | ห้าม merge/push ไป GitHub · ลบ branch หลังมายมิ้นอนุมัติ | ✅ (2 ธ.ค.) ตรวจแล้ว main มีครบ (3 ไฟล์ที่ไม่มีถูกลบโดยตั้งใจ) ไม่มี trigger/pipeline อ้างถึง → ลบ branch แล้ว (commit สุดท้าย `d6b140c`) |
- ไม่พบโค้ดซ้ำ · `call_guide.py` กับ agent `guide.py` ตรรกะตรงกัน · ฟีเจอร์ของทั้งสองฝั่งที่ระบุอยู่ครบ (ตรวจทีละไฟล์)
- branch ที่ยังไม่ merge: `deploy/aws` ไม่ต้องใช้ (main ใหม่กว่า) · `feature/agentcore-dialect-v6` งานเฟส 6 รอคลังคำ 2 ธ.ค. merge ได้ไม่ชน · `backup/main-before-sync` ไม่ต้องใช้ (อยู่ใน main แล้ว)

## 4. Error handling
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| R1 | backend/app/services/calls.py:183 | บันทึกสายก่อนส่งการ์ด ถ้าส่ง LINE ล้มทุกคน ส่งซ้ำด้วย call_id เดิมได้ `duplicate` → การ์ดไม่ไปเลย | ร้ายแรง | ตอนได้ duplicate ส่งการ์ดที่ยังไม่สำเร็จซ้ำ | ✅ |
| R2 | alerts.py:131 | (= E15) การ์ดแดงระหว่างสายล้ม ไม่ retry | ร้ายแรง | retry เมื่อยังไม่สำเร็จ | ✅ |
| R3 | routers/demo.py:387 | (= E8) | ร้ายแรง | | ✅ |
| R4 | agent tools.py · agentcore.py:198 | (= E9) | ร้ายแรง | | ✅ |
| R5 | live_call.py:307,413 | (= E2) | ร้ายแรง | | ✅ |
| R6 | backend/app/line_client.py:27 · calls.py:275 · alerts.py:150,155 | retry key ไม่มีบทบาทผู้รับ: LINE เดียวเป็นทั้งลูกหลานและ อสม. → การ์ดที่สองโดน 409 หายเงียบแต่ log ว่าสำเร็จ | สำคัญ | ใส่บทบาทใน key_seed | ✅ |
| R7 | calls.py:223 | การ์ดแดงระหว่างสาย + การ์ดแดงหลังวางสาย = 2 ใบต่อสาย | สำคัญ | ส่งแบบ "สรุปหลังวางสาย" หรือข้าม | ✅ (2 ธ.ค.) 1 การ์ดต่อหมวดอันตรายต่อสาย (หมวดเดิมไม่ส่งซ้ำ) · การ์ดหลังวางสายมี "เรื่องที่พบระหว่างสาย" ทุกหมวด |
| R8 | line_webhook.py:129 | `notify_osm` ตอบ "แจ้งแล้ว" แม้ไม่ได้ส่ง และส่งล้มไม่ retry | สำคัญ | ตอบตามผลจริง ล้มแล้วล้างเครื่องหมาย | ✅ |
| R9 | routers/elder.py:36 · demo `limit_demo` | จำกัด 30 ครั้ง/นาทีนับทุก request (รวม TTS) → 429 ตอนวางสาย สรุปไม่ส่ง | สำคัญ | ไม่นับ `/calls` | ✅ |
| R10 | CallScreen.tsx:291 | ปิดหน้า LIFF กลางสาย ไม่มีการส่งสรุป | สำคัญ | `pagehide` + sendBeacon | ⏳ (`components/call/*`) |
| R11 | frontend/src/lib/api.ts:103 | fetch ไป backend ไม่มี timeout | สำคัญ | `AbortSignal.timeout` | ⏳ ข้าม (2 ธ.ค.): `api.ts` ผูกกับ next/headers ยังไม่มี test คุม |
| R12 | repo/dynamo.py:80 · alerts.py:97 | boto3 timeout ค่าเริ่มต้น 60 วิ | สำคัญ | ตั้ง timeout สั้น | ✅ (2 ธ.ค.) DynamoDB connect 3 วิ / read 10 วิ · Scheduler 3/5 วิ + test |
| R13 | calls.py:195 · memory.py:220 | เขียนความจำล้มไม่มี metric ไม่ retry | สำคัญ | metric + retry | ⏳ |
| R14 | ai/memory.py:243, 303, 326 | ตัวนับรวม facts/preferences, `forget_all` ไม่ paginate ไม่ล้าง cache | สำคัญ | แยก limit, paginate, ล้าง cache | ⏳ |
| R15 | memory.py · routers/family.py | ไม่มี endpoint ถอน consent (ลบความจำ + transcript) | สำคัญ | เพิ่ม | ⏳ |
| R16 | live_call.py:433-444 | หยุดอ่าน stream หลังคำถามแรก ไม่เห็น `done` (end/urgent) | เล็กน้อย | อ่านต่อจนจบแต่ไม่พูด | ✅ (อ่านจนจบเพื่อเอา urgent) |
| R17 | line_webhook.py:155 | รหัส อสม. ไม่เช็กหมดอายุ | เล็กน้อย | | ⏳ |
| R18 | line_client.py:75 | `verify_id_token` กลืน error ไม่ log | เล็กน้อย | | ⏳ |
| R19 | alerts.py:155 · webhook ack | read-modify-write อาจเขียนทับกัน | เล็กน้อย | update_item มีเงื่อนไข | ⏳ |
| R20 | CallScreen.tsx:284 | 409 "ส่งแล้ว" แสดงเป็น error | เล็กน้อย | ถือว่าสำเร็จ | ⏳ |
| R21 | voice.ts, bargeIn.ts, useSpeech.ts, CallScreen.tsx | `.catch(() => {})` ไม่นับ | เล็กน้อย | | ⏳ |

## 5. ค่า hardcode / โค้ดที่ไม่ได้ใช้ / env
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| H1 | frontend/src/app/demo/transcribe/route.ts · api.ts `transcribeDemo` | เรียก `/v1/demo/transcribe` ที่ไม่มีแล้ว ไม่มีใครใช้ | สำคัญ | ลบ | ✅ |
| H2 | routers/demo.py:484 | reset ผูก LINE ผู้นำเสนอกับยายสำลีใน production ด้วย (deps ข้ามใน production) | สำคัญ | ตั้งใจให้เดโมใช้ได้หลังรีเซ็ต (DEMO-SCRIPT) → แก้ comment ให้ตรง | ✅ (comment) |
| H3 | infra/deploy/app.yaml:18 | คำอธิบาย `LineToUserIds` ยังบอกว่าเป็นทางสำรองการ์ดลูกหลาน (ตัดแล้ว 1 ธ.ค.) | สำคัญ | แก้คำอธิบาย | ✅ |
| H4 | app.yaml:249,273,274 | DEMO_MODE/SEED_DEMO hardcode "true" | สำคัญ | ทำเป็นพารามิเตอร์ | ⏳ (เปลี่ยน template) |
| H5 | agent agent.py:25-26 · memory.py:17 | model id/region hardcode | สำคัญ | อ่าน env | ⏳ |
| H6 | config.py vs app.yaml | RETAIN_TRANSCRIPT_DAYS (=0 → อสม. อ่านบทสนทนาย้อนหลังไม่ได้บน production), TTS_VOICE_PRESETS, ฯลฯ ไม่ได้ตั้ง | เล็กน้อย | ตั้งหรือระบุว่าใช้ค่าเริ่มต้น | ⏳ |
| H7 | backend/.env.example | ไม่มี TRANSCRIBE_VOCABULARY, MAX_CALL_SEC | เล็กน้อย | เพิ่มชื่อ | ✅ |
| H8 | routers/osm.py:199 · api.ts `getFollowUps` | GET followups ไม่มีหน้าไหนใช้ | เล็กน้อย | ลบ | ✖ ไม่ลบ: ตรวจแล้ว `/dashboard/elders/[id]` ใช้ `getFollowUps` อยู่ (รีวิวผิด) |
| H9 | infra/deploy_aws.py | สคริปต์ deploy App Runner เก่า ไม่ได้ใช้ | เล็กน้อย | ลบ | ✅ |
| H10 | deps.py:58 ฯลฯ | เบอร์เดโม `0812345678` ซ้ำหลายที่ | เล็กน้อย | ใช้ค่าคงที่เดียว | ⏳ |
| H11 | routers/demo.py:1 · agent agent.py:20 | docstring ผิด (demo "never in production", เสียง "female") | เล็กน้อย | แก้ docstring | ✅ demo.py · ⏳ agent.py (ไม่แตะ prompt/agent เกินจำเป็น) |
| - | (รีวิวเสนอลบ AWS_DEFAULT_REGION) | **ไม่ลบ**: boto3 อ่าน `AWS_DEFAULT_REGION` จริง | — | — | — |
- ไม่มี TODO/FIXME ค้าง · `agent_postpal.py` เก็บไว้ (structure.md ใช้เป็น setup test ของ bootcamp)

## 6. Test
| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ที่เสนอ | สถานะ |
|---|---|---|---|---|---|
| T1 | (ไม่มี test) | บังคับ 1323 ในสายสด | ร้ายแรง | เพิ่ม | ✅ |
| T2 | (ไม่มี test) | push LINE ล้มแล้วส่งซ้ำ, LINE เดียวเป็นสองบทบาท | ร้ายแรง | เพิ่ม | ✅ |
| T3 | (ไม่มี test) | urgent จาก agent, `raise_alert` error ไม่ขวาง 1669 | ร้ายแรง | เพิ่ม | ✅ |
| T4 | infra/deploy/escalation.yaml:55 | Lambda ส่งต่อ รพ.สต. ไม่มี test | สำคัญ | moto test | ⏳ |
| T5 | (ไม่มี test) | การ์ดแดงซ้ำต่อสาย, notify_osm ล้ม, ถอน consent, limiter ผู้สูงอายุ, ring ซ้ำ | สำคัญ | เพิ่ม | บางส่วน ✅ (การ์ดแดงซ้ำ/self-harm, notify_osm ล้ม, consent (1), limiter /calls) · ⏳ ring ซ้ำ |
| T6 | frontend/tests/e2e/screens.spec.ts:148 | `expect(true).toBe(true)` (เป็นสคริปต์รายงาน) | สำคัญ | ระบุว่าเป็นรายงาน + assert ไม่ล้นจอแนวนอน | ✅ |
| T7 | family-call / family-dashboard / call-no-filler spec | `test.skip` ถ้าไม่มี env | สำคัญ | สคริปต์รัน e2e ตั้ง env ให้ครบ | ⏳ |
| T8 | backend/tests/test_health.py:43 | env รั่วเข้า Settings ทำให้ fail บางครั้ง | เล็กน้อย | monkeypatch.delenv | ⏳ |
| T9 | (ไม่มี test) | postback ซ้ำ (isRedelivery), hang-up race | เล็กน้อย | เพิ่ม | ⏳ |
| T10 | backend/tests/test_memory.py:178 | `StubMemory` ให้ทุก record เวลาเดียวกัน (`datetime.now`) ลำดับ story จึงสลับได้ → fail บางครั้ง (เจอระหว่างรอบนี้) | เล็กน้อย | ใส่ `days_ago` ต่างกันใน test | ✅ (2 ธ.ค.) ให้แต่ละ record อายุต่างกัน · รัน 10 รอบผ่านทุกรอบ |

## การแก้ไขรอบนี้ (1 ธ.ค.)
| commit | เรื่อง |
|---|---|
| `3349e68` | backend: E1 ปฏิเสธนับเฉพาะต้นประโยค · E10 คำอันตรายเพิ่ม · E2/E3/E4/E5/E16/E17/E18 บังคับ 1669+1323 ทุกเส้นทาง พูดก่อน ไม่วางสาย · R1/R2/R6 ส่งการ์ดซ้ำเมื่อล้ม · E15 การ์ด self-harm แยก · E9 agent ตั้ง urgent → การ์ดแดง · E8 การ์ดไม่ขวางคำตอบ · S8 consent (1) · R9 · S5 · R8 · H1 H2 H3 H7 H9 H11 |
| `5652cd5` | frontend + agent: S1 reset เฉพาะ อสม. เดโม · E13 · M2 · E6 พูดแทรกไม่ตัด 1669/1323 · M1 M3 T6 · E9 ข้อความ tool |
| `b18a87b` | S1 (ต่อ) login limiter นับเฉพาะรหัสผิด · M1 (ต่อ) |

สรุป: พบ 81 ข้อ (ร้ายแรง 20 · สำคัญ 36 · เล็กน้อย 25)
- ร้ายแรง: แก้ 18 · เหลือ S2 (❓ รอมายมิ้น) และ E7 (⏳ เสียงที่พูดแทรกไม่ถูกถอดความ ต้องแก้ `components/call/*` ซึ่งมายมิ้นจะแก้ UX ต่อ)
- สำคัญ: แก้ 16 + บางส่วน 1 · ที่เหลือแก้ข้ามหลายไฟล์หรือไม่มี test คุม จึงยังไม่แก้ตามกติกาของรอบนี้
- เล็กน้อย: จดไว้ (แก้ที่เป็นการลบโค้ด/แก้ comment 6 ข้อ)
- รอตัดสินใจ: S2 รหัสบัญชีเดโม · E12 "ล้ม" เฉย ๆ ควรเป็นแดงไหม · M6 ลบ branch `codecommit/deploy/aws` · R7 การ์ดแดงซ้อนต่อสาย
## รีวิวงาน b23 ของ Hermes ก่อน deploy b24 (2 ธ.ค.)

ขอบเขต: `45bda10..a46e2e4` (ความจำ 30 วัน `ai/memory_notes.py`, คิวติดตามของ อสม.) หลัง merge `codecommit/main` เข้า main

| # | ไฟล์:บรรทัด | ปัญหา | ระดับ | วิธีแก้ | สถานะ |
|---|---|---|---|---|---|
| B1 | backend/scripts/delete_tester.py:59 | "ลบข้อมูลผู้ทดสอบคำสั่งเดียว" เรียกแค่ `memory.forget_all` ซึ่งไม่ถึง namespace ของ rolling notes (`/elders/<sha256>/rolling-v1/`) → โน้ตของผู้ทดสอบค้างใน AgentCore ได้ถึง 31 วันหลังลบ (ขัด PDPA / §00.2 "ถอน consent แล้วลบความจำทั้งหมด") | ร้ายแรง | เรียก `RollingNotes.forget` ก่อน `clear_demo` | ✅ |
| B2 | backend/app/routers/demo.py `reset` | ผู้สูงอายุเดโมใช้ id คงที่ `clear_demo` ลบ policy ใน DynamoDB แต่ไม่ลบโน้ตใน AgentCore → หลังรีเซ็ต น้องหลานหยิบเรื่องจากรอบเดโมก่อนมาพูด | สำคัญ | `rolling.forget` ทุกคนของ อสม. เดโมก่อน `clear_demo` (error ไม่ขวางรีเซ็ต) + test `test_demo_reset_forgets_rolling_notes` | ✅ |
| B3 | (ยังไม่มี endpoint) | ยังไม่มีทางถอน consent (1) ของผู้สูงอายุ (§16) · ตอนนี้ไม่มี consent → ไม่บันทึก/ไม่หยิบ/ไม่แสดง แต่โน้ตเก่ายังอยู่จนหมดอายุ 31 วัน | สำคัญ | เมื่อทำ endpoint ถอน consent ต้องเรียก `rolling.forget` + `memory.forget_all` | ⏳ |
| B4 | backend/app/routers/family.py:96,109 | ปุ่มลบความจำตอบ 404 ถ้า `deps.memory` เป็น None แม้มี `deps.rolling` (production ตั้งทั้งคู่ จึงไม่กระทบตอนนี้) | เล็กน้อย | เช็ก `deps.memory is None and deps.rolling is None` | ⏳ |
| B5 | frontend/tests/e2e/osm-tools.spec.ts:45 | เทสคิวติดตามต้องใช้ backend ทดสอบเฉพาะที่ตั้ง `change_suggests_yellow` (FakeAnalyzer ไม่ตั้ง) จึง skip ในชุดปกติ · ถ้าตั้ง `E2E_FOLLOWUP_CALLS_TOKEN` กับ backend ธรรมดาจะ fail และทิ้งข้อมูลค้างให้ `screens` ล้นจอ | เล็กน้อย | ให้ FakeAnalyzer ตั้งค่าจากคำทดสอบ หรือจดวิธีรันไว้ | ⏳ |

ผ่าน (ไม่ต้องแก้):
- **consent (1) ทุกจุด:** บันทึก (`calls.py` เช็กซ้ำจาก repo ก่อนเขียน), หยิบ (`recall`), แสดงใน `/family/memories`, warm, สายสด, และ fallback ไม่ดึงหัวข้อเก่าที่ไม่ผ่านตัวกรองกลับมา
- **ไม่เก็บ 2Q/9Q เลขบัญชี ที่อยู่:** โน้ตเป็นหัวข้อจากรายการคงที่ 8 หัวข้อ (`RULES`) ไม่เก็บถ้อยคำจริง · บรรทัดที่มีตัวเลข บัญชี เบอร์ ที่อยู่ โรค ยา 2q/9q เศร้า ทำร้าย ถูกตัดทิ้ง · เก็บเฉพาะสายเขียว ฟังชัด AI สรุปสำเร็จ
- **ลูกหลานดูและลบได้:** `/family/memories` อ่านโน้ต · ลบทีละเรื่องลบทั้งหัวข้อ + ตั้งเส้นตัด (กันสายที่สรุปช้ามาเขียนทับ) · "ลบทั้งหมด" ลบทั้งโน้ตและความจำเดิม
- **≤ 2 เรื่องต่อสาย:** `recall` ตัด `[:2]` หลังตัดซ้ำ และกรองหน้าต่าง 30 วัน
- **namespace แยกคน:** sha256 ของ `elder_id` ทำให้ id แปลก ๆ ขยายการอ่านไม่ได้
- **คิวติดตาม อสม.:** อ่านและเปลี่ยนสถานะผ่าน `dash.owned_elder` (ต้องเป็น อสม. ที่ดูแล + consent (3)) อสม. คนอื่นได้ 404 · เขียนคิวเฉพาะเมื่อมี consent (1)+(3) ไม่ใช่แดง/2Q/self-harm · เปลี่ยนสถานะแบบ conditional กันกดซ้อน

เทสหลังแก้: backend ruff · mypy (app) · pytest 374 ผ่าน · frontend tsc · eslint · vitest 92 · build · Playwright 21 ผ่าน 1 skip (B5)


## รอบคืนวันที่ 2 ธ.ค. (ทำต่อหลัง b24 ตามรายการของมายมิ้น)

| เรื่อง | ไฟล์หลัก | test |
|---|---|---|
| E7 เสียงพูดแทรก | `components/call/bargeIn.ts` (`HeldAudio`), `components/demo/useSpeech.ts` (`listen(preroll)`), `CallScreen.tsx` | vitest `barge-in`, `useSpeech` (preroll) · pytest `test_barge_in_words_reach_the_rules_1669_and_red_card` |
| R7 การ์ดแดงต่อหมวด | `services/alerts.py`, `domain/models.py` (`UrgentAlert.sent`), `domain/line_cards.py` (`red_kinds`) | `test_one_red_card_per_kind_and_the_after_call_card_names_them_all` |
| E12 ล้ม | `domain/red_flags.py` (`FALL_ANSWER_TERMS`, `fall_since_ai`), `ai/live_call.py` (`fall_check`) | `tests/test_fall_check.py` · eval `yellow-fall-checked`, `red-fall-answer-cant-get-up`, `red-fall-cant-stand-central` |
| S2 รหัสเดโม | `config.py`, `repo/seed.py` (`ensure_demo_password`), `infra/deploy/app.yaml` (`DemoOsmPassword`) | `tests/test_demo_password.py` |
| T10 | `tests/test_memory.py` | รัน 10 รอบ |
| UI | `ElderTable.tsx` (ลิงก์ชื่อสูง 44px), `osm/OsmTools.tsx` (ช่องบันทึกเต็มกว้าง ปุ่มห่างขึ้น) | Playwright screens |
| S3 S4 R12 | `lib/clientIp.ts`, `services/line_webhook.py`, `repo/dynamo.py`, `services/alerts.py` | vitest `client-ip` · pytest S4, R12 |

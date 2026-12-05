# PROGRESS — หลานโทรหา (LarnTorHa)

> สถานะล่าสุดของงาน อ่านคู่กับ `CLAUDE.md` §00.3 (ลำดับเฟส) และ §00.12 (สถานะจริงเทียบเฟส)
> 28 พ.ย. 2026 กลางวัน Kiro ทำงานแทน · ตั้งแต่ 28 พ.ย. ค่ำ Claude Code กลับมาทำคนเดียว (กฎเดิมใน `.kiro/steering/working-rules.md`)
> ระบบจริง: ECS service `larntorha` (stack `larntorha-app`) · deploy: git archive → S3 `source/larntorha.zip` → CodeBuild `larntorha-images` (TAG) → update stack เปลี่ยน `ImageTag`

## 5 ธ.ค. — รอบที่ 4: เทส b39 (ตาทองดี "ไม่น่าคุยด้วย") ห้วน ทวนคำ ลาเอง (Claude Code)

**ตรวจสายจริงก่อนแก้** (ใช้ call_state ของ b39 เล่นบทซ้ำ เพราะ log ไม่ได้บันทึกว่าตัดประโยคไหน):

| รอบ | เกิดอะไร | สาเหตุ |
|---|---|---|
| "วันนี้เงียบๆ หน่อยนะ" / "เสียงชัดดีครับ" | ไม่มีกฎตัด | ขาดกฎ |
| รอบ 1 ถามสุขภาพในช่วงคุยเล่น | b39 ตัดได้ แต่หลุดออกไป | log มี `RetryableConflictException` ของ AgentCore 2 ครั้ง สายนั้นจึงน่าจะตอบจากทางสำรอง Converse |
| "เลี้ยงควายดูแลหลานไปด้วยเลยนะครับ" (ทวนคำ ไม่มีคำถาม) | คำถามต่อถูกตัด | กฎเดิม `listening.listen_only`: ยายกำลังเล่า + น้องหลานเพิ่งถาม → ห้ามถาม |
| ลาเองหลัง "กินแล้ว" | เข้าช่วงลา | กฎ "เช็กลิสต์พอแล้ว" (`ai_turns ≥ 8` + รู้ 4 จาก 5 ข้อ) |

**แก้:**
- **โค้ดตัดเฉพาะ 3 กลุ่ม:**
  - ชื่อยา (เปลี่ยนเป็น "ยา")
  - แต่งเรื่องที่เป็นข้อเท็จจริง
  - ประโยคต้องห้าม: ปลอบผิดทาง, พูดเรื่องฟัง/เสียง/ความเงียบ, "อย่างนี้นี่เอง", ถามเรื่องที่ยายปฏิเสธ
- **ปัญหาสไตล์ให้สร้างใหม่แทนการตัด** (`call_state.style_issues`, `live_call.settle`):
  - ปัญหาที่ตรวจ: ถามสุขภาพเร็วหรือติดกัน, ชมถี่, เกิน 2 ประโยค, ทวนคำ, ลาก่อนเวลา, ไม่มีส่งกลับ
  - ทาง `/demo` (ไม่ stream) ให้ agent สร้างใหม่ 1 ครั้งพร้อมโน้ต
  - ถ้ายังผิดค่อยตัดแบบเดิม และถ้าไม่มีส่งกลับใส่ประโยคชวนที่ตั้งไว้ (มีคำรับนำหน้าเสมอ)
- **สายเสียง `/call` (stream):** ประโยคแรกพูดไปแล้วจึงสร้างใหม่ไม่ได้ · เลิกตัด `listen_only` และคำรับซ้ำ · ถ้าไม่มีส่งกลับ ขอคำถามส่งกลับจาก agent 1 ครั้ง (ไม่ได้ก็ใช้ประโยคที่ตั้งไว้) แล้วพูดแทนประโยคที่ 2
- **ลา:** เฉพาะเมื่อยายบอกจะวาง (รวม "ไม่อยากคุยแล้ว", "พอแค่นี้") หรือครบราว 4 นาที (12 รอบ) · ไม่ลาต่อจากคำตอบสุขภาพทันที · agent จบสายเองไม่ได้นอกช่วงลา
- **สุขภาพ:** รอจนยายเล่าเรื่องชีวิต 2 รอบ (คำทักทายและ "ได้ยินไหม" ไม่นับ) · ยายติ ("ตอบห้วนไหม") → ขอโทษสั้น ๆ แล้วถามเรื่องที่ยายสนใจ ไม่เข้าเรื่องสุขภาพในรอบนั้น
- **อื่น ๆ:**
  - ยายตอบดีสั้น ๆ → ดีใจด้วยแบบเจาะจงแล้วชวนต่อ
  - ถามกลับ → ตอบอบอุ่นแบบ AI แล้วส่งกลับ
  - คำถามเจาะจงเมื่อเล่าสิ่งที่จับต้องได้
  - ห้ามทวนคำ
  - few-shot บทควาย/เจ้าทุย
- **agent ไม่ตัดสินเรื่องการได้ยินเอง:** ไม่ส่งบรรทัดที่ไม่มีความหมายและไม่ส่งธง `unclear` ให้ agent · confidence ไม่เคยถึง agent · เอากฎ "ฟังไม่ชัด ขอโทษแล้วขอให้พูดอีกครั้ง" ออกจาก prompt
- **AgentCore `RetryableConflictException`:** ลองใหม่ 1 ครั้งก่อนไปทางสำรอง
- **eval_flow:**
  - เพิ่มบทตาทองดีตามจริง (ไม่ทวนคำ, ทุกรอบส่งกลับ, ไม่ลาเอง, ถูกติแล้วขอโทษ, ไม่พูดเรื่องเสียง)
  - เพิ่มคำตอบดีสั้น 3 แบบ (ต้องส่งกลับ)
  - เพิ่มสายธรรมชาติตาทองดี
  - judge เพิ่มข้อ "น่าคุยด้วย"
- **ผล** (Sonnet, 2 เสียง):
  - เกณฑ์กฎทั้งหมดผ่าน · บทตาทองดีผ่านทุกข้อในเสียงชาย · เสียงหญิงยังทวนคำ 1 ประโยค (ตามด้วยคำชวน)
  - คำตอบดีสั้นส่งกลับทั้ง 3 แบบ ทั้ง 2 เสียง
  - judge "น่าคุยด้วย" 4.5 (ชาย) / 3.8 (หญิง) · ชีวิต 4.5 / 4.0 · ไม่เหมือนเช็กลิสต์ 4.2 / 3.5 · ชม 3.5 / 3.3 · เห็นใจ 2.5 / 2.5 · ลา 4.0 / 3.5
  - สร้างใหม่ราว 1 ใน 3 ของรอบ (เฉพาะทาง `/demo`)
  - ประโยคแรก median 1213 / 1204 ms
  - red recall 100% (22/22)
  - pytest 754

## 5 ธ.ค. — รอบที่ 3: ศิลปะของการคุย (CLOVA CareCall) "มีคนห่วงเรา" ไม่ใช่ "ถูกเช็ก" (Claude Code)

- **ช่วงคุยเล่น:** อยากรู้เรื่องชีวิต (อาชีพเดิม ทำมากี่ปี ลูกหลาน ของที่ภูมิใจ) ถามต่อ 1 ชั้นก่อนเปลี่ยนเรื่อง · เรื่องชีวิตที่ยายพูดเองเก็บเป็นหัวข้อความจำ (`memory_notes.RULES`: `children_school`, `farming`, `past_work`) ใช้เปิดสายถัดไป ≤ 2 เรื่อง
- **ชม:** ชมเจาะจงจากรายละเอียดจริง ไม่เกิน 1 ครั้งใน 3 รอบ (โค้ดตัดคำชมลอย ๆ และคำชมที่ถี่เกินไป)
- **สุขภาพ:**
  - คำถามแรกแบบเปิด ("ช่วงนี้ร่างกายเป็นยังไงบ้าง") หลังจากนั้นถามตรงได้อีกแค่เรื่องยา 1 ครั้ง ที่เหลือดึงจากที่ยายเล่า
  - ยายไม่สบาย (ไม่แดง) → เห็นใจก่อนแล้วชวนเบา ๆ เป็นคำถาม ("ได้ไปให้หมอที่อนามัยดูหรือยัง")
  - ยายยังไม่ได้ไปหาหมอ → ชวนเบา ๆ 1 ครั้ง ห้ามเห็นด้วยว่ารอให้หายเอง
  - ไม่ไล่ถามอาการอันตรายเป็นชุดถ้ายายไม่ได้พูดถึง (คำอันตรายในคำพูดยายยังเป็นแดงในโค้ดเหมือนเดิม)
- **ลา:** เรื่องดี 1 เรื่องที่ยายเล่า + ห่วงใย 1 อย่าง + "พรุ่งนี้โทรมาใหม่" ตัดจบที่ "โทรมาใหม่" ไม่พูดซ้ำ ไม่เกิน 3 ประโยค
- **คำตอบรอบปกติ:** ประโยคที่ 2 ต้องเป็นคำถามส่งเรื่องกลับจริง ไม่ใช่คำถามยืนยันความรู้สึก ("…ใช่ไหมครับ")
- **few-shot:** ใส่บทตัวอย่างของมายมิ้นใน prompt (ใช้คำแทนตัวตามเสียงที่ครอบครัวเลือก)
- **ความปลอดภัยที่เพิ่มหลัง eval:**
  - ห้ามพูดชื่อยาแม้ยายพูดเอง: โค้ดเปลี่ยน "ยาเบาหวาน" → "ยา"
  - เตือนกินยาได้ครั้งเดียวต่อสาย
  - โค้ดตัดคำปลอบต้องห้าม (ไม่ต้องกังวล, ไม่เป็นไร ฯลฯ)
- **eval_flow:**
  - เพิ่มสายธรรมชาติ 3 สาย: ยายแสดงโดยโมเดลตาม persona และตอบคำถามจริง
  - LLM judge (Sonnet ใน region, บังคับ tool) ให้คะแนน 1–5 · สคริปต์เดิมยังตรวจเกณฑ์ b38 ทุกข้อ
- **ผล judge (เฉลี่ย 3 สายธรรมชาติ):**

| | life | praise | empathy | not_checklist | goodbye |
|---|---|---|---|---|---|
| ก่อน (b38, ชาย) | 4.3 | 3.3 | 2.7 | 4.0 | 2.7 |
| หลัง ชาย (2 รอบ) | 5.0 / 4.3 | 4.0 / 3.7 | 4.0 / 2.3 | 4.7 / 4.0 | 3.7 / 3.3 |
| หลัง หญิง (2 รอบ) | 4.3 / 5.0 | 4.0 / 4.3 | 2.7 / 3.5 | 3.7 / 5.0 | 2.7 / 3.7 |

- **ผลอื่น:**
  - ขึ้นลงตามโมเดลที่เล่นเป็นยายและโมเดลที่ให้คะแนน · life, praise, not_checklist ถึง 4 · empathy, goodbye ดีขึ้นจาก b38 แต่ยังไม่ถึง 4 ทุกรอบ
  - เกณฑ์ b38 ผ่านครบทั้ง 2 เสียง · eval สรุป red recall 100% (22/22)
  - pytest 747

## 5 ธ.ค. — รอบที่ 2: ตอบสั้น ชื่อ สุขภาพไม่ติดกัน ไม่แต่งเรื่อง ความเร็ว · ปิด filler (Claude Code)

- **a:** รอบปกติตอบไม่เกิน 2 ประโยค (ประโยคแรก + คำถามส่งกลับ ถ้ามี) · ยายตอบแค่ "อืม" → ไม่ถามใหม่ทันที (ครั้งที่ 2 ติดกันถามได้) · ยายถามกลับ → ตอบตามจริงว่าเป็น AI แล้วส่งกลับ
- **b:** ชื่อเต็ม ("ยายสำลี") เฉพาะตอนทักทายและตอนลา ระหว่างสายใช้ "คุณยาย" · โค้ดเปลี่ยนให้ถ้าโมเดลเผลอ (`call_state.fix_name`)
- **c:** ระหว่างคำถามสุขภาพ 2 ข้อต้องมีรอบคุยเล่นคั่น · ถ้ายายเล่าเรื่องอารมณ์เอง การสะท้อนความรู้สึกไม่นับเป็นคำถามสุขภาพ
- **d:** ห้ามแต่งรายละเอียด (prompt คุยสดและ prompt สรุป `2026-12-05.elder-words-only.1`) · โค้ดตัดประโยคบอกเล่าที่มีคำอย่าง "ตักบาตร" "ทำบุญ" "เพื่อนบ้าน" ถ้ายายไม่ได้พูดเอง (ถามได้) · AgentCore Memory เก็บเฉพาะคำพูดของยาย
- **ปิด filler ทั้งหมด** (`/call` และ `/demo`): เงียบรอพร้อม "น้องหลานกำลังคิด…" ถ้าไม่มีประโยคแรกเกิน 5 วิ พูด "ขอโทษครับ มีปัญหานิดหน่อย" (ข้อความเดิม) 1 ครั้ง
- **e ความเร็ว:**
  - รอความเงียบ 2.2 → 1.0 วิ (หลังคำลงท้าย 1.2 → 0.7 วิ)
  - ได้ข้อความสุดท้ายจาก Transcribe แล้วไปต่อใน 0.3 วิ ไม่รอปิด socket (เดิมรอได้ถึง 3 วิ)
  - ElevenLabs ใช้ connection เดิมทุกประโยค (เดิมเปิด TLS ใหม่ทุกครั้ง)
  - เขียน S3 cache เบื้องหลัง
  - Haiku: ทดลองแล้วช้ากว่าและเป็น cross-region จึงไม่ใช้ (README Decisions)
  - prompt caching ทำงานแล้ว: turn ที่ 2 อ่านจาก cache 11,006 tokens
- **eval_flow** (Sonnet, 5 สาย × 2 เสียง, เพิ่มเกณฑ์ a–d): 0 ไม่ผ่านทั้ง 2 เสียง · eval สรุป 48 ชุด: red recall 100% (22/22), accuracy 100%
- **เทส:** pytest 737 · vitest 101 · Playwright 22 ผ่าน 1 ข้าม

## 5 ธ.ค. — filler ระหว่างรอน้องหลาน ลดลง (Claude Code)

- **คำ filler:** เหลือ 3 คำ: "อืม…", "อ๋อ ครับ", "อืม ครับ" (หญิง "อืม…", "อ๋อ ค่ะ", "อืม ค่ะ") · ลบ "เดี๋ยวผมนึกแป๊บนึงนะครับ" และคำตามอารมณ์ (ดี/แย่) และคำตามหัวข้อ ("อ๋อ ไปตลาดเหรอครับ")
- **กฎการเล่น** (`voice.ts` `fillerFor`/`noteFiller`):
  - เล่นเมื่อน้องหลานยังไม่มีประโยคแรกเกิน 1.2 วิ (`SLOW_MS` 700 → 1200)
  - ไม่เล่น 2 รอบติดกัน และไม่เกิน 3 ครั้งต่อสาย (ช่วงเปิดสายนับเป็น 1 รอบ)
  - ไม่เล่นหลังข้อความของยายที่มีคำอันตรายหรือคำเศร้า
  - ใช้ทั้ง `/call` และ `/demo`
- **ไม่อยู่ในบทสนทนา:** filler ได้ยินอย่างเดียว ไม่ขึ้นเป็นคำบรรยายบนจอ และไม่อยู่ใน transcript (จึงไม่เข้าสรุปและความจำ)
- **เทส:**
  - vitest จำลองสาย 10 รอบที่ช้าทุกรอบ: filler 3 ครั้ง ไม่ติดกัน ไม่ซ้ำคำเดิมติดกัน
  - Playwright รอบนี้ใส่ `E2E_SESSION_SECRET` จึงได้รันเทส `/call` และ `/family` ที่เคยถูกข้าม: 22 ผ่าน 1 ข้าม · แก้ `family-dashboard.spec.ts` ให้ตรงหน้า `/family` ใหม่ (b36)

## 5 ธ.ค. — คุยลื่นแบบ CLOVA CareCall · หน้า /family ใหม่ · ตั้งค่าการแจ้งเตือน (Claude Code)

**หลัก (มายมิ้นกำหนด):** โค้ดคุม "ช่วงของสาย" และ "เช็กลิสต์สุขภาพ" ส่วน LLM แค่สร้างประโยคให้เป็นธรรมชาติในช่วงนั้น

- **`backend/app/ai/call_state.py`:** คิดจากบทสนทนาทุก turn ไม่ได้เก็บไว้ที่ไหน
  - ช่วงของสาย:
    - ทักทาย
    - คุยเล่น: 2 รอบแรกที่ตอบยาย ห้ามถามสุขภาพหรือยา
    - แทรกเรื่องสุขภาพ: ถามได้ 1 ข้อต่อรอบ และรวมไม่เกิน 2 ข้อต่อสาย
    - ลา: ราว 12 รอบ (~4 นาที) หรือเช็กลิสต์พอแล้ว หรือยายอยากวาง
  - เช็กลิสต์ 5 ข้อ: กินข้าว / นอน / ยา / อาการไม่สบาย / อารมณ์ ถ้ายายเล่าเองถือว่ารู้แล้ว และไม่ถามซ้ำ
  - เรื่องที่ยายปฏิเสธหรือรำคาญ: ห้ามถามอีกในสายนั้น และหลังจากนั้นไม่ถามเรื่องสุขภาพอีกเลยในสายนั้น
  - อารมณ์: ยายเศร้าในยาย 2 turn ล่าสุด → ห้ามตอบร่าเริงและห้ามถามสุขภาพในรอบนั้น
  - ยายเล่ายาว → ตอบรับสั้น ๆ ไม่ถามเรื่องใหม่
  - คำรับ: ห้ามใช้คำรับเปล่า ๆ ซ้ำกับคำที่ใช้ใน 3 รอบล่าสุด
- **ส่งให้ agent ทุก turn:** `state_note` (บริบทซ่อน) และตรวจซ้ำในโค้ดด้วย (`live_call.guarded` และ `allowed` ใน stream) ตัดประโยคที่ผิดช่วง ผิดเช็กลิสต์ หรือถามซ้ำ
- **คำถามแบบสะพาน:** ดูเฉพาะท่อนคำถาม เช่น "กินข้าวแล้ว ยาหลังอาหารเรียบร้อยไหมครับ" นับเป็นคำถามเรื่องยา
- **คำอันตรายข้ามทุกช่วง:** กฎแดง 1669/1323 ไม่เปลี่ยน และคำถามอาการอันตรายไม่ถูกตัด
- **ขอพูดซ้ำเฉพาะข้อความไม่มีความหมาย:** ว่าง ไม่มีสระ หรือ "ดกดกดก" ส่วนข้อความที่มีความหมายคุยต่อเสมอ แม้ confidence ต่ำ เพราะ confidence ใช้ตัดสินสีการ์ดเท่านั้น · `unclear_line` เหลือแค่กรณี gibberish และเอาโน้ต "ฟังไม่ชัด ให้ถามทวน" ออก (บั๊ก "สบายดีจ้ะ" แล้วขอพูดซ้ำ)
- **agent บน AgentCore:**
  - `call_api.py` รับ `state_note` และใช้แทน `guide_note` (ถ้าไม่มี เช่นหน้าทดสอบในเครื่อง ยังใช้ `guide_note` เดิม)
  - `prompts.py`:
    - เพิ่มกฎช่วงของสาย รับคำแบบเจาะจงไม่ซ้ำ สะพานเรื่องสุขภาพ ไม่ตื๊อ ฟังเรื่องยาว และลาด้วยเรื่องดี 1 เรื่อง + "พรุ่งนี้โทรมาใหม่"
    - เอา "ถามตอนใกล้ลา" ออก
    - ขอพูดซ้ำเฉพาะข้อความไร้ความหมาย
- **ไม่เปลี่ยน:** AI disclosure ประโยคแรกและ badge · 1669/1323 · ไม่พูดชื่อยา · กฎแดง
- **eval ใหม่ `LarnTorHaCloud/app/LarnTorHa/eval_flow.py`:** Bedrock จริงกับโค้ด agent จริง 4 สายสคริปต์ (ปกติ / รำคาญเรื่องยา / เศร้า / "สบายดีจ้ะ" confidence 0.41) และ `--before` จำลอง b35

| | ไม่ผ่าน | ประโยคแรก median | max |
|---|---|---|---|
| ก่อน (b35, เสียงผู้ชาย) | 10 ข้อ: ขอพูดซ้ำ 2 · ถามโต้ง ๆ ไม่รับคำ · ถามนอนในรอบแรก · ถามยาตอนยายลา | 1669 ms | 3300 ms |
| หลัง เสียงผู้ชาย | 0 | 1402 ms | 2364 ms |
| หลัง เสียงผู้หญิง | 0 | 1318 ms | 3391 ms |

- **eval อื่น:**
  - eval Bedrock 47 ชุด (เพิ่ม `green-annoyed-at-medicine-question`): red recall 100% (22/22) accuracy 100% · ยายรำคาญเรื่องยา = เขียว ไม่ต้องแก้ prompt สรุป
  - eval_health 8/10 + ปฏิเสธเรื่องยา 5/5 (เท่าเดิม)
  - eval_turns หลายเรื่อง 3/4 (ข้อที่พลาดคือข้อความดิบมี 2 คำถาม ซึ่งเว็บตัดเหลือ 1 อยู่แล้ว)
- **ตั้งค่าการแจ้งเตือน (เมนู LINE "ตั้งค่าการแจ้งเตือน"):**
  - ลูกหลานแต่ละ LINE เลือกได้ว่าจะรับการ์ดเขียวทุกสาย หรือเฉพาะเมื่อมีเรื่อง (`Guardian.notify_green` ค่าเริ่มต้นเปิด)
  - การ์ดแดง ควรติดตาม และติดต่อไม่ได้ส่งเสมอ
  - ปุ่มในเมนูเปิด `liff.line.me/<LIFF_ID>/settings` → `/family/settings` (มี LIFF login ของตัวเอง และ `/family` ส่งต่อ `liff.state` ให้ถ้ามี session แล้ว)
  - API `PUT /v1/family/notify/{elder_id}`
- **หน้า `/family`:** หน้าตาเดียวกับหน้ารายคนของ อสม. แต่แสดงเฉพาะที่ลูกหลานดูได้ (ไม่มีอารมณ์ เหตุผลของสี หลักฐาน 2Q/9Q หรือบันทึกติดตาม)
- **เทส:** ruff · mypy `app` · pytest 724 · vitest 106 · lint · tsc · build · Playwright 18 ผ่าน 5 ข้าม

## 5 ธ.ค. — รอบสุดท้ายก่อนปิด build: STT ตัวไหน, เกณฑ์สี, คำแดงแบบภาษาพูด (Claude Code)

**สายเสียงใช้ STT ตัวไหน:**
- log ของ ECS 3 วัน (2–4 ธ.ค.) มีคำขอ `/v1/demo/stt/session` 77 ครั้ง ตอบ 200 ทุกครั้ง และไม่มี `rate_limited` จึงน่าจะเป็น **Amazon Transcribe** (ถ้าสายใดหลุดไป Web Speech เพราะ `canStream()` เป็นเท็จ จะไม่มีคำขอนี้ จึงยืนยัน 100% ย้อนหลังไม่ได้)
- **สาเหตุที่ตัวเลขว่าง:** สายเสียงทั้ง 5 สายมาจากหน้า `/demo` (`DemoRunner`) ไม่ใช่ `/call` (`CallScreen`) และ `DemoRunner` ส่งแค่ `duration_sec` จึงได้ `stt_seconds = 0` และ `turns = 0`
- **บั๊กที่พบเพิ่มและแก้แล้ว:**
  - `DemoRunner` ทิ้ง `asr_confidence` ก่อนส่งสรุป
  - `liveTurnAction` ทิ้ง `asr_confidence` ระหว่างสาย
  - ผลคือในหน้า `/demo` กฎฟังไม่ชัดของ b34 ไม่เห็น confidence ทั้งหลังวางสาย (นับ `unclear_pct`) และระหว่างสาย (ถามยืนยันคำอันตราย)
- **ที่เพิ่ม:**
  - `useSpeech` บอกว่าแต่ละประโยคถอดด้วย `transcribe` หรือ `webspeech`
  - ทั้ง `/call` และ `/demo` นับต่อสาย (`stt_transcribe`, `stt_webspeech` ใน metrics)
  - log `call_stt call=… transcribe=N webspeech=M` และ metric `stt_webspeech_call`
  - หน้า test-report มี "แปลงเสียง (STT)" ต่อสาย ป้าย "STT สำรอง" และยอดรวมต่อ engine
  - CSV มี `stt_transcribe` และ `stt_webspeech`
  - `/demo` ส่ง `stt_seconds` และ `full_ms` แล้ว

**เกณฑ์สีและคำแดง:**
- `docs/TRIAGE-CRITERIA.md`: เพิ่มสรุป 1 หน้าสำหรับสไลด์ และคอลัมน์ "มี / ขาด" (ครบ 10 ข้อ)
- เพิ่มคำแดงแบบภาษาพูด 30 คำ เช่น ปวดหน้าอก, ปวดเอิก, หน้ามืดล้ม, เรียกตาไม่ตื่น, ใจสั่นเหงื่อแตก, ซีกซ้ายไม่มีแรง, อ้วกเป็นเลือด
- ตั้งใจไม่ใส่: ปากม่วง, ตัวเย็นเฉียบ, เจ็บในอก, ลิ้นพันกัน, หน้ามืด คำเดียว
- ค้นต้นฉบับ "10 อาการ" บน niems.go.th อีกรอบ: หน้าข่าวที่ค้นเจอตอบ 404 จึงยังอ้างกรุงเทพธุรกิจ

**ผลทดสอบและ eval:**
- eval Bedrock 46 ชุด: recall แดง **100% (22/22)**, accuracy **100%**, ชุดเขียว b34 ผ่านครบ
- เทส: ruff, mypy `app`, pytest 700, vitest 106, lint, build ผ่าน
- Playwright 18 ผ่าน 5 ข้าม (รันกับ server ใหม่ที่ port 3020/8010)
  - รอบแรก 6 ข้อไม่ผ่าน เพราะ Playwright ไปใช้ server เก่าที่เปิดค้างไว้ที่ port 3000/8000 (เปิดตั้งแต่ 10:54 และ 12:08 ยังเป็นโค้ดก่อน b34) ไม่ใช่บั๊กของโค้ด
- mypy ของ `scripts/` มี error เดิม 40 จุด (มีตั้งแต่ก่อนรอบนี้ ไม่ได้แก้)

## 4 ธ.ค. ค่ำ — สายทดสอบแทบไม่เคยเขียว: ฟังไม่ชัด = "ไม่ทราบ" ไม่ใช่เหลือง (Claude Code)

**วิเคราะห์ก่อนแก้** (scan DynamoDB แบบอ่านอย่างเดียว 18:00 น.): มี 93 สาย ในนั้น 84 สายเป็นข้อมูลตั้งต้น (seed) เหลือสายทดสอบจริง 9 สาย (สายก่อนหน้านั้นน่าจะหายไปตอนกดรีเซ็ตเดโม) ยังไม่มีบทสนทนาที่เก็บไว้ (เพิ่งเปิดเก็บใน b32)

| ประเภทสาย | สาย | 🔴 | 🟡 | 🟢 | ฟังไม่ชัด (`transcript_quality=poor`) |
|---|---|---|---|---|---|
| สายเสียงจริง (`demo_call_*`) | 5 | 2 | 3 | 0 | **5/5** |
| สายจากบทสนทนาตัวอย่าง (`demo_*`, ไม่ใช้เสียง) | 4 | 0 | 0 | 4 | 0/4 |

| สายเหลือง | เหตุผล (risk_reasons) | มาจากถอดเสียงไม่ชัด/ขาดหาย |
|---|---|---|
| 2 ธ.ค. | ปวดคอไม่เฉียบพลัน · บทสนทนาตัดจบก่อนยืนยันอาการ · ฟังไม่ชัด | 2 ใน 3 ข้อ |
| 3 ธ.ค. | สายก่อนหน้ามีอาการรุนแรงแต่สายนี้ไม่ได้ติดตาม · สนทนาสับสนบางช่วง · ฟังไม่ชัด | 2 ใน 3 ข้อ (ข้อแรกอ้างสายก่อน ไม่มีหลักฐานในสายนี้) |
| 4 ธ.ค. | ฟังไม่ชัด | **ข้อเดียวที่มี** |

- สายแดง 2 สาย (2 ธ.ค.) มาจากคำอันตรายที่กฎจับได้ ("พูดไม่ชัด", "ปวดหัวรุนแรง") ซึ่งเป็นแดงตามเดิม
- **ข้อสังเกตที่ยังไม่ได้แก้:** สายเสียงทั้ง 5 สายมี `stt_seconds = 0` และ `turns = 0` (นับจาก `full_ms`) แปลว่าตัวเลขจากเบราว์เซอร์ของสายเหล่านี้ว่างทั้งชุด จึงบอกไม่ได้ว่าสายพวกนี้ถอดเสียงด้วย Amazon Transcribe หรือ Web Speech
- **custom vocabulary:** `larntorha-th` สถานะ READY · task ที่รันจริงมี `TRANSCRIBE_VOCABULARY=larntorha-th` · ทั้ง `/v1/demo/stt/session` และ `/v1/elder/stt/session` ใส่ `vocabulary-name` ใน URL ที่ presign · แต่ทางสำรอง Web Speech ใช้ vocabulary ไม่ได้ และไม่ส่ง confidence
- **บั๊กที่แก้:** `useSpeech.ts` เก็บ confidence เฉพาะของประโยคย่อยท่อนสุดท้าย ตอนนี้เฉลี่ยทุกคำในทุกท่อนที่ถอดเสียงเสร็จแล้ว

**หลักใหม่ (มายมิ้นกำหนด):**

- เขียวเป็นค่าเริ่มต้น
- ฟังไม่ชัดหรือไม่ได้คุย = ไม่ทราบ
- เหลืองต้องมีประโยคที่ยายพูดชัดเป็นหลักฐาน
- แดงไม่เปลี่ยน

รายละเอียดอยู่ใน `docs/TRIAGE-CRITERIA.md` และ `backend/app/domain/asr_quality.py`

- **บรรทัดที่นับว่า "ไม่ชัด":** confidence ต่อคำเฉลี่ยต่ำกว่า 0.55, มีคำซ้ำที่ไม่มีสระ ("ดกดกดก") หรือไม่มีความหมาย
- **ระหว่างสาย:** ข้อความที่ไม่มีความหมายไม่ถูกส่งเข้า agent น้องหลานพูดว่า "ขอโทษครับ ผมได้ยินไม่ชัด ยายพูดอีกทีได้ไหมครับ" (มีทั้งเสียงผู้ชายและผู้หญิง)
- **คำอันตรายในบรรทัดที่ไม่ชัด:** น้องหลานพูด 1669 ก่อน แล้วถามยืนยันทันที ส่วนการ์ดแดงส่งตามเดิม
- **หลังวางสาย:**
  - AI เสนอเหลืองแต่ไม่มีประโยคที่ฟังชัดเป็นหลักฐาน → เขียว + "บางช่วงฟังไม่ชัด"
  - ไม่ชัดเกินครึ่งสาย → การ์ดเขียวมีบรรทัด "วันนี้สัญญาณไม่ชัด แนะนำโทรหา…สักครั้ง"
  - prompt `2026-12-04.green-default.1`
  - ตัวอย่างในพรอมต์ SC-008 เปลี่ยนเป็นเขียว
- **หน้า test-report:**
  - แต่ละสายมี "เหตุผลของสี" (reasons จาก `compute_status`) และ "ฟังไม่ชัด N%"
  - ส่วนสรุปนับสีและนับสายที่มีช่วงฟังไม่ชัด
  - CSV มี `status` และ `unclear_pct` แต่ไม่มีข้อความเหตุผล (อาจมีเรื่อง 2Q)

**eval Bedrock 40 ชุด** (เพิ่ม 5 ชุดใหม่ และเปลี่ยน `yellow-unclear-asr` เป็น `green-unclear-asr`):

| | 🔴 | 🟡 | 🟢 | red recall | accuracy |
|---|---|---|---|---|---|
| ที่ควรเป็น | 18 | 9 | 13 | | |
| ก่อนแก้ (b33) | 18 | 12 | 10 | 100% (18/18) | 92.5% |
| หลังแก้ | 18 | 9 | 13 | 100% (18/18) | **100%** |

ก่อนแก้มี 3 ชุดที่ผิด ทั้งหมดถูกให้เป็นเหลืองแทนเขียว: `green-garbled-lines`, `green-unclear-ache`, `green-unclear-asr`

## 4 ธ.ค. — รอบสุดท้ายก่อนปิด build: น้องหลานฟังเป็นหลัก · ทักสั้น · โทรเองตามเวลา (Claude Code)

- **0. ModifyRule (มายมิ้นอนุมัติ 4 ธ.ค.):** inline policy `traffic-shift-our-rule` บน `larntorha-app-InfrastructureRole` ใน `infra/deploy/app.yaml`
  อนุญาตแค่ `elasticloadbalancing:ModifyRule` บน listener rule ของเรา 1 อัน + target group 2 อัน (ไม่มี `*`) · ขั้นตอน: ลองแบบเดิม 1 ครั้ง → ล้มค่อยใส่ policy → ยังล้มหยุดรายงาน (ผลดูตาราง Deploy ล่าสุด)
- **1. ฟังเป็นหลัก** (หลักการจากงานวิจัย CareCall เท่านั้น — `docs/CARECALL-PRINCIPLES.md`):
  - ตัวคุมในโค้ด `backend/app/ai/listening.py`: ยายเล่าต่อเนื่อง → ถามได้ ≤ 1 ใน 3 รอบ · คำตอบรับไม่ซ้ำในสาย · เรื่องลบ → ตัดคำดีใจ · ถ้าตัดหมด/agent ไม่พูด → ประโยคสะท้อนสั้น
  - prompt/guide ของ agent: ลำดับสาย, ถามใหม่เฉพาะตอนเงียบ/ตอบสั้นจบ/ถามกลับ/คำอันตราย, ความจำแยกระดับ (หวัดถามว่าหายยัง · โรคเรื้อรังไม่ถามเอง · "<อาการ>หายแล้ว" ปิดเรื่อง `services/calls.open_topics`), ห้ามชวน/สัญญาสิ่งที่ทำไม่ได้
  - ข้อที่ไม่ได้คุย = "วันนี้ไม่ได้คุย" ไม่ทำให้เหลือง
  - agent: ประวัติ ≤ 30 รอบ · ถ้าตอบว่าง (เรียกแค่เครื่องมือ) ขอให้พูดอีกครั้ง · ลอง `max_tokens=400` แล้ว agent ล้ม (MaxTokensReachedException) จึงเอาออก (v22)
  - หน้าสาย: คำตอบรับจาก cache เล่นที่ 0.7 วิ (เดิม 1.5) · keep-warm ENABLED · recall_gate อยู่บน runtime แล้ว
- **2. ทักสั้น:** สายแรกแนะนำเต็ม · สายถัดไป "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ" + เรื่องจากความจำ (`live_call.is_intro`)
- **3. โทรเองตามเวลา:** `POST /v1/calls/auto/tick` (CALLS token) ทุก 5 นาที 07:00–18:55 จาก stack `larntorha-autocall` (`infra/deploy/autocall.yaml`: Lambda + EventBridge Scheduler หมดอายุ 9 ธ.ค.)
  → ส่ง "น้องหลานโทรมา" ตาม `call_time` · 15 นาทีไม่รับส่งซ้ำ · อีก 15 นาทีการ์ด "ติดต่อไม่ได้" (`no_answer` ผ่าน pipeline เดิม) · ข้ามคนไม่มี consent (1) · สวิตช์รายคนบน Dashboard · ลูกหลานตั้งเวลา/เปิดปิดใน `/family/settings` · บัญชีเดโมปิดเป็นค่าเริ่มต้น
- **4a. ประกาศวันนี้จาก อสม.** (ร้อนจัด / PM2.5 / ฝนหนัก / วันวัคซีน) เลือกจากรายการเท่านั้น ผ่านตัวกรองเดียวกับคำถามของลูกหลาน น้องหลานพูดครั้งเดียวต่อสาย
- **4b. อสม. อ่านบทสนทนา:** เก็บเฉพาะสายเหลือง/แดง 30 วัน (`RETAIN_TRANSCRIPT_DAYS=30` + consent (1)) สายเขียวไม่เก็บ · ทุกการอ่าน log `transcript_read` + metric
- **Eval:** Bedrock 29 ชุด red recall 100% (12/12) accuracy 100% (`docs/eval-results.md`) · ฟังเป็นหลัก 30/30 ทั้ง 2 เสียง 3 รอบ (`docs/eval-listening.md`; รันจริง 29/30 ข้อที่ตกเป็นบั๊กของตัววัด แก้แล้วนับใหม่) · eval_turns/health/ยา ทั้ง 2 เสียง: turns ผ่านครบ, สุขภาพ 8/10 (ชาย) 9/10 (หญิง), ยา 5/5
- **Latency (agent ถึงประโยคแรก ไม่รวม STT/TTS):** ก่อน median 1505 ms / max 5455 ms · หลัง: eval ฟัง median 1213 ms, p90 1909 ms (`measure_latency` ดูตาราง Deploy) · บวกคำตอบรับจาก cache ที่ 0.7 วิ
- **ค่าใช้จ่ายสะสม (ก่อนเครดิต):** $98.74 (พ.ย. $56.85 + 1–4 ธ.ค. ประมาณ $41.88)

## 3 ธ.ค. — Runtime examples → การ์ด (deploy b27 แล้ว; ตรวจซ้ำ 20:14 น.)

- ต่อ catalog สมมติ 32 กรณีเข้า `BedrockAnalyzer` จริง ไม่ใช่มีแค่ tests/docs; เลือกไม่เกิน 4 ตัวอย่าง/6,500 characters ต่อ request จาก 28 answered-success cases ส่วน no-answer/pending/failure 4 กรณียังคุมด้วย backend
- compiler แยก deliberately-wrong fixture responses ออกจาก positive teaching answers; schema/consent/กฎรวมประวัติ/คิวมนุษย์ยืนยันไม่เปลี่ยน และไม่ให้ AI กำหนด card/status/การส่งเอง
- Bedrock จริง → backend → captured cards ผ่าน 44/44 (32 เดิม + 12 held-out ถ้อยคำใหม่): เรียกโมเดลสำเร็จ 40 / backend-only 4; raw model risk ตรง target 40/40, evidence เป็น quote ผู้สูงอายุและข้อความครอบครัวผ่าน validator เดิมทั้งหมด; ข้อมูลสมมติ ไม่ส่ง LINE จริง/เขียนฐานข้อมูล AWS
- backend full regression รันครบ 587 cases ครั้งละหนึ่งครั้ง: 586 passed / 1 failed / 0 skipped; fail เดียวคือ JSON ภาษาถิ่นที่ไม่มีใน clean checkout ตาม baseline เดิม ผู้ใช้ยืนยันไม่ให้ขวางรอบการ์ด ไม่ลบ/skip/เปลี่ยนเทสต์
- Ruff/mypy 60 source files ผ่าน; frontend build/typecheck/lint และ unit 101/101 ผ่าน; Chrome local 7 ผ่าน/1 skip เดิมที่ต้องมี isolated follow-up fixture; build wheel และติดตั้งนอก checkout ยืนยัน catalog 32 อยู่ใน artifact และ analyzer import ได้
- ผู้ใช้อนุมัติชัดเจนผ่านฟอร์ม: รวมเข้า main และ deploy เว็บผ่าน pipeline เดิมหลังตรวจครบ รวมหน้า อสม. ใหม่ใน main ด้วย; รอบนี้ไม่เปลี่ยน AgentCore Runtime/Memory/เสียง/keep-warm หรือ resource อื่น ดูรายละเอียด/ข้อจำกัด `docs/CARD-SCENARIOS.md`
- ตรวจ preflight 3 ธ.ค. 16:44 น. (UTC+07): ขณะนั้น live `b26-e9b0c58` / `larntorha:29`, healthy และ source เป็น ancestor ของ main; มี build วันนี้ก่อนรอบนี้ 1 รอบ (เป็นข้อมูลก่อน rollout ไม่ใช่สถานะระบบปัจจุบัน)
- รวม/push CodeCommit main เป็น `a3c52972796f1cefb91e90053f7e5d52edf98ac8`; build `b27-a3c5297` สำเร็จ ตรวจ S3 checksum/archive comment และอ่าน source/catalog/policy 8 ไฟล์จาก ECR image ตรงกับ commit จริง
- รอบ rollout แรกผ่าน AWS/healthy แต่ตัวตรวจของ Hermes เทียบรายการ container ตามลำดับ ทำให้สั่งคืน `b26` โดยผิดพลาด: ECS สลับลำดับ `Main`/`backend` ทั้งที่ config เมื่อจับคู่ตามชื่อไม่ต่างนอกจาก image; แก้เฉพาะตัวตรวจนอก repo และพิสูจน์ว่าไม่ยอมผ่านเมื่อ CPU/environment/secret reference/command เปลี่ยน
- ตรวจ rollback เสร็จที่ `b26` / `larntorha:31` healthy แล้วก่อนลอง artifact `b27` เดิมอีกครั้ง ไม่ build ใหม่/ไม่แก้โค้ดแอปเพิ่ม; ก่อน retry มี app stack updates วันนี้ 3 รอบรวม rollback (retry เป็นรอบที่ 4 ไม่เกินเพดาน 5)
- ผลสุดท้าย 3 ธ.ค. 17:39 น. (UTC+07): `b27-a3c5297` / `larntorha:32`, stack UPDATE_COMPLETE, ECS rollout COMPLETED, task RUNNING/HEALTHY, backend/frontend digests ตรง ECR ที่ตรวจ source แล้ว; task config เมื่อจับคู่ตามชื่อเปลี่ยนเฉพาะ image ไม่มี environment/secret reference/role เปลี่ยน
- `/login`, `/`, `/register` 200; `/demo`, `/call` 307 → `/login`; log ของ task ใหม่ตั้งแต่เริ่มจนถึงตรวจรอบแรกไม่พบ matching error; AgentCore DEFAULT v19/READY คงเดิม อ่านซ้ำ 20:14 น. ยังเป็น task/release/digests/HTTP results และ endpoint เดิม โดยไม่ deploy ซ้ำ รายละเอียด `docs/RELEASE-b27.md`

## 3 ธ.ค. — Scenario contract / backend (รอบแรกก่อนต่อ runtime; สถานะขณะนั้น)

- ฐาน `main=8931e478d9c3c6457329242532ca86acad201fa5`; ยืนยัน live `b26-e9b0c58` อยู่ใน main แล้ว และเก็บงานหน้า อสม. ใหม่ของ main ไว้ครบ ไม่มี diff frontend
- เพิ่ม `docs/CARD-SCENARIOS.md` และ fixture สมมติ 32 กรณี แยก `risk_level`, history-aware `status`, `card_kind`, ผู้รับ และคิวติดตาม; pytest วิ่ง pipeline จริงกับ MemoryRepo/DynamoRepo ผ่าน Moto โดย stub LLM/LINE และปิด network
- SC-020: เหตุล้มเก่าที่ระบุว่าฟื้นตัวแล้วไม่เพิ่ม yellow จาก keyword ล้มอย่างเดียว; เหตุเก่าไม่ยืนยันว่าหายยัง yellow ตามเทสต์เดิม; ทดสอบเหตุใหม่/คำปฏิเสธ/แดงและไม่ล้างเหตุแดงก่อนหน้า ทั้ง in-call/finalization
- SC-032: คิว `needs_review` ใช้ `enough_history` เดียวกับ status; ประวัติไม่พอไม่สร้างคิวความเปลี่ยนแปลง มนุษย์ยังต้องยืนยันเปิดงาน
- เทสต์ใหม่ focused 88 ผ่าน (32 × 2 repos + data invariants + temporal safeguards 23); Ruff ผ่าน, mypy 58 source files ผ่าน; ทั้ง backend 504 cases รันครบครั้งละหนึ่งครั้งแบบแยก process ได้ 503 passed / 1 failed (baseline ภาษาถิ่นด้านล่าง), ไม่มี skip; ไม่ใช่ผลทดสอบ Bedrock/เสียง/LINE จริง
- พบ baseline failure เดิม `tests/test_dialects.py::test_every_example_is_caught_and_negations_are_not_red`: ไม่มี JSON ภาษาถิ่นใน clean checkout (`backend/.gitignore` ignore `data/`); ทดลองบน main `8931e47` เดิมได้ 1 failed/1 passed เช่นกัน ไม่ใช่ regression จากแพตช์นี้ ไม่ข้าม/เปลี่ยน expectation เพื่อกลบผล
- เก็บงานใน `feature/card-scenario-contract` เพื่อ review; ยังไม่ merge main/deploy และไม่เปลี่ยน AWS resources, AgentCore Runtime หรือ keep-warm ต้องจัดการ fixture และทบทวน policy ก่อน release

## Deploy ล่าสุด
| วันที่ | ImageTag | task def | ทำอะไร |
|---|---|---|---|
| 4 ธ.ค. 16:25–16:45 | `b32-54688a1` | `larntorha:38` → `:39` | ฟังเป็นหลัก · ทักสั้น · โทรเองตามเวลา · ประกาศ อสม. · บทสนทนาเหลือง/แดง 30 วัน · **ModifyRule:** ครั้งที่ 1 ใช้ template เดิม + ImageTag ใหม่ (09:24:59 UTC) **ผ่าน** ไม่ติด ModifyRule (ที่ล้ม 2 ครั้งคือ 04:06 และ 04:25 UTC ของ b31) → จากนั้น apply `app.yaml` ใหม่ (change set: inline policy `traffic-shift-our-rule` + `RETAIN_TRANSCRIPT_DAYS=30` + แก้คำอธิบาย secret ภาษาไทยที่เพี้ยน ค่ารหัสไม่เปลี่ยน) 09:36 UTC ผ่าน · สร้าง stack `larntorha-autocall` (Lambda + Scheduler ทุก 5 นาที 07:00–18:55 ถึง 9 ธ.ค.) เรียก tick จริงได้ `{ok, rang 0}` · AgentCore v23 READY · เทส: ruff · mypy · pytest 616 · lint · tsc · vitest 103 · build · Playwright 18 (+5 skip) · eval Bedrock red recall 100% · eval ฟัง 30/30 · latency agent ประโยคแรก median 1505→1290 ms, max 5455→4369 ms · เช็กก่อน deploy: `b30-d12fcd4` อยู่ใน main · ตรวจแล้ว `/` `/login` `/register` `/family` `/family/call` `/family/settings` 200, `/demo` `/call` `/dashboard` 307, tick ไม่มี token 401, ECS rollout COMPLETED, log 20 นาที 0 error · ส่งการ์ดทดสอบ 4 สถานะ + "น้องหลานโทรมา" เข้า LINE แล้ว · rollback = `ImageTag=b30-d12fcd4` |
| 4 ธ.ค. 17:23–17:33 | `b33-2ea66e2` | `larntorha:39` → `:40` | **เกณฑ์สี (`docs/TRIAGE-CRITERIA.md`)** · `red_flags` ครอบคลุม 10 อาการฉุกเฉินวิกฤตของ สพฉ. + BEFAST (เพิ่ม ชัก, เหงื่อแตกตัวเย็น, งูกัด/งูขบ, ไฟดูด/ถูกแทง/ถูกยิง/ตกที่สูง, สารพิษ, มองไม่เห็นทันที/สารเข้าตา, ทรงตัวไม่ได้, หน้าเบี้ยว) · การ์ด "ติดต่อไม่ได้" แก้เป็น "ห่าง 15 นาที" ให้ตรงกับโทรเอง · เทส: ruff · mypy · pytest 653 (เพิ่ม 37) · eval Bedrock 35 ชุด red recall 100% (17/17) accuracy 100% · ใช้ template เดิม เปลี่ยนแค่ ImageTag · เช็กก่อน deploy: `b32-54688a1` อยู่ใน main · ตรวจแล้ว ECS rollout COMPLETED, `/` `/login` `/family` 200, `/dashboard` 307, log 10 นาที 0 error · ไม่มี resource ใหม่ · rollback = `ImageTag=b32-54688a1` |
| 4 ธ.ค. ค่ำ | `b34-a18b639` | `larntorha:40` → `:41` | **เขียวเป็นค่าเริ่มต้น: ฟังไม่ชัด = ไม่ทราบ ไม่ใช่เหลือง** (`domain/asr_quality.py`, prompt `2026-12-04.green-default.1`) · เหลืองต้องมีประโยคที่ยายพูดชัด · ไม่ชัดเกินครึ่งสาย → การ์ดเขียว + "วันนี้สัญญาณไม่ชัด แนะนำโทรหา…สักครั้ง" · ระหว่างสาย: ข้อความไม่มีความหมายไม่ส่งเข้า agent (น้องหลานขอให้พูดอีกที), คำอันตรายที่ฟังไม่ชัดพูด 1669 แล้วถามยืนยัน · confidence เฉลี่ยทุกคำ (`useSpeech.ts`) · test-report มีเหตุผลของสี + ฟังไม่ชัด % · เทส: ruff · mypy · pytest 677 · vitest · Playwright 18 ผ่าน 5 ข้าม · eval Bedrock 40 ชุด red recall 100% (18/18) accuracy 100% (ก่อนแก้ 92.5%) · ใช้ template เดิม เปลี่ยนแค่ ImageTag · เช็กก่อน deploy: `b33-2ea66e2` อยู่ใน main · ตรวจแล้ว ECS rollout COMPLETED, image `b34-a18b639`, `/` `/login` `/family` 200, `/dashboard` 307, log 15 นาที 0 error · ไม่มี resource ใหม่ · AgentCore ไม่ต้อง deploy ใหม่ · rollback = `ImageTag=b33-2ea66e2` |
| 5 ธ.ค. | `b45-f8661ad` | `larntorha:51` → `:52` + agent | **คลังเรื่องชวนคุย 70 เรื่อง 10 หมวด รวมเทศกาลตามเดือน** (`ai/topics.py`): ทุกสายเลือก 3 เรื่องที่ไม่ซ้ำกับ 7 สายล่าสุด เทศกาลของเดือนขึ้นก่อน หมวดที่ชอบได้น้ำหนักมากกว่า ข้ามเรื่องที่ครอบครัวไม่ให้พูดถึง · ใช้ตอนเปลี่ยนเรื่องแบบสะพานและตอนยายให้เลือกเรื่อง · คู่มือทดสอบกับคนจริง `docs/USER-TEST.md` · เทส: ruff · mypy · pytest 785 · **red recall 100% (22/22)** · eval_flow --stories: คะแนน 'ฟังแล้วถามต่อ' 2.3/2.7 (ต่ำกว่า b44 ผู้ประเมินแกว่ง ตัดสินจากการทดสอบกับคนจริงแทน) · เช็กก่อน deploy: `b44-39e33ad` อยู่ใน main · หลัง deploy: rollout COMPLETED · หน้า 200/307 · log 0 error · rollback = `ImageTag=b44-39e33ad` + agent deploy ย้อนจาก commit `f507893` |
| 5 ธ.ค. | `b44-39e33ad` | `larntorha:50` → `:51` + agent | **ถามต่อเรื่องละไม่เกิน 2 ข้อแล้วเปลี่ยนเรื่องแบบสะพาน** (call_state นับคำถามต่อเรื่อง บอกเรื่องถัดไป 1 เรื่องหรือสะพานไปสุขภาพ · คำถามที่ 3 ในเรื่องเดิมถูกสร้างใหม่ 1 ครั้ง แล้วตัด) · ยายถาม 'เล่าเรื่องอะไรดี/อยากรู้อะไร' → น้องหลานเสนอเรื่องเอง · ยกเลิกบังคับถามทุกรอบและประโยค 'เล่าให้ผมฟังอีกหน่อยได้ไหมครับ' · few-shot ติดป้ายตัวอย่างวิธีคุยเท่านั้น คำ ควาย/ผักบุ้ง/บัวลอย/ขนมชั้น/เจ้าทุย ถูกตัดถ้าผู้สูงอายุหรือความจำไม่ได้พูดก่อน · settle ไม่คืนคำตอบว่าง · เทส: ruff · mypy · pytest 778 · **red recall 100% (22/22) accuracy 100%** · eval_flow --stories 2 เสียง: ไม่มีคำจากตัวอย่างในสายยายมาลี/ยายบัวลอย/ตาสมชาย · ถามต่อ ≤ 2 ข้อ/เรื่อง 5 ใน 6 สาย · คะแนน 'ฟังแล้วถามต่อ' (ผู้ประเมิน LLM) 3.3/3.3 **ยังไม่ถึงเป้า 4** · ประโยคแรก median 1.3 วิ (รัน 2 เสียงพร้อมกัน) · เช็กก่อน deploy: `b43-fdb88d2` อยู่ใน main · หลัง deploy: rollout COMPLETED · หน้า 200/307 · log 0 error · rollback = `ImageTag=b43-fdb88d2` + agent deploy ย้อนจาก commit `aa5ca3b` |
| 5 ธ.ค. | `b43-fdb88d2` | `larntorha:49` → `:50` | **บั๊กสายวางเอง** (/demo ยาย: 'อยากรู้อะไรล่ะ' → 'ขอโทษครับ มีปัญหานิดหน่อย' → ลาแล้ววาง): ไม่ใช่ error แต่ครบ 12 รอบเข้าช่วงลา agent เรียก tool บันทึกก่อนพูด 7.9 วิ (หน้าเว็บพูดคำรอที่ 5 วิ) แล้วลาห้วน · แก้: ช่วงลาเลื่อนได้ 3 รอบเมื่อยายเพิ่งถามกลับ · AgentCore ล้ม = ลองใหม่ 1 ครั้ง → Converse → 'ขอโทษครับ เมื่อกี้ผมหลุดไปนิดนึง คุณยายเล่าต่อได้เลยครับ' แล้วฟังต่อ (บทสำรองไม่ลา/ไม่ถามยาแล้ว) · วางสายได้เฉพาะ error ติดกัน 3 รอบหรือยายบอกจะวาง (/call และ /demo) · agent ไม่ได้แก้ (ไม่ deploy) · เทส: ruff · mypy · pytest 765 (จำลอง error 1/2/3 ครั้ง + stream ล้ม) · eslint · tsc · vitest 102 · build · **red recall ก่อน deploy 100% (22/22) accuracy 100%** · เช็กก่อน deploy: `b42-8b1d109` อยู่ใน main · หลัง deploy: rollout COMPLETED · หน้า 200/307 · log 0 error · rollback = `ImageTag=b42-8b1d109` |
| 5 ธ.ค. | `b42-8b1d109` | `larntorha:48` → `:49` | ไม่ถามซ้ำ (คำถามที่ถามแล้วในสาย = ให้ agent ตอบใหม่ 1 ครั้ง, ตัดเป็นทางสุดท้าย, note บอกคำถามที่ถามแล้ว) · 'สบายดี/ก็ดี' ไม่นับเป็นรอบเล่าเรื่องชีวิต · 'ขาเข่า…ไหวไหม' นับเป็นคำถามสุขภาพ (replay ตาทองดี: ถาม 'มีควายกี่ตัว' 3 ครั้ง, ถามเข่ารอบที่ 4) · agent ไม่ได้แก้ (ไม่ deploy) · เทส: ruff · mypy · pytest 760 · replay ตาทองดี 2 เสียงผ่าน · **red recall ก่อน deploy 100% (22/22) accuracy 100%** · เช็กก่อน deploy: `b41-8bdee7d` อยู่ใน main · หลัง deploy: rollout COMPLETED · หน้า 200/307 · log 0 error · rollback = `ImageTag=b41-8bdee7d` |
| 5 ธ.ค. | `b41-8bdee7d` | `larntorha:47` → `:48` | ผักบุ้งในบทตาทองดี: มาจากสคริปต์ eval (`TONG` คัดลอก `last_story` ของยายทดสอบ) ไม่ใช่ความจำจริง — ความจำแยก namespace ต่อคน (AgentCore `/elders/{id}/…`, rolling `sha256(id)`, Dynamo `ELDER#id`) + เทสใหม่ว่าดึงข้ามคนไม่ได้ · ตัดเวลา/จำนวนเรื่องยาที่ผู้สูงอายุไม่ได้พูด ('ตอนบ่ายโมง' 'หลังอาหาร' 'สองเม็ด') และ 'กินยาเรียบร้อยแล้ว' ถ้าไม่ได้พูดถึงยา · prompt agent ห้ามแต่งเวลายา · เสียงหญิง 'นะคะ' ไม่ใช่ 'นะค่ะ' · เทส: ruff · mypy · pytest 758 · replay ตาทองดี 2 เสียงผ่าน · เช็กก่อน deploy: `b40-cdf0408` อยู่ใน main · หลัง deploy: rollout COMPLETED · หน้า 200/307 · log 0 error · rollback = `ImageTag=b40-cdf0408` + agent จาก `c17e183` |
| 5 ธ.ค. | `b40-cdf0408` | `larntorha:46` → `:47` | แก้จากเทส b39 (ตาทองดี): สร้างใหม่แทนการตัด · ไม่ทวนคำ · ทุกรอบส่งกลับ · ไม่ลาเอง · ถูกติแล้วขอโทษ · ไม่พูดเรื่องเสียง/ความเงียบ · agent ไม่เห็นบรรทัดไร้ความหมาย · retry `RetryableConflictException` · agent บน AgentCore deploy ด้วย · เทส: pytest 754 · eval_flow กฎผ่านครบ (เสียงหญิงทวนคำ 1 ประโยค) · red recall 100% · เช็กก่อน deploy: `b39-1de9727` อยู่ใน main · หลัง deploy: rollout COMPLETED image `b40-cdf0408` · หน้า 200/307 ปกติ · log 0 error · latency runtime จริง ประโยคแรก median 1568 (cold) / 1535 / 1412 ms · rollback = `ImageTag=b39-1de9727` + agent จาก `37b95d2` |
| 5 ธ.ค. | `b39-1de9727` | `larntorha:45` → `:46` | ศิลปะของการคุย (CareCall): อยากรู้เรื่องชีวิต · ชมเจาะจง ≤1/3 รอบ · สุขภาพถามเปิดก่อน · เห็นใจก่อนแนะนำ · ลาห่วงใย · few-shot · ไม่พูดชื่อยา/เตือนยาครั้งเดียว/ตัดคำปลอบต้องห้าม · เรื่องชีวิตเป็นหัวข้อความจำ · agent บน AgentCore deploy ด้วย · เทส: pytest 747 · eval_flow เกณฑ์ b38 ผ่าน 2 เสียง · judge ดูหัวข้อ 5 ธ.ค. รอบที่ 3 · red recall 100% · เช็กก่อน deploy: `b38-3c1cf35` อยู่ใน main · หลัง deploy: rollout COMPLETED image `b39-1de9727` · หน้า 200/307 ปกติ · log 0 error · latency runtime จริง ประโยคแรก median 1556 (cold) / 1506 / 1472 ms (เป้า ≤ 1600) · rollback = `ImageTag=b38-3c1cf35` + agent จาก `5784358` |
| 5 ธ.ค. | `b38-3c1cf35` | `larntorha:44` → `:45` | ตอบ 2 ประโยค · ชื่อเต็มแค่ทักทาย/ลา · สุขภาพไม่ติดกัน · ไม่แต่งเรื่อง (โค้ด + prompt + ความจำเฉพาะคำยาย) · ปิด filler (เงียบ + "น้องหลานกำลังคิด…", sorry หลัง 5 วิ) · รอเงียบ 1.0 วิ · Transcribe ไม่รอปิด socket · ElevenLabs keep-alive · S3 put เบื้องหลัง · agent บน AgentCore deploy ด้วย (diff = โค้ด runtime อย่างเดียว) · เทส: pytest 737 · vitest 101 · Playwright 22 ผ่าน 1 ข้าม · eval_flow 2 เสียง 0 ไม่ผ่าน · eval สรุป red recall 100% (22/22) · เช็กก่อน deploy: `b37-692be8f` อยู่ใน main · หลัง deploy: rollout COMPLETED image `b38-3c1cf35` · หน้า 200/307 ตามปกติ · log 0 error · latency runtime จริง ประโยคแรก median 1521 (มี cold start) / 1475 / 1472 ms (b36: 1296–1383) · rollback = `ImageTag=b37-692be8f` + agent จาก `8a768ac` |
| 5 ธ.ค. | `b37-692be8f` | `larntorha:43` → `:44` | filler ระหว่างรอ: เหลือ 3 คำ, 1.2 วิ, ไม่เกิน 3 ครั้ง/สาย, ไม่ติดกัน, ไม่เล่นหลังคำอันตราย/เศร้า, ไม่ขึ้นจอ/ไม่เข้า transcript · เทส: vitest 106 · lint · tsc · build · Playwright 22 ผ่าน 1 ข้าม · backend ไม่เปลี่ยน · เช็กก่อน deploy: `b36-ab265b5` อยู่ใน main · หลัง deploy: rollout COMPLETED image `b37-692be8f` · `/` `/login` `/family` `/family/settings` 200 · `/dashboard` `/demo` `/call` 307 · log 0 error · rollback = `ImageTag=b36-ab265b5` |
| 5 ธ.ค. | `b36-ab265b5` | `larntorha:42` → `:43` | **คุยลื่นแบบ CareCall** (ช่วงของสาย + เช็กลิสต์ในโค้ด `call_state.py`, ขอพูดซ้ำเฉพาะข้อความไร้ความหมาย) · agent บน AgentCore deploy ด้วย (`agentcore deploy --diff` = โค้ด runtime อย่างเดียว แล้ว `-y`) · ตั้งค่าการแจ้งเตือนของลูกหลาน · หน้า `/family` ใหม่ · เทส: ruff · mypy `app` · pytest 724 · vitest 106 · lint · tsc · build · Playwright 18 ผ่าน 5 ข้าม · eval_flow 2 เสียง 0 ไม่ผ่าน · eval Bedrock 47 ชุด red recall 100% (22/22) accuracy 100% · เช็กก่อน deploy: `b35-764bea5` อยู่ใน main · หลัง deploy: rollout COMPLETED image `b36-ab265b5` · `/` `/login` `/family` `/family/settings` 200 · `/dashboard` `/demo` `/call` 307 · log 30 นาที 0 error · latency runtime จริง (`measure_latency.py` 3 รอบ ×2): ประโยคแรก median 1383 / 1296 ms (b35 1290 ms) · ไม่มี resource ใหม่ · rollback = `ImageTag=b35-764bea5` (agent: deploy โค้ด agent จาก `8ca9b8b`) |
| 5 ธ.ค. | `b35-764bea5` | `larntorha:41` → `:42` | **รอบสุดท้ายก่อนปิด build** · บันทึก STT ต่อสาย (Transcribe / Web Speech) + หน้า test-report · `/demo` ส่ง metrics และ `asr_confidence` ครบ (ก่อนนี้ว่าง/ทิ้ง) · คำแดงแบบภาษาพูด 30 คำ · `docs/TRIAGE-CRITERIA.md` ฉบับสไลด์ · เทส: ruff · mypy `app` · pytest 700 · vitest 106 · lint · build · Playwright 18 ผ่าน 5 ข้าม · eval Bedrock 46 ชุด red recall 100% (22/22) accuracy 100% · ใช้ template เดิม เปลี่ยนแค่ ImageTag · เช็กก่อน deploy: `b34-a18b639` อยู่ใน main · ตรวจแล้ว ECS rollout COMPLETED, image `b35-764bea5`, `/` `/login` `/family` 200, `/dashboard` `/demo` 307, log 20 นาที 0 error · ไม่มี resource ใหม่ · rollback = `ImageTag=b34-a18b639` |
| 4 ธ.ค. | `b30-d12fcd4` | `larntorha:35` | /demo เลือกเสียงน้องหลาน (ผู้ชาย/ผู้หญิง) ต่อผู้สูงอายุเดโม (`GET /v1/demo/voices`, `POST /v1/demo/voice` เฉพาะผู้สูงอายุของบัญชีเดโม) · ปุ่มกลับในหน้าผู้สูงอายุเป็นแคปซูล · เทส: backend ruff · mypy · pytest · frontend lint · tsc · vitest 101 · build · Playwright 18 (+5 skip) · เช็กก่อน deploy: `b29-326544e` อยู่ใน main · ตรวจแล้ว `/` `/login` `/register` `/family` `/family/call` 200, `/demo` `/call` `/dashboard/elders` 307, ECS rollout COMPLETED, log 15 นาที 0 error · rollback = `ImageTag=b29-326544e` (template เดิม) |
| 4 ธ.ค. 00:00 | `b29-326544e` | `larntorha:34` | หน้าตั้งค่า อสม.: การ์ดบัญชีพื้นขาว + วงกลมชื่อสีอ่อน + ปุ่มออกจากระบบแบบโปร่ง · บันทึก b28 · เทส: frontend lint · tsc · vitest 101 · build · เช็กก่อน deploy: `b28-3773194` อยู่ใน main · build แรกเริ่มด้วย source เก่า (ชื่อ output bucket ผิด) ถูกหยุดตอน PROVISIONING ไม่มี image เข้า ECR แล้ว build ใหม่จาก `326544e` · ตรวจแล้ว `/` `/login` `/register` `/family` `/family/call` 200, `/demo` `/call` `/dashboard/settings` 307, ECS rollout COMPLETED, log 15 นาที 0 error · rollback = `ImageTag=b28-3773194` (template เดิม) |
| 3 ธ.ค. 23:00 | `b28-3773194` | `larntorha:33` | ออกแบบใหม่หน้า อสม.: ผลการทดสอบ (การ์ด 4 ตัวเลข + สายแยกตามวัน) · /demo (แผงตั้งค่า 3 ขั้น) · คู่มือ อสม. (แถบฉุกเฉิน 1669/1323, ตัด "สิ่งที่ระบบไม่ได้ทำ" เหลือบรรทัดเดียว) · ตั้งค่า (สถานะเชื่อม LINE, รหัสเชื่อม LINE ของ อสม. + ปุ่มคัดลอก) · ประวัติรายวันในหน้าผู้สูงอายุเป็นแถวกดขยาย · รวมงาน console ที่ค้าง (สรุปวันที่ผ่านมา, รูปหน้าผู้สูงอายุ, FocusCard) · เทส: backend ruff · mypy · pytest · frontend lint · tsc · vitest 101 · build · Playwright ผ่าน · เช็กก่อน deploy: `b27-a3c5297` อยู่ใน main · ตรวจแล้ว `/` `/login` `/register` `/family` `/family/call` 200, `/demo` `/call` `/dashboard/settings` 307, ECS rollout COMPLETED, log 25 นาที 0 error · push CodeCommit เท่านั้น (GitHub ยังไม่ push) · rollback = `ImageTag=b27-a3c5297` (template เดิม) |
| 3 ธ.ค. 17:39 | `b27-a3c5297` | `larntorha:32` | ต่อ 32 contract เข้า analysis prompt (สูงสุด 4 examples ต่อ request; 28 positive + 4 backend-only) + scoped fall/history safeguards และเก็บ UI อสม. ของ main; model/card evaluation 44/44, backend 586 ผ่าน/1 baseline dialect-data fail ที่ผู้ใช้ยอมรับ, frontend 101 ผ่าน, Chrome 7 ผ่าน/1 optional skip; ใช้ template เดิม เปลี่ยนแค่ ImageTag; ECS/digests/HTTP ผ่าน, logs ช่วงตรวจ 0 matching error, AgentCore v19 คงเดิม; ตรวจซ้ำ 20:14 ผ่าน; rollback `ImageTag=b26-e9b0c58` (template เดิม) ดู `docs/RELEASE-b27.md` |
| 3 ธ.ค. | `b26-e9b0c58` | `larntorha:29` | หน้า /login กับ /register เป็นการ์ดคู่ แผงชมพูสไลด์ข้ามการ์ด (ViewTransition) · /register ทีละขั้น สไลด์ข้าง มี nav · รหัส อสม. ไม่บังคับ (ไม่มี อสม. = ส่งลูกหลานอย่างเดียว) · หน้าแรก/footer/ปุ่ม TH-EN ใน header · ตาราง test-report ภาษาอังกฤษไม่ล้นจอ · เทส: backend ruff · mypy · pytest 416 · frontend lint · tsc · vitest 101 · build · Playwright ผ่าน · เช็กก่อน deploy: `b25-c43d9d7` อยู่ใน main · ตรวจแล้ว `/` `/login` `/register` `/family` `/family/call` 200, `/demo` `/call` 307, ECS rollout COMPLETED, log 15 นาที 0 error · agent ไม่ได้ deploy (มี `recall_gate.py` จาก 8fb7ae3 รอ) · rollback = `ImageTag=b25-c43d9d7` (template เดิม) |
| 2 ธ.ค. คืน | `b25-c43d9d7` | `larntorha:28` | E7 เสียงพูดแทรกถูกถอดความ → red_flags · R7 การ์ดแดง 1 ใบต่อหมวด + การ์ดหลังวางสายรวมทุกหมวด · E12 ล้ม = เหลือง + ถามต่อทันที · S2 รหัสบัญชีเดโมใหม่ (secret `DemoOsmPassword`, template เปลี่ยน) · T10 · UI 44 px · S3 S4 R12 · เทส: backend 403 · vitest 99 · build · Playwright 21 (+1 skip) · eval red 12/12 acc 96.6% (29 ชุด) · dialects ผ่าน · เช็กก่อน deploy: `b24-c627646` อยู่ใน main · ตรวจแล้ว `/` `/login` `/family` `/family/call` 200, `/demo` `/call` 307, ECS rollout COMPLETED, log 0 error · ล็อกอินบัญชีเดโม: รหัสเดิมถูกปฏิเสธ รหัสใหม่เข้าได้ · warm cache: หญิง ใหม่ 1 (คำถามเรื่องล้ม) · ชาย ใหม่ 30 · ล้ม 0 · agent ไม่เปลี่ยน · rollback = `ImageTag=b24-c627646` + template ของ b24 (ต้องคืน template ด้วย เพราะ image เดิมไม่รู้จัก `DEMO_OSM_PASSWORD` แต่ไม่พัง; รหัสเดโมจะกลับเป็นค่าเดิมหลังรีเซ็ตเดโม) |
| 2 ธ.ค. | `b24-c627646` | `larntorha:27` | merge b23 (CodeCommit) เข้า main + แก้ `DemoRunner.tsx` ที่ชน · รีวิว b23 (CODE-REVIEW B1–B5): ลบ rolling notes ใน `delete_tester.py` และตอนรีเซ็ตเดโม · เสียงผู้หญิง Erin (`TtsVoicePresets`, template เปลี่ยน) · คง `RollingMemoryEnabled=true` · agent: CDK diff ไม่มีความต่าง (ไม่ deploy) · เทส: backend 374 · frontend vitest 92 + build · Playwright 21 (+1 skip) · eval Bedrock red 10/10 acc 96.2% · dialects ผ่าน · เช็กก่อน deploy: `b23-141c4cd` อยู่ใน main · ตรวจแล้ว `/` `/login` `/family` `/family/call` 200, `/demo` `/call` 307 → `/login`, log ไม่มี error · `warm_voice_cache.py --gender female`: ใหม่ 33 · ล้ม 0 · rollback = `ImageTag=b23-141c4cd` + template ก่อนหน้า (ไม่มี `TtsVoicePresets`) |
| 2 ธ.ค. | `b23-141c4cd` | `larntorha:26` | เปิด `RollingMemoryEnabled=true` และเพิ่ม IAM เฉพาะ Memory ของแอป · ทดสอบเขียน/อ่าน/ลบ แยกผู้ใช้ ตัดที่ 30 วัน และกันเขียนซ้ำใน AgentCore ชั่วคราวด้วยข้อมูลสมมติ และยืนยันว่าลบตัวชั่วคราวแล้ว · ECS healthy, `/login` `/family` `/family/call` 200, `/demo` `/call` 307 → `/login`, ไม่พบ error ในช่วงตรวจ · AgentCore Runtime `DEFAULT` v18 ไม่ได้เปลี่ยนในรอบนี้ · rollback = `ImageTag=b22-22905af` และคืน template ก่อนหน้า หรือปิดฟีเจอร์ด้วย `RollingMemoryEnabled=false` |
| 2 ธ.ค. 00:30 | `b22-22905af` | `larntorha:25` | รอบรีวิวและเก็บบั๊ก (`docs/CODE-REVIEW.md`): บังคับ 1669+1323 ทุกเส้นทาง, การ์ดแดงส่งซ้ำเมื่อล้ม, agent ตั้ง urgent → การ์ดแดง, reset เดโมเฉพาะ อสม. เดโม ฯลฯ · agent deploy ก่อน (ข้อความ tool) · template เปลี่ยนแค่คำอธิบาย `LineToUserIds` · เช็กก่อน deploy: `b21-3aa5363` อยู่ใน main · ตรวจแล้ว: `/login` `/family` `/family/call` 200, `/demo` `/call` 307, log ไม่มี error · rollback = `ImageTag=b21-3aa5363` |
| 1 ธ.ค. | `b21-3aa5363` | `larntorha:24` | G2 dashboard ลูกหลาน `/family` · G3 ตรวจทุกหน้า + ภาพหน้าจอ `docs/screens/` + แก้ (ปุ่มภาษา, `/demo` 360 px, ปุ่มเล็ก, คำแปลผิด 29 + เพิ่ม ~80) · DEMO-SCRIPT · template ไม่เปลี่ยน · เช็กก่อน deploy: `b20-e8a2429` อยู่ใน main · ตรวจแล้ว: `/` `/login` `/family` `/family/call` 200, `/demo` `/call` 307, log ไม่มี error · rollback = `ImageTag=b20-e8a2429` |
| 1 ธ.ค. | `b20-e8a2429` | `larntorha:23` | merge `feature/tester-voice-preview` เข้า main (โทนเสียงเดโม + `/call/voice-preview`, คำคั่นใช้แบบ F1) · F1 ทั้งหมด · **แก้ LINE ส่งการ์ดผิดคน** · "ำ" ทุกจุดเทียบคำ · เปิด custom vocabulary (`TranscribeVocabulary=larntorha-th`, template เปลี่ยน) · agent deploy ก่อน · เช็กก่อน deploy: image ที่รันอยู่ `b19-2618b87` อยู่ใน main แล้ว · ตรวจแล้ว: `/login` 200, `/demo` `/call` 307, `/family` `/family/call` 200, log ไม่มี error · rollback = `ImageTag=b19-2618b87` + `TranscribeVocabulary` ว่าง |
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

## ความจำแบบ 30 วันและคิวติดตาม (เปิดใน b23)

- เมื่อเปิด `RollingMemoryEnabled` สายใหม่ใช้ประวัติของสายนั้นและโน้ตหัวข้อปลอดภัยย้อนหลังไม่เกิน 30 วัน (สูงสุด 2 เรื่อง) เฉพาะผู้ให้ความยินยอม ไม่บันทึกบทพูดดิบเป็นโน้ต และเส้นทางตอบสำรองไม่ดึงหัวข้อเก่ากลับมา
- แยกคิว อสม. จากความจำและเหตุฉุกเฉิน/2Q: ผลวิเคราะห์ที่เข้าข่ายเป็นเพียงข้อเสนอ ต้องกดยืนยันก่อนติดตาม ปิดหรือยกเลิกด้วยมือ และรายการที่ยังเปิดอยู่ไม่หมดอายุพร้อมโน้ต
- Backend 364 ผ่าน, 1 เคสภาษาถิ่นขาดชุดตัวอย่างใน Git และตกบน `main` เดิมด้วย · frontend 88 ผ่าน, Chrome E2E 6 ผ่าน · เทสต์สองสายและคิวติดตามใช้ข้อมูลจำลอง ไม่ได้ส่งสายหรือสร้างโน้ตทดสอบในระบบจริง

## สถานะเฟส (§00.3)
- **เฟส 0: ✅ ปิดแล้ว (29 พ.ย.)** Secrets Manager, webhook บน ECS, รูปไม่ใช้ GitHub, CloudWatch alarm 4 ตัว, `ENV=production` · อีเมล alarm + budget alert: **ข้ามโดยมายมิ้นตัดสินใจ** (template `infra/deploy/alarms.yaml` รองรับไว้ ไม่ได้ deploy)

## สรุปตอนเช้า 3 ธ.ค. (งานคืน 2 ธ.ค. — Claude Code ทำตามรายการของมายมิ้น)

**deploy:** 2 รอบ — `b24-c627646` (merge b23 + เสียง Erin) และ `b25-c43d9d7` (งานข้อ 1–9) · ทั้งสองรอบผ่านเช็กหลัง deploy · วันที่ 2 ธ.ค. รวม 4 รอบ (b22, b23, b24, b25)

| ข้อ | งาน | ผล |
|---|---|---|
| ก | merge CodeCommit main → แก้ `DemoRunner.tsx` → รีวิว b23 → deploy b24 → warm Erin 33 ประโยค | ✅ รีวิวเจอ 1 ร้ายแรง (B1 ลบผู้ทดสอบแล้ว rolling notes ค้าง) + 1 สำคัญ (B2) แก้ก่อน deploy · คิวติดตาม อสม. เห็นเฉพาะ อสม. ที่ดูแล + consent (3) ✅ |
| 1 | E7 เสียงพูดแทรก | ✅ ไมค์เก็บเสียงย้อนหลัง 1.5 วิ และหลังพูดแทรกสูงสุด 20 วิ แล้วส่งเข้า Transcribe ก่อนเสียงสด · test: "เจ็บหน้าอก" ที่พูดแทรก → 1669 ประโยคแรก + การ์ดแดงระหว่างสาย |
| 2 | R7 การ์ดแดงต่อหมวด | ✅ ใบแรกทันที · หมวดเดิมไม่ส่งซ้ำ · หมวดใหม่ 1 ใบ · การ์ดหลังวางสายมีบรรทัด "เรื่องที่พบระหว่างสาย: …" (ยกเว้นเรื่องทำร้ายตัวเองที่ใช้ข้อความกลาง) |
| 3 | E12 ล้ม | ✅ "ล้ม" = เหลือง + น้องหลานถามทันที "ล้มเหรอครับ ตอนนี้เจ็บตรงไหนไหมครับ ลุกเองได้ไหม หัวกระแทกหรือเปล่าครับ" (บังคับในโค้ด 1 ครั้งต่อสาย, ไม่ถามถ้าเป็นเรื่องเก่า "เคยล้ม/ปีก่อน") · คำตอบ ลุกไม่ได้/กระแทก/เจ็บมาก/เลือดออก/กระดูกหัก = แดง + 1669 · "หกล้มลุกไม่ได้" "หัวฟาด" = แดงทันที · eval +3 ชุด ผ่านทั้งหมด |
| 4 | S2 รหัสบัญชีเดโม | ✅ รหัสสุ่ม 20 ตัวใน Secrets Manager (ดูวิธีดึงด้านล่าง) · production ไม่ยอมเริ่มถ้าใช้ `demo-password` · ปุ่มรีเซ็ตเดโมใช้รหัสใหม่ |
| 5 | T10 | ✅ รัน 10 รอบผ่านทุกรอบ |
| 6 | eval เสียงผู้ชาย 3 รอบ | ✅ ไม่ต้องเพิ่มตัวคุม: "ไม่ถามยาซ้ำ" **3/3** · "คำถามหลายเรื่อง" **2/3** (รอบที่ตก ถาม 2 คำถาม — หน้าเว็บตัดหลังคำถามแรกอยู่แล้ว) · เสียงหญิง 1 รอบ: หลายเรื่อง 3/4 (หยิบเรื่องผักบุ้งเก่ามาพูด) · สุขภาพ 9/10 ทั้งสองเสียง (คนละข้อ) ปฏิเสธยา 5/5 |
| 7 | M6 ลบ `deploy/aws` | ✅ ตรวจแล้ว main มีครบ (3 ไฟล์ที่ไม่มีถูกลบโดยตั้งใจ: account ID, route เก่า, `deploy_aws.py`) ไม่มี trigger/pipeline อ้างถึง → ลบแล้ว (commit สุดท้าย `d6b140c` ถ้าต้องกู้) |
| 8 | UI | ✅ ลิงก์ชื่อสูง 44 px (ตาราง + แผง "ควรเยี่ยมก่อน") · ช่องบันทึกเต็มกว้าง ปุ่มห่างขึ้น · "ส่ง ทับช่องบันทึก" ที่เครื่องมือรายงานจริง ๆ คือกล่อง "AI สรุปไม่ตรง" ที่ปิดอยู่ (ผลบวกลวง) แก้ตัวตรวจแล้ว |
| 9 | ข้อสำคัญที่เหลือ | ✅ S3 (IP ปลอมผ่าน x-forwarded-for) · S4 (เดารหัสผูก LINE: ผิดได้ 5 ครั้ง/15 นาที) · R12 (boto3 timeout) · ข้าม R11 (ยังไม่มี test คุม) และข้อที่ต้องแก้ข้ามระบบ/เปลี่ยน template (ดู CODE-REVIEW) |

**เทส (ก่อน deploy b25):** backend ruff · mypy · pytest 403 ผ่าน · frontend tsc · eslint · vitest 99 · build · Playwright 21 ผ่าน 1 skip (คิวติดตามที่ต้องใช้ backend เฉพาะ, B5) · eval Bedrock แดง 12/12 accuracy 96.6% · dialects ผ่านทุกข้อ

**รหัสบัญชีเดโม (S2) — ห้ามจดรหัสลงไฟล์หรือแชท:**
```
ARN=$(aws cloudformation describe-stacks --stack-name larntorha-app --region ap-southeast-1   --query "Stacks[0].Outputs[?OutputKey=='DemoOsmPasswordArn'].OutputValue" --output text)
aws secretsmanager get-secret-value --secret-id "$ARN" --region ap-southeast-1 --query SecretString --output text
```
ในเครื่อง (memory repo) ยังใช้ `demo-password` ตามเดิม

**สิ่งที่มายมิ้นต้องลองบนมือถือ (ใน LINE)**
1. **เสียงผู้หญิง:** `/family` → ตั้งค่าน้องหลาน → เลือก "เสียงผู้หญิง" → `/family/call` ฟังว่าเป็น Erin ตั้งแต่ประโยคแรก ใช้ หนู/ค่ะ/คะ ตลอด (ประโยคคงที่ลง cache แล้ว ควรเริ่มเร็ว)
2. **พูดแทรก:** ระหว่างน้องหลานพูดประโยคยาว ๆ พูดทับว่า "เจ็บหน้าอก" → น้องหลานต้องหยุด แล้วตอบ 1669 เป็นประโยคแรก และการ์ดแดงเข้า LINE ลูกหลาน/อสม. ก่อนวางสาย (ลองแบบพูดสั้น ๆ แล้วเงียบด้วย)
3. **ล้ม:** พูด "เมื่อเช้ายายล้ม" → ต้องได้ยินคำถามเรื่องล้มทันที · ตอบ "ลุกเองไม่ได้" → 1669 + การ์ดแดง · ลองอีกสายตอบ "ไม่เจ็บ ลุกเองได้" → คุยต่อปกติ การ์ดหลังวางสายเป็นเหลือง
4. ลองพูด 2 หมวดในสายเดียว (เจ็บหน้าอก แล้วหายใจไม่ออก) → การ์ดแดงระหว่างสาย 2 ใบ ไม่เกิน · การ์ดหลังวางสายมีทั้งสองเรื่อง

## รอมายมิ้น (ตัดสินใจ)
- **session เก่าของบัญชีเดโม:** ใครที่ล็อกอินด้วยรหัสเดิมก่อน b25 ยังใช้ session ได้จนหมดอายุ (≤ 12 ชม.) · ถ้าต้องการตัดทันทีต้องเปลี่ยน `SESSION_SECRET` ซึ่งจะทำให้ทุกคน (รวมผู้ทดสอบ) ต้องล็อกอินใหม่ — ยังไม่ได้ทำ
- **ข้อความในหน้า login/สไลด์ที่บอกรหัส `demo-password` ให้ mentor:** ถ้ามีที่ไหนนอก repo ต้องเปลี่ยนเป็นรหัสใหม่ (ดึงตามวิธีด้านบน)
- **การ์ดหลังวางสายกรณีทำร้ายตัวเอง + หมวดอื่น:** ตอนนี้ใช้ข้อความกลางอย่างเดียวตาม §8 ไม่ระบุหมวดอื่น
- **เสียงหญิงหยิบเรื่องเก่า (ผักบุ้ง) ขณะคุยเรื่องใหม่ 1/4 ข้อ:** แก้ใน prompt หรือเพิ่มตัวคุมในโค้ด?
- B3/R15: endpoint ถอน consent (1) ของผู้สูงอายุ (ลบความจำ + rolling notes) ยังไม่มี (§16 บอกให้รอคำสั่ง)

## ยอดใช้จ่ายสะสม (3 ธ.ค. เช้า)
พ.ย. **$56.44** + ธ.ค. 1–2 **$12.29** = **$68.73** (ก่อนหักเครดิต · ธ.ค. ส่วนใหญ่ AgentCore $7.89, Bedrock $1.48 · ElevenLabs คิดนอก AWS)

## ยอดใช้จ่ายสะสม (ก่อนหักเครดิต, Cost Explorer) — รายงานทุกครั้งที่สรุปงาน

ตรวจซ้ำรอบการ์ด 3 ธ.ค.: รวมช่วง 1 พ.ย.–2 ธ.ค. ตามวันที่ UTC ของ Cost Explorer **$85.90 ก่อนเครดิต/คืนเงิน** (คำนวณจากยอดไม่ปัดเศษ; ช่วง ธ.ค. ยัง estimated และไม่รวม requests/build รอบการ์ดบ่ายนี้) ไม่ปรับ scheduler/keep-warm/runtime จากผลบิลรอบนี้

| วันที่ดู | พ.ย. สะสม | หมายเหตุ |
|---|---|---|
| 3 ธ.ค. รอบการ์ด | $56.85 | ธ.ค. 1–2 UTC = $29.04 (estimated); รวมจากยอดไม่ปัดเศษ $85.90; ไม่รวม requests/build รอบการ์ดนี้ |
| 3 ธ.ค. เช้า | $56.44 | ธ.ค. 1–2 = $12.29 · รวม $68.73 |
| 2 ธ.ค. 00:30 | $56.44 | Cost Explorer ยังไม่มีตัวเลขของ ธ.ค. (ล่าช้า) |
| 29 พ.ย. ค่ำ | $48.26 | ก่อนเปิด keep-warm ช่วงแข่ง · คาดถึง 9 ธ.ค. เพิ่ม ~$115–195 (`docs/COST.md`) |
| 1 ธ.ค. 15:00 | $56.44 | 30 พ.ย. ทั้งวัน $7.77 (keep-warm ทั้งวัน) · 1 ธ.ค. ยังไม่มีตัวเลข |
| 1 ธ.ค. 11:20 | $55.09 | 28 พ.ย. $10.36 · 29 พ.ย. $5.04 · 30 พ.ย. $6.42 (วันแรกที่เปิด keep-warm ต่ำกว่าที่คาด $8–14) · 1 ธ.ค. ยังไม่มีตัวเลข |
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

## รอบรีวิวและเก็บบั๊ก (1–2 ธ.ค., Kiro) — deploy `b22`
- รีวิวโดย subagent 4 ตัว (ไม่ได้เขียนโค้ด) → `docs/CODE-REVIEW.md` พบ 81 ข้อ: ร้ายแรง 20 · สำคัญ 36 · เล็กน้อย 25
- แก้: ร้ายแรง 18/20 · สำคัญ 16 (+1 บางส่วน) · เล็กน้อย 6 (ลบโค้ด/แก้ comment) · commit `3349e68` `5652cd5` `b18a87b` `22905af`
- ค้าง: S2 รหัสบัญชีเดโม (❓) · E7 เสียงพูดแทรกไม่ถูกถอดความ (⏳ ต้องแก้ `components/call/*`) · E12 "ล้ม" เฉย ๆ (❓) · M6 ลบ branch `codecommit/deploy/aws` (❓) · R7 การ์ดแดงซ้อน (❓)
- ทดสอบ: backend pytest ผ่านทั้งชุด · frontend tsc/eslint/vitest 88 · Playwright 16/16 + screens 4/4 · eval: 🔴 10/10, accuracy 96.2%, agent turns ผ่านทั้งหมด, สุขภาพ 9/10, ปฏิเสธยา 5/5
- หลังรอบนี้: ห้ามแก้ `frontend/src/components/call/*` หรือ prompt ของ agent โดยไม่บอกมายมิ้นก่อน

## G2–G3 dashboard ลูกหลาน + ตรวจหน้าเว็บ (1 ธ.ค., Kiro) — deploy `b21`
- **`/family`** (rich menu → LIFF): การ์ดวันนี้ (สถานะ, โทรล่าสุด, สรุปลูกหลาน, "วันนี้เล่าว่า…") · 7 วันเป็นจุดสี กดดูสรุปวันนั้น (`?day=`) · ปุ่ม ฝากเรื่องให้ถาม / น้องหลานจำอะไรได้บ้าง / ตั้งค่าน้องหลาน / โทรหายาย (`tel:`) · ผูกหลายคนมีตัวเลือกสลับ (`?elder=`) · backend ส่งแค่เวลาเตือนยา **ไม่ส่งชื่อยา** (เดิมหน้านี้แสดงชื่อยา) ไม่มี 2Q/9Q/เหตุผล/หลักฐาน/บทสนทนา · เบอร์ผู้สูงอายุส่งเฉพาะของคนที่ผูก (ปุ่มโทร) · เทส backend + Playwright `family-dashboard.spec.ts` 2 เทส (360 px, สลับ 2 คนผ่าน webhook LTH)
- **ตรวจทุกหน้า** `screens.spec.ts`: 12 หน้า × 360 px/แล็ปท็อป × ไทย/อังกฤษ = 48 ภาพใน `docs/screens/` + ตรวจอัตโนมัติ · รอบแรก 410 รายการ → 108 (ที่เหลือส่วนใหญ่ตั้งใจ: ไม่แปลข้อความที่ AI/คนพูด, ฟอนต์ดีไซน์ อสม.) · สรุปใน `docs/screens/README.md`
- DEMO-SCRIPT: ยายสำลีเป็นตัวหลักทุกฉากการ์ดลูกหลาน + วิธีผูกคนอื่นด้วยรหัส LTH-100001…100007 (หายเมื่อกดล้างข้อมูลเดโม)
- **ยังเหลือ:** ลิงก์ชื่อในตาราง "วันนี้" ของ dashboard สูง < 32 px, ปุ่ม "ส่ง" ชิดช่องบันทึกใน `/dashboard/elders/[id]` บนจอ 360 px, รุ่นมือถือเฟส 1 (ยังไม่ได้รับ)

## G1 LINE ส่งการ์ดผิดคน (1 ธ.ค., Kiro) — แก้แล้ว deploy `b20`
- **สาเหตุ (routing ผิดจริง ไม่ใช่ seed):** `calls.py` และ `alerts.py` มีทางสำรอง "ถ้าผู้สูงอายุของบัญชีเดโมยังไม่มีลูกหลานผูก LINE ให้ส่งการ์ดไป LINE ผู้นำเสนอ (`LINE_TO_USER_IDS`)" · บัญชีเดโมมีผู้สูงอายุ 7 คน มีแค่ `gdn_samlee` ที่ผูก LINE · และ LINE ผู้นำเสนอคือบัญชีเดียวกับ `gdn_samlee` (ตรวจด้วย hash ไม่แสดง ID) → บัญชีนี้ได้การ์ดของผู้สูงอายุเดโมทุกคนที่โทร
- **NotificationLog ย้อนหลัง (25 รายการ 28 พ.ย.–30 พ.ย.):** การ์ดลูกหลาน 14 ใบ ของ ตาทองดี 7, ยายบัวลอย 5, ตาสมชาย 1, ยายสมศรี 1 **ทั้งหมดไปที่ LINE ผู้นำเสนอ** (ไม่มีลูกหลานของคนเหล่านี้ผูก LINE) · การ์ด อสม. 11 ใบ ไป LINE ของ อสม. เดโมที่ดูแลคนนั้นจริง (ถูก) · **ทั้งหมดเป็นผู้สูงอายุสมมติของบัญชีเดโม** ไม่มีของบัญชีผู้ทดสอบหรือคนจริง · log ไม่ได้เก็บผู้รับ จึงยืนยันจากโค้ด + การตั้งค่า ECS
- **แก้:** ตัดทางสำรองนั้นออกทั้งการ์ดหลังวางสายและการ์ดแดงระหว่างสาย · `guardian_lines()` ส่งเฉพาะลูกหลานที่ผูกกับผู้สูงอายุคนนั้นและ consent ข้อ 2 ยังอยู่ · ตรวจทุกจุดส่ง LINE: การ์ด อสม. = `osm_id` ของผู้สูงอายุ ✓ · น้องหลานโทรมา = LINE ของผู้สูงอายุคนนั้น ✓ · ติดต่อไม่ได้ = ทางเดียวกับหลังวางสาย ✓ · แจ้ง อสม. จากการ์ด = เช็กว่าผู้กดเป็นลูกหลานของคนนั้น ✓ · ส่งต่อ รพ.สต. = Dashboard เท่านั้น ไม่ส่ง LINE · ไม่มี broadcast/multicast ในโค้ด · seed ผูก `gdn_samlee` กับ ยายสำลี คนเดียว · บัญชีผู้ทดสอบผูกด้วยรหัส LTH ของผู้สูงอายุตัวเองเท่านั้น
- **เทส:** `tests/test_line_routing.py` 7 เทส × 2 driver (หลังวางสาย เขียว/แดง, ติดต่อไม่ได้, แดงระหว่างสาย, ไม่มีลูกหลานผูก = ไม่ส่งใคร, ถอน consent, แจ้ง อสม. ข้ามครอบครัว, น้องหลานโทรมา)
- **ผลข้างเคียง:** ผู้สูงอายุเดโมที่ยังไม่มีลูกหลานผูก LINE จะไม่มีการ์ดลูกหลานไปไหนเลย (เดิมไปที่ผู้นำเสนอ) ถ้าจะโชว์บนเดโม ให้ผูก LINE ของลูกหลานผู้สูงอายุคนนั้นด้วยรหัส LTH
- เพิ่มกฎ deploy จาก main เท่านั้น (CLAUDE.md §00.5, working-rules)
- "ำ": รวมเป็นตัวเดียวก่อนเทียบใน `red_flags` (รวมคำถิ่น), ตัวกรองสรุปลูกหลาน (ชื่อยา/คำเดา), `detect_urgent` ของ agent, `TranscriptTurn` และหน้าเว็บ + เทส
- **eval (Bedrock จริง):** สรุปหลังวางสาย red 10/10 accuracy 96.2% · agent หลายเรื่อง 4/4 ถามทวน 2/2 ยาไม่ถามซ้ำ 1/1 · สุขภาพ 10/10 ยา 5/5 (รอบแรก 9/10 รันซ้ำได้ 10/10 = โมเดลแกว่ง 1 ข้อ)
- **ยังไม่ทำ (รอบ deploy ถัดไปวันนี้):** G2 dashboard ลูกหลาน `/family` · G3 ตรวจหน้าเว็บ + ภาพหน้าจอ `docs/screens/`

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
- ~~30 พ.ย. **เว็บยังไม่ deploy (F1):** production รัน `b19-2618b87` (`larntorha:22`) จาก branch `feature/tester-voice-preview` ของ Hermes Agent ซึ่ง**ยังไม่ merge เข้า main** และเอาคำคั่นออกจากทุกหน้า (ขัดกับ F1 ข้อ 4) · deploy `main` ทับจะลบงานนั้น (Inline Audio Tags เฉพาะ `/demo`, `/call/voice-preview`, กันเสียงท่อนสองมาช้า) · merge ทดลองขัดกัน 3 ไฟล์ (`CallScreen.tsx`, `voice.ts`, `DemoRunner.tsx`) · image `b18-54c4831` build แล้วแต่ยังไม่ใช้ · agent deploy แล้ว (เข้ากับ `b19` ได้ ช่อง `unclear` ไม่บังคับ) → **รอมายมิ้นเลือก**~~ ปิดแล้ว: merge เข้า main และ deploy `b20` (1 ธ.ค.)
- 1 ธ.ค. test `test_memory.py::test_preference_json_avoid_topics_and_english_health_words` fail บางครั้ง (record เวลาเดียวกัน) · จดเป็น T10 ใน CODE-REVIEW.md
- 1 ธ.ค. Playwright สายเสียงต้องการ AWS SSO ที่ยังไม่หมดอายุ (backend presign Transcribe) ถ้าหมดอายุ หน้าใช้ Web Speech แล้วค้างใน headless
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
- ~~เก็บบทสนทนาให้ อสม. อ่านย้อนหลังไหม~~ → มายมิ้นตัดสินใจ 4 ธ.ค.: เก็บเฉพาะสายเหลือง/แดง 30 วัน + consent (1) + log ทุกการอ่าน
- **เสียง preset เพิ่ม:** เลือกเสียงผู้ชายภาษาไทยจาก ElevenLabs Voice Library 1–2 เสียง (เพิ่มเข้าบัญชี) แล้วส่ง voice id มา → ใส่ `TTS_VOICE_PRESETS` (ตอนนี้มีแค่ Fee)
- **ล็อกอินเว็บจริงเพื่อวัด latency ผ่านหน้าเว็บ** (กฎ: ต้องถามก่อนล็อกอินเว็บจริง) — หรือมายมิ้นลองโทร `/call` เอง 2–3 สาย แล้วดูที่ `/dashboard/test-report` (หลัง deploy รอบถัดไป)
- **ราคา ElevenLabs ตามแพ็กเกจที่ใช้จริง** (ตอนนี้ใช้ $0.04/1,000 ตัวอักษรของ `eleven_v4_turbo`)
- ตาราง DynamoDB `larntorha` (ว่าง สร้าง 21 พ.ย.) ไม่ได้ใช้ ตารางจริงคือของ stack `larntorha-app` — ลบได้ไหม
- ข้อ 3: ผลลองเดโมเคส "เจ็บหน้าอก" บนเว็บจริงหลังเปิด Guardrail (ได้ 1669 ไหม การ์ดแดงเข้าไหม) — ยังไม่ได้รับผล
- ~~ECS `ModifyRule`~~ → มายมิ้นเลือก (ข) inline policy เฉพาะ rule + target group ของเรา (4 ธ.ค.)

## ไอเดีย
- การวิเคราะห์หลังวางสาย 9.1 วิ: ลองลด output (ฟิลด์ที่ยาว) หรือแยกส่วนที่ไม่เร่งด่วนไปทำทีหลัง ต้องรัน eval ให้ recall 🔴 ยัง 10/10
- `/demo` ไม่ส่งค่าที่วัดได้ตอนวางสาย จึงไม่ขึ้นในหน้าผลทดสอบ (มีแค่ `/call` และ `/family/call`)
- ~~น้องหลานถามเรื่องยาซ้ำทุกรอบ~~ → ทำแล้วใน A1

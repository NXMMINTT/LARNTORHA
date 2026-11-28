# PROGRESS — หลานโทรหา (LarnTorHa)

> สถานะล่าสุดของงาน อ่านคู่กับ `CLAUDE.md` §00.3 (ลำดับเฟส) และ §00.12 (สถานะจริงเทียบเฟส)
> ตั้งแต่ 28 พ.ย. 2026 Kiro ทำงานแทน Claude Code ทั้งหมด (กฎใน `.kiro/steering/working-rules.md`)
> ระบบจริง: ECS service `larntorha` (stack `larntorha-app`) · deploy: git archive → S3 `source/larntorha.zip` → CodeBuild `larntorha-images` (TAG) → update stack เปลี่ยน `ImageTag`

## Deploy ล่าสุด
| วันที่ | ImageTag | task def | ทำอะไร |
|---|---|---|---|
| 28 พ.ย. | `b10-e748075` | `larntorha:11` | Request limit (ข้อ 1) |
| 28 พ.ย. | `b10-e748075` (เดิม) | `larntorha:12` | เปิด Guardrail v2 (ข้อ 3) — เปลี่ยนแค่ `GuardrailId`/`GuardrailVersion` |

## งานรอบ M2–M3 (สั่งโดยมายมิ้น 28 พ.ย.)
| ข้อ | งาน | สถานะ |
|---|---|---|
| 1 | Request limit (30 ครั้ง/นาที/ผู้ใช้ บน `/v1/demo/*`, สายยาวสุด 10 นาที) | ✅ เสร็จ, deploy `b10-e748075` (task `larntorha:11`) — Claude Code |
| 2 | สแกน key ในหน้าเว็บ (bundle ฝั่ง client) | ✅ ไม่พบ key — Claude Code |
| 3 | Bedrock Guardrail | ✅ เสร็จ, deploy task `larntorha:12` (Guardrail v2) — Kiro |
| 4 | AgentCore streaming + prompt fix (ห้ามบอกชื่อยา, ห้ามเดาข้อมูลสุขภาพใน `summary_family`) + eval case | รอ |
| 5 | Error handling (ไมค์ไม่อนุญาต / เน็ตหลุด / Bedrock หรือ ElevenLabs ล่ม → ข้อความไทย + fallback Polly หรือข้อความ ไม่ค้าง) | รอ |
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

## ติดปัญหา
- `~/.aws/config` มี profile ชื่อภาษาไทยที่ encoding เพี้ยน ทำให้ boto3 อ่านไฟล์ไม่ได้ (ConfigParseError) · ตอนนี้ Kiro ใช้สำเนาที่มีแค่ `[default]` ผ่าน `AWS_CONFIG_FILE` ชั่วคราว ยังไม่ได้แก้ไฟล์จริง

## รอมายมิ้น
- ข้อ 3: ลองเดโมเคส "เจ็บหน้าอก" บนเว็บจริง 1 สาย ดูว่าการ์ดแดงยังขึ้นหลังเปิด Guardrail
- จะให้ลบ/แก้ profile ที่ชื่อเพี้ยนใน `~/.aws/config` ไหม

## ไอเดีย

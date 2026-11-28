# PROGRESS — หลานโทรหา (LarnTorHa)

> สถานะล่าสุดของงาน อ่านคู่กับ `CLAUDE.md` §00.3 (ลำดับเฟส) และ §00.12 (สถานะจริงเทียบเฟส)
> ตั้งแต่ 28 พ.ย. 2026 Kiro ทำงานแทน Claude Code ทั้งหมด (กฎใน `.kiro/steering/working-rules.md`)
> ระบบจริง: ECS service `larntorha` (stack `larntorha-app`) · deploy: git archive → S3 `source/larntorha.zip` → CodeBuild `larntorha-images` (TAG) → update stack เปลี่ยน `ImageTag`

## Deploy ล่าสุด
| วันที่ | ImageTag | task def | ทำอะไร |
|---|---|---|---|
| 28 พ.ย. | `b10-e748075` | `larntorha:11` | Request limit (ข้อ 1) |

## งานรอบ M2–M3 (สั่งโดยมายมิ้น 28 พ.ย.)
| ข้อ | งาน | สถานะ |
|---|---|---|
| 1 | Request limit (30 ครั้ง/นาที/ผู้ใช้ บน `/v1/demo/*`, สายยาวสุด 10 นาที) | ✅ เสร็จ, deploy `b10-e748075` (task `larntorha:11`) — Claude Code |
| 2 | สแกน key ในหน้าเว็บ (bundle ฝั่ง client) | ✅ ไม่พบ key — Claude Code |
| 3 | Bedrock Guardrail | ⏳ กำลังทำ (อนุมัติแล้ว ดูด้านล่าง) |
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

## ติดปัญหา

## รอมายมิ้น

## ไอเดีย

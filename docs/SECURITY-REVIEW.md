# ตรวจความปลอดภัยรอบสุดท้าย — 29 พ.ย. 2026 (task `larntorha:17`)

| เรื่อง | ผล | หลักฐาน / วิธีตรวจ |
|---|---|---|
| Secret ใน repo และประวัติ git | ✅ ไม่พบ | สแกนทุกบรรทัดที่เพิ่มใน 80 commit (`git log -p --all`) หา AWS key, private key, token รูปแบบ ElevenLabs/GitHub/LINE, รหัสผ่านยาว · `.env`, `.env.local`, `deployed-state.json`, `aws-targets.json`, `osm_accounts.json` อยู่ใน `.gitignore` และไม่ถูก track |
| AWS account ID | ⚠️ อยู่ใน commit `9be0ed2` (21 พ.ย., `LarnTorHaCloud/agentcore/.cli/deployed-state.json`) เฉพาะ branch `deploy/aws` บน CodeCommit (ส่วนตัว) | ไม่อยู่ใน `main` และไม่อยู่บน GitHub · **ห้าม push branch `deploy/aws` ขึ้น GitHub** · ไฟล์ปัจจุบันไม่มี account ID |
| Key ในหน้าเว็บ | ✅ ไม่พบ | JS ที่เว็บจริงส่งให้เบราว์เซอร์ + bundle ในเครื่อง · ความลับ 7 ตัวอยู่ใน ECS `secrets` จาก Secrets Manager |
| IAM ของ ECS task | ✅ จำกัดเฉพาะ resource | Bedrock: โมเดล `anthropic.claude-sonnet-5` ตัวเดียว · Guardrail ตัวเดียว · DynamoDB ตารางเดียว · AgentCore runtime ตัวเดียว · Memory ตัวเดียว (เฉพาะ action ที่ใช้) · S3 เฉพาะ `tts/*` · PutMetricData จำกัด namespace `LarnTorHa` · Transcribe streaming เป็น `*` เพราะบริการไม่รองรับการจำกัดราย resource |
| IAM ของ agent (AgentCore) | ✅ | อ่าน/ค้นความจำได้เฉพาะ namespace `/elders/*/facts` และ `/elders/*/preferences` |
| Endpoint ที่เปิดสู่ภายนอก | ✅ เฉพาะที่จำเป็น | เข้าจากภายนอกได้แค่หน้า Next.js, `/v1/line/webhook` (ตรวจลายเซ็น LINE) และ `/static/cards/*` · `/docs`, `/openapi.json`, `/health`, `/v1/calls`, `/v1/osm/*`, `/v1/demo/*` ตอบ 404 จากภายนอก (backend อยู่ใน task เดียวกัน เรียกได้เฉพาะ Next.js พร้อม internal token) · FastAPI ปิด docs/openapi |
| Security headers | ✅ | `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` (ไมค์เฉพาะเว็บตัวเอง), HSTS preload, ไม่มี `X-Powered-By`, หน้าส่วนตัว `no-store` |
| Config ของ production | ✅ | `ENV=production` → backend ไม่ยอมเริ่มถ้าความลับสั้นกว่า 32 ตัว, ไม่มี LINE token/secret, ไม่มี Guardrail, ใช้ memory repo, หรือเปิดเดโมโดยไม่มี DynamoDB/request limit |
| Request limit | ✅ | `/v1/demo/*` 30 ครั้ง/นาที/ผู้ใช้, login 5/15 นาที, สมัคร 10/ชม., สายละ 10 นาที, TTS 1,500 ตัวอักษร/สาย · ต้องเสริม AWS WAF เมื่อหลาย task |
| Log | ✅ | ไม่ log เบอร์ รหัสผ่าน หรือข้อความสุขภาพ · log ราย request ของ Next.js ไม่มี query/header/cookie/body/IP |
| Container | ✅ | backend `USER appuser`, frontend `USER node` |
| ข้อมูลส่วนบุคคล | ✅ | ไม่เก็บบทสนทนาเป็นค่าเริ่มต้น · ความจำกรองเลขบัญชี/ที่อยู่/2Q/คำสั่ง · ลูกหลานไม่เห็น 2Q · การ์ดสำรองไป LINE ผู้นำเสนอเฉพาะบัญชีเดโม · รีเซ็ตเดโมไม่ลบข้อมูลคนอื่น |

## ที่ยังต้องทำ / ข้อเสนอ
- AWS WAF หน้า ALB (rate limit ระดับ IP) เมื่อมีหลาย task
- ตาราง DynamoDB `larntorha` ที่ว่างและไม่ได้ใช้ → ลบได้ถ้ามายมิ้นยืนยัน
- ย้อนตรวจหลังเพิ่มฟีเจอร์โทรศัพท์ (เฟส 7) เพราะ `/v1/calls` และ WebSocket `/v1/voice` จะต้องเปิดสู่ภายนอก

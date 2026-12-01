---
inclusion: always
---
# Tech — หลานโทรหา (LarnTorHa)

> **The full technical spec is `CLAUDE.md` at the repo root (Mymint's spec). Follow it for stack, structure, API, data model and tests.**
> This file records team decisions that extend CLAUDE.md. **CLAUDE.md §00 (Top 5 update, 28 Nov) wins over this file and over the rest of CLAUDE.md** (phases, product rules, AWS-first). If anything here disagrees with §00, follow §00 and tell the user.

## Team decisions (21 Nov 2026, aligned with CLAUDE.md §00 on 28 Nov)
| Topic | Decision |
|---|---|
| AWS first | **CLAUDE.md §00.0:** use the AWS service wherever one exists (Bedrock + Guardrails, AgentCore Runtime/Memory, Knowledge Bases + S3 Vectors, Transcribe, DynamoDB, S3 + CloudFront, ECS Fargate, EventBridge Scheduler, Secrets Manager, CloudWatch, Budgets). Non-AWS only when AWS cannot do it (Thai TTS, LINE), with the reason in README "Decisions", and ask the user first. |
| Stack | **As CLAUDE.md §1**: Next.js 16 + TypeScript + Tailwind v4 (frontend), FastAPI + Pydantic v2 + uv (backend), DynamoDB, LINE Messaging API, Bedrock Converse + Guardrails. Runs on ECS (Fargate) as a real production system (§00.6: `ENV=production`, `REPO_DRIVER=dynamodb`, secrets from Secrets Manager). |
| Live AI call with the elder | **In scope** (CLAUDE.md §00.1). Web call first: LINE message "น้องหลานโทรมา" → full-screen `/call` page in LIFF → voice to voice. Path: mic → **Amazon Transcribe** streaming `th-TH` (presigned URL from `ai/transcribe.py`, Web Speech as fallback, VAD in `components/demo/vad.ts`) → backend → **น้องหลาน on the existing AgentCore Runtime** (`LarnTorHaCloud/`, Strands + Bedrock, called via `backend/app/ai/agentcore.py` with the ECS task IAM role, `{"stream": true}` → SSE) → TTS per sentence → playback with barge-in. Do not build a second live-call agent. The finished transcript goes into the existing pipeline (`POST /v1/demo/calls`, §3/§5A); no new analysis pipeline. `red_flags.py` is checked on every elder line during the call and always forces a 1669 line. `backend/app/ai/live_call.py` + `POST /v1/demo/live/turn` (21 Nov, one Converse call per line) and root `agent.py` are earlier prototypes. **TTS:** ElevenLabs approved 28 Nov, adapter `backend/app/ai/tts.py` not built yet (answers are text for now); key server-side only, in Secrets Manager. |
| Development order | **CLAUDE.md §00.3, in order, no skipping:** phases 0–5 first (web call, care pipeline, **per-person memory on AgentCore Memory and the features inspired by overseas services**, demo, 3-user test) → phase 6 full dialect support (waits for the team's word list on 2 Dec) → phase 7 real phone calls (Amazon Connect first, Twilio fallback) last. |
| น้องหลาน's voice | **Male by default** (21 Nov): "ผม" / "ครับ" in every prompt, fixture AI line, web copy and LINE text. **Female option (approved 2 Dec):** the family picks the voice in `/family/settings` (`TTS_VOICE_PRESETS`, Erin); then every spoken line and the family summary use "หนู" / "ค่ะ" ("คะ" in questions): `backend/app/domain/voice_words.py`, `live_call.LINES`, `voice.ts LINES`, agent `prompts.VOICES`. Ready-made voices only, never clone a real person's voice. |
| Dialects | **All regions remain the main selling point and vision** (21 Nov): Central, Isan, Northern, Southern. Full dialect work is phase 6 (Isan word list of 50–100 symptom and danger words in `red_flags.py` from the team on 2 Dec; optional Typhoon Isan ASR on SageMaker). Until then the prompts must still understand basic dialect words, especially danger and symptom words, and `red_flags.py` keeps its phrase lists for every region. Northern/Southern ASR is not in this round (§00.9). |
| Who decides the risk level | **Open — team to decide.** Option A: deterministic rules only. Option B (CLAUDE.md §5A): Bedrock analysis + rules that can only raise, never lower. Until decided, build per CLAUDE.md (B) but keep `red_flags.py` able to work alone. |
| Model | **Forced by the event:** `BEDROCK_MODEL_ID=anthropic.claude-sonnet-5`, Region `ap-southeast-1`. Never `global.` or `apac.` inference profiles (the team account refuses them), and no Haiku/other model unless the organisers change the rule. Applies to `agent.py`, the backend analyzer, and AgentCore. |

## AWS rules of the team account
- Only `ap-southeast-1` (default), `ap-southeast-7`, `us-east-1`. Budget US$500 per team for the programme, keep under US$30/day.
- Sign in with `aws sso login` (profile `default`). Never create or paste access keys.
- See `.kiro/steering/aws.md` for how Kiro must use the AWS MCP server.

## Commands
- Live call (terminal): `uv run agent.py` or `uv run agent.py e2` (repo root). Bedrock test: `uv run check_bedrock.py`.
- Backend / frontend dev, lint and tests: see `README.md` and CLAUDE.md §13.

## Privacy
- Seed data only (made-up people). Never real names, addresses, phone numbers or health data — not in code, data files, prompts or chats.

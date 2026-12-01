"""Application settings loaded from environment (see CLAUDE.md §11)."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DEMO_PASSWORD = "demo-password"  # noqa: S105 - the public dev/test password, refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: Literal["development", "production"] = "development"
    repo_driver: Literal["memory", "dynamodb"] = "memory"
    dynamodb_table: str = "larntorha"
    dynamodb_endpoint_url: str | None = None  # DynamoDB Local in dev only
    aws_region: str = "ap-southeast-1"

    session_secret: str = ""
    calls_api_token: str = ""
    internal_api_token: str = ""
    line_channel_access_token: str = ""
    line_channel_secret: str = ""
    app_base_url: str = "http://localhost:3000"
    # Public HTTPS folder holding the LINE card header images ({kind}.png), e.g. GitHub raw of
    # backend/app/static/cards, S3/CloudFront, or {backend}/static/cards. Empty = plain header.
    card_image_base_url: str = ""
    # LINE Login channel that owns the LIFF app of the family dashboard (verifies LIFF ID tokens).
    # Must be under the same LINE provider as the Messaging API channel so userIds match.
    line_login_channel_id: str = ""
    # LIFF app of /family (its endpoint); "น้องหลานโทรมา" opens liff.line.me/<id>/call (§00.1)
    liff_id: str = ""
    # อสม. accounts from scripts/create_osm.py, loaded at startup (memory repo only, git-ignored).
    osm_accounts_file: str = "data/osm_accounts.json"
    seed_demo: bool = True
    # Dev only: LINE userIds (comma separated) linked to the demo guardian on seed. Ignored in prod.
    line_to_user_ids: str = ""
    demo_mode: bool = False

    ai_provider: Literal["bedrock", "fake"] = "fake"
    bedrock_region: str = "ap-southeast-1"
    bedrock_model_id: str = ""
    bedrock_guardrail_id: str = ""
    bedrock_guardrail_version: str = ""
    bedrock_timeout_sec: float = 20.0
    # /demo live call: น้องหลาน on Amazon Bedrock AgentCore Runtime (empty = Converse in-process).
    agentcore_runtime_arn: str = ""
    # AgentCore Memory (ElderMemory) for per-elder memory, §00.10. Empty = no long-term memory.
    elder_memory_id: str = ""
    # Amazon Transcribe custom vocabulary for th-TH (scripts/transcribe_vocab.py). Empty = none.
    transcribe_vocabulary: str = ""
    # Ready-made voices families may pick (never a cloned real voice), JSON
    # {"key": {"label": "…", "voice_id": "…"}}. ELEVENLABS_VOICE_ID is always the "default".
    tts_voice_presets: str = ""
    # The 5-minute check of a red alert (§00.2): EventBridge Scheduler -> Lambda. Empty = the
    # Dashboard works it out from the time alone (also the fallback if scheduling fails).
    escalation_lambda_arn: str = ""
    escalation_role_arn: str = ""
    retain_transcript_days: int = 0
    rolling_memory_enabled: bool = False
    # Code review S2: the demo อสม.'s password. "demo-password" in dev/tests only; production
    # gets a generated one from Secrets Manager (stack secret DemoOsmPassword).
    demo_osm_password: str = DEV_DEMO_PASSWORD

    # น้องหลาน's voice (CLAUDE.md §00.1). fake = silent audio for dev/tests, no network.
    tts_provider: Literal["fake", "elevenlabs"] = "fake"
    elevenlabs_api_key: str = ""  # Secrets Manager on ECS; never in the page or the repo
    elevenlabs_voice_id: str = ""  # a premade voice from the ElevenLabs library (no cloning)
    # Cheapest Thai-capable model as of 2026-11-28 (Flash/Turbo v2.5 have no Thai).
    elevenlabs_model_id: str = "eleven_v4_turbo"
    tts_timeout_sec: float = 8.0
    tts_cache_bucket: str = ""  # S3 bucket for spoken sentences; empty = in-memory cache
    tts_max_chars_per_call: int = 1500
    # Request limits (CLAUDE.md §00.4 M2): per user (hashed session from Next.js) or per IP.
    demo_requests_per_min: int = (
        30  # every /v1/demo/* call: live turns (Bedrock/AgentCore), TTS, STT
    )
    max_call_sec: int = 600  # one call at most 10 minutes (TTS stops speaking after that)

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @model_validator(mode="after")
    def _check_production(self) -> "Settings":
        if not self.is_production:
            return self
        problems: list[str] = []
        for name in ("session_secret", "calls_api_token", "internal_api_token"):
            if len(getattr(self, name)) < 32:
                problems.append(f"{name.upper()} must be at least 32 characters")
        for name in ("line_channel_access_token", "line_channel_secret"):
            if not getattr(self, name):
                problems.append(f"{name.upper()} is required")
        if self.repo_driver == "memory":
            problems.append("REPO_DRIVER=memory is not allowed in production")
        # §6.5 (decided 2026-11-28): mentors must try the demo at the real link, so production may
        # run DEMO_MODE when the demo data is kept apart (its own อสม. account; the reset clears
        # only that account, which needs DynamoDB), the pages need a login (Next.js) and every
        # /v1/demo/* call is rate limited.
        if self.demo_mode and self.repo_driver != "dynamodb":
            problems.append("DEMO_MODE in production needs REPO_DRIVER=dynamodb")
        if self.demo_mode and not 1 <= self.demo_requests_per_min <= 60:
            problems.append("DEMO_MODE in production needs DEMO_REQUESTS_PER_MIN between 1 and 60")
        if self.seed_demo and not self.demo_mode:
            problems.append("SEED_DEMO in production needs DEMO_MODE (it creates the demo account)")
        # Code review S2: the public dev password would open the real console to anyone.
        if (self.seed_demo or self.demo_mode) and (
            self.demo_osm_password == DEV_DEMO_PASSWORD or len(self.demo_osm_password) < 16
        ):
            problems.append("DEMO_OSM_PASSWORD (16+ characters, not the dev one) is required")
        if self.ai_provider != "bedrock":
            problems.append("AI_PROVIDER must be bedrock in production")
        for name in ("bedrock_model_id", "bedrock_guardrail_id", "bedrock_guardrail_version"):
            if not getattr(self, name):
                problems.append(f"{name.upper()} is required")
        if self.tts_provider == "elevenlabs" and not (
            self.elevenlabs_api_key and self.elevenlabs_voice_id
        ):
            problems.append("ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID are required")
        if problems:
            raise ValueError("; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

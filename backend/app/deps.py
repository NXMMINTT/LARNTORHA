"""Wiring: settings + repo + analyzer + LINE client, built once per app."""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.ai.agentcore import AgentRuntime, make_runtime
from app.ai.analyzer import Analyzer, BedrockAnalyzer
from app.ai.bedrock_client import BedrockSettings, ConverseClient, make_client
from app.ai.fake import FakeAnalyzer
from app.ai.memory import ElderMemoryStore, make_memory, make_translator
from app.ai.memory_notes import DynamoPolicy, LocalPolicy, RollingNotes, make_rolling_notes
from app.ai.tts import TtsService, make_tts
from app.auth import RateLimiter
from app.config import Settings
from app.line_client import LineClient
from app.repo.base import Repo
from app.repo.dynamo import DynamoRepo
from app.repo.memory import MemoryRepo
from app.repo.osm_accounts import load_into
from app.repo.seed import ensure_demo_password, link_demo_line, seed

log = logging.getLogger("larntorha.deps")


@dataclass
class Deps:
    settings: Settings
    repo: Repo
    analyzer: Analyzer
    line: LineClient
    # Bedrock client for the /demo live call (None = scripted fallback, e.g. AI_PROVIDER=fake).
    live_client: ConverseClient | None = None
    # น้องหลาน on AgentCore Runtime for the /demo live call (None = live_client above).
    agent_runtime: AgentRuntime | None = None
    # น้องหลาน's voice for /call (fake by default: no network, no credits).
    tts: TtsService = field(default_factory=lambda: make_tts("fake"))
    # Per-elder memory on AgentCore Memory (None = off: no events written, nothing recalled).
    memory: ElderMemoryStore | None = None
    rolling: RollingNotes | None = None
    login_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(5, 15 * 60))
    register_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(10, 60 * 60))
    # Code review S4: wrong LINE link codes per LINE user (6 digits must not be guessable)
    link_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(5, 15 * 60))
    demo_limiter: RateLimiter = field(default_factory=lambda: RateLimiter(30, 60))


def build_analyzer(s: Settings) -> Analyzer:
    if s.ai_provider == "fake":
        return FakeAnalyzer()
    if not s.bedrock_model_id:
        raise RuntimeError("BEDROCK_MODEL_ID is required when AI_PROVIDER=bedrock")
    return BedrockAnalyzer(
        make_client(s.bedrock_region, s.bedrock_timeout_sec),
        BedrockSettings(s.bedrock_model_id, s.bedrock_guardrail_id, s.bedrock_guardrail_version),
    )


def build_deps(s: Settings) -> Deps:
    repo: Repo
    if s.repo_driver == "dynamodb":
        repo = DynamoRepo(s.dynamodb_table, s.aws_region, s.dynamodb_endpoint_url)
    else:
        repo = MemoryRepo()
    if s.seed_demo and repo.get_osm_by_phone("0812345678") is None:
        seed(repo, password=s.demo_osm_password)
        if not s.is_production:
            link_demo_line(repo, s.line_to_user_ids)
    elif s.seed_demo and ensure_demo_password(repo, s.demo_osm_password):
        log.info("demo account password updated")
    if s.repo_driver != "dynamodb":
        # DynamoDB keeps the accounts in the table (create_osm.py writes there directly).
        load_into(repo, Path(s.osm_accounts_file))
    dry_run = not s.line_channel_access_token and not s.is_production
    return Deps(
        settings=s,
        repo=repo,
        analyzer=build_analyzer(s),
        line=LineClient(s.line_channel_access_token, dry_run=dry_run),
        live_client=(
            make_client(s.bedrock_region, s.bedrock_timeout_sec)
            if s.demo_mode and s.ai_provider == "bedrock" and s.bedrock_model_id
            else None
        ),
        agent_runtime=(
            make_runtime(s.agentcore_runtime_arn, s.aws_region)
            if s.demo_mode and s.ai_provider == "bedrock" and s.agentcore_runtime_arn
            else None
        ),
        tts=make_tts(
            s.tts_provider,
            api_key=s.elevenlabs_api_key,
            voice_id=s.elevenlabs_voice_id,
            model_id=s.elevenlabs_model_id,
            timeout_sec=s.tts_timeout_sec,
            cache_bucket=s.tts_cache_bucket,
            region=s.aws_region,
            max_chars_per_call=s.tts_max_chars_per_call,
            max_call_sec=s.max_call_sec,
            audio_tags_enabled=s.demo_mode,
        ),
        demo_limiter=RateLimiter(s.demo_requests_per_min, 60),
        rolling=(
            make_rolling_notes(
                s.elder_memory_id,
                s.aws_region,
                DynamoPolicy(repo.client, s.dynamodb_table)
                if isinstance(repo, DynamoRepo)
                else LocalPolicy(),
            )
            if s.rolling_memory_enabled and s.elder_memory_id
            else None
        ),
        memory=(
            make_memory(
                s.elder_memory_id,
                s.aws_region,
                make_translator(
                    make_client(s.bedrock_region, s.bedrock_timeout_sec), s.bedrock_model_id
                )
                if s.ai_provider == "bedrock" and s.bedrock_model_id
                else None,
            )
            if s.elder_memory_id
            else None
        ),
    )

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_reports_fake_provider() -> None:
    client = TestClient(create_app(Settings(_env_file=None)))
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "bedrock": "fake"}


def test_production_refuses_incomplete_config() -> None:
    with pytest.raises(ValueError, match="SESSION_SECRET"):
        Settings(_env_file=None, env="production")


def test_production_refuses_memory_repo_and_demo_mode() -> None:
    strong = "x" * 32
    with pytest.raises(ValueError) as exc:
        Settings(
            _env_file=None,
            env="production",
            session_secret=strong,
            calls_api_token=strong,
            internal_api_token=strong,
            line_channel_access_token="t",
            line_channel_secret="s",
            repo_driver="memory",
            demo_mode=True,
            ai_provider="bedrock",
            bedrock_model_id="m",
            bedrock_guardrail_id="g",
            bedrock_guardrail_version="1",
        )
    msg = str(exc.value)
    assert "REPO_DRIVER=memory" in msg
    assert "DEMO_MODE" in msg


def _prod(**kw: object) -> Settings:
    strong = "x" * 32
    base: dict[str, object] = {
        "env": "production",
        "session_secret": strong,
        "calls_api_token": strong,
        "internal_api_token": strong,
        "line_channel_access_token": "t",
        "line_channel_secret": "s",
        "repo_driver": "dynamodb",
        "ai_provider": "bedrock",
        "bedrock_model_id": "m",
        "bedrock_guardrail_id": "g",
        "bedrock_guardrail_version": "1",
        "tts_provider": "fake",
    }
    return Settings(_env_file=None, **{**base, **kw})  # type: ignore[arg-type]


def test_production_may_run_the_demo_on_dynamodb_with_a_rate_limit() -> None:
    s = _prod(demo_mode=True, seed_demo=True, demo_osm_password="A1b2C3d4E5f6G7h8J9")
    assert s.is_production and s.demo_mode


def test_production_demo_needs_a_rate_limit() -> None:
    with pytest.raises(ValueError, match="DEMO_REQUESTS_PER_MIN"):
        _prod(demo_mode=True, demo_requests_per_min=0)


def test_production_seed_needs_demo_mode() -> None:
    with pytest.raises(ValueError, match="SEED_DEMO"):
        _prod(seed_demo=True)

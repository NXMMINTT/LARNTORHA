"""Code review S2: the demo อสม.'s password is not the public "demo-password" in production."""

from typing import Any

import pytest

from app.auth import verify_password
from app.config import DEV_DEMO_PASSWORD, Settings
from app.repo.memory import MemoryRepo
from app.repo.seed import OSM_ID, ensure_demo_password, seed

PROD: dict[str, Any] = {
    "_env_file": None,
    "env": "production",
    "repo_driver": "dynamodb",
    "session_secret": "s" * 32,
    "calls_api_token": "c" * 32,
    "internal_api_token": "i" * 32,
    "line_channel_access_token": "x",
    "line_channel_secret": "y",
    "ai_provider": "bedrock",
    "bedrock_model_id": "m",
    "bedrock_guardrail_id": "g",
    "bedrock_guardrail_version": "1",
    "demo_mode": True,
    "seed_demo": True,
}


@pytest.mark.parametrize("pw", [DEV_DEMO_PASSWORD, "short-one"])
def test_production_refuses_the_dev_or_a_short_demo_password(pw: str) -> None:
    with pytest.raises(ValueError, match="DEMO_OSM_PASSWORD"):
        Settings(**PROD, demo_osm_password=pw)


def test_production_starts_with_a_generated_password() -> None:
    assert Settings(**PROD, demo_osm_password="A1b2C3d4E5f6G7h8J9").demo_mode


def test_existing_demo_account_gets_the_new_password_and_reset_keeps_it() -> None:
    repo = MemoryRepo()
    seed(repo)  # as the table was: seeded with the dev password
    new = "A1b2C3d4E5f6G7h8J9"
    assert ensure_demo_password(repo, new) is True
    osm = repo.get_osm(OSM_ID)
    assert osm and verify_password(new, osm.password_hash)
    assert not verify_password(DEV_DEMO_PASSWORD, osm.password_hash)
    assert ensure_demo_password(repo, new) is False  # nothing to do the next start
    repo.clear_demo(OSM_ID)
    seed(repo, password=new)  # the demo reset seeds again with the configured password
    osm = repo.get_osm(OSM_ID)
    assert osm and verify_password(new, osm.password_hash)

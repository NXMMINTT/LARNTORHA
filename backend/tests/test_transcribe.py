import hashlib
import hmac
from datetime import UTC, datetime
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
from botocore.credentials import Credentials, ReadOnlyCredentials
from botocore.exceptions import NoCredentialsError
from fastapi.testclient import TestClient

from app.ai.transcribe import presign_transcribe_url
from app.config import Settings
from app.main import create_app

NOW = datetime(2026, 11, 21, 10, 20, 30, tzinfo=UTC)
SECRET = "fake-secret-never-in-url"


@pytest.mark.parametrize("token", [None, "fake/session+token=="])
def test_presign(token: str | None) -> None:
    credentials = ReadOnlyCredentials("FAKEACCESSKEY", SECRET, token)
    url = presign_transcribe_url(credentials, "ap-southeast-1", NOW)
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    assert parsed.scheme == "wss"
    assert parsed.hostname == "transcribestreaming.ap-southeast-1.amazonaws.com"
    assert parsed.port == 8443
    assert parsed.path == "/stream-transcription-websocket"
    assert query["language-code"] == ["th-TH"]
    assert query["media-encoding"] == ["pcm"]
    assert query["sample-rate"] == ["16000"]
    assert query["X-Amz-Algorithm"] == ["AWS4-HMAC-SHA256"]
    assert query["X-Amz-Date"] == ["20261121T102030Z"]
    assert query["X-Amz-Expires"] == ["300"]
    assert query["X-Amz-SignedHeaders"] == ["host"]
    assert query["X-Amz-Credential"] == [
        "FAKEACCESSKEY/20261121/ap-southeast-1/transcribe/aws4_request"
    ]
    assert len(query["X-Amz-Signature"][0]) == 64
    assert SECRET not in unquote(url)
    if token is not None:
        assert unquote(query["X-Amz-Security-Token"][0]) == token
        assert "token%3D%3D" in url and "%253D" not in url
    else:
        assert "X-Amz-Security-Token" not in query
    assert presign_transcribe_url(credentials, "ap-southeast-1", NOW) == url

    # Independently verify the signature, including the port and SHA256(empty) payload.
    canonical_query = "&".join(
        sorted(pair for pair in parsed.query.split("&") if not pair.startswith("X-Amz-Signature="))
    )
    canonical = "\n".join(
        [
            "GET",
            parsed.path,
            canonical_query,
            f"host:{parsed.netloc}\n",
            "host",
            hashlib.sha256(b"").hexdigest(),
        ]
    )
    scope = "20261121/ap-southeast-1/transcribe/aws4_request"
    canonical_hash = hashlib.sha256(canonical.encode()).hexdigest()
    to_sign = f"AWS4-HMAC-SHA256\n20261121T102030Z\n{scope}\n{canonical_hash}"
    key = f"AWS4{SECRET}".encode()
    for part in scope.split("/"):
        key = hmac.digest(key, part.encode(), "sha256")
    assert query["X-Amz-Signature"] == [hmac.new(key, to_sign.encode(), "sha256").hexdigest()]


@pytest.fixture
def client() -> TestClient:
    return TestClient(
        create_app(
            Settings(
                _env_file=None,
                demo_mode=True,
                seed_demo=False,
                internal_api_token="internal",
                ai_provider="fake",
            )
        )
    )


def test_session_uses_default_credentials(client: TestClient) -> None:
    with patch("app.routers.demo.boto3.Session") as session:
        session.return_value.get_credentials.return_value = Credentials("FAKEACCESSKEY", SECRET)
        response = client.post("/v1/demo/stt/session", headers={"X-Internal-Token": "internal"})
    assert response.status_code == 200
    data = response.json()
    assert data == {
        "url": data["url"],
        "expires_in": 300,
        "sample_rate": 16000,
        "language": "th-TH",
    }
    assert urlsplit(data["url"]).hostname == "transcribestreaming.ap-southeast-1.amazonaws.com"
    session.assert_called_once_with()


@pytest.mark.parametrize("unavailable", [None, NoCredentialsError()])
def test_session_unavailable(client: TestClient, unavailable: NoCredentialsError | None) -> None:
    with patch("app.routers.demo.boto3.Session") as session:
        session.return_value.get_credentials = Mock(return_value=None, side_effect=unavailable)
        response = client.post("/v1/demo/stt/session", headers={"X-Internal-Token": "internal"})
    assert response.status_code == 503
    assert response.json() == {"error": "stt_unavailable"}


def test_session_requires_internal_token(client: TestClient) -> None:
    with patch("app.routers.demo.boto3.Session") as session:
        assert client.post("/v1/demo/stt/session").status_code == 401
        session.assert_not_called()


def test_session_disabled_outside_demo() -> None:
    client = TestClient(create_app(Settings(_env_file=None, demo_mode=False, seed_demo=False)))
    with patch("app.routers.demo.boto3.Session") as session:
        assert client.post("/v1/demo/stt/session").status_code == 404
        session.assert_not_called()

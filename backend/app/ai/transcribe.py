"""Pure, local SigV4 presigning for the demo's Transcribe WebSocket."""

from datetime import UTC, datetime
from typing import cast

from botocore.auth import SigV4QueryAuth
from botocore.awsrequest import AWSRequest
from botocore.credentials import ReadOnlyCredentials


def presign_transcribe_url(
    credentials: ReadOnlyCredentials, region: str, now: datetime, vocabulary: str = ""
) -> str:
    params = {"language-code": "th-TH", "media-encoding": "pcm", "sample-rate": "16000"}
    if vocabulary:  # custom vocabulary: words elders say often (scripts/transcribe_vocab.py)
        params["vocabulary-name"] = vocabulary
    request = AWSRequest(
        method="GET",
        url=f"wss://transcribestreaming.{region}.amazonaws.com:8443/stream-transcription-websocket",
        params=params,
    )
    signer = SigV4QueryAuth(credentials, "transcribe", region, expires=300)
    # Follow add_auth's signing steps with an injected clock, without global patches or logging
    # the canonical request (which contains the task role's session token).
    request.context["timestamp"] = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    signer._modify_request_before_signing(request)  # type: ignore[attr-defined]
    # Standard single encoding. Double-encoding '=' in the session token (%253D) is refused by
    # Transcribe: "The security token included in the request is invalid" (checked 2026-11-21).
    canonical = signer.canonical_request(request)
    signature = signer.signature(signer.string_to_sign(request, canonical), request)
    signer._inject_signature_to_request(request, signature)  # type: ignore[attr-defined]
    return cast(str, request.url)

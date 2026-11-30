"""Create or update the Amazon Transcribe custom vocabulary (th-TH) used by the call's speech input.
There is no CloudFormation resource for it, so this script is the infrastructure step (idempotent):
    uv run python scripts/transcribe_vocab.py            # create or update, wait until READY
    uv run python scripts/transcribe_vocab.py --check    # show the state only
Then set the stack parameter TranscribeVocabulary=larntorha-th (env TRANSCRIBE_VOCABULARY).
Custom vocabularies cost nothing extra (Transcribe is billed per streamed second as before).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

NAME = "larntorha-th"
FILE = Path(__file__).resolve().parents[1] / "app" / "data" / "transcribe_vocab_th.txt"


def phrases() -> list[str]:
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            # Transcribe's Thai alphabet has no SARA AM (U+0E33): write it as NIKHAHIT + SARA AA.
            out.append(line.replace(" ", "-").replace("\u0e33", "\u0e4d\u0e32"))
    return list(dict.fromkeys(out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="ap-southeast-1")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    tr = boto3.client("transcribe", region_name=args.region)
    try:
        state = tr.get_vocabulary(VocabularyName=NAME)["VocabularyState"]
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("BadRequestException", "NotFoundException"):
            raise
        state = None
    if args.check:
        print(NAME, state or "missing")
        return 0
    words = phrases()
    if state is None:
        tr.create_vocabulary(VocabularyName=NAME, LanguageCode="th-TH", Phrases=words)
    else:
        tr.update_vocabulary(VocabularyName=NAME, LanguageCode="th-TH", Phrases=words)
    for _ in range(60):
        info = tr.get_vocabulary(VocabularyName=NAME)
        if info["VocabularyState"] in ("READY", "FAILED"):
            break
        time.sleep(5)
    print(NAME, info["VocabularyState"], f"{len(words)} phrases", info.get("FailureReason", ""))
    return 0 if info["VocabularyState"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())

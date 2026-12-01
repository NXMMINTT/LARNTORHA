"""Put a voice's fixed lines into the production TTS cache (S3) before its first call (2 Dec).

The first piece of the greeting, fillers, acknowledgements, fallbacks and the forced 1669/1323
lines are fixed text. With the audio already cached they play the moment they are needed, even
on the first call with a new voice. Each line is billed once (ElevenLabs), then served from S3.

    cd backend && uv run python scripts/warm_voice_cache.py --gender female            # Erin
    cd backend && uv run python scripts/warm_voice_cache.py --gender male              # Fee

Reads the stack parameters of larntorha-app (voice ids, model, cache bucket) and the ElevenLabs
key from Secrets Manager; the key is never printed. Lines with {n} (the elder's name) are skipped.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.live_call import LINES, intro_line
from app.ai.tts import make_tts
from app.domain.assistant_settings import voice_presets

REGION = "ap-southeast-1"
VOICE_TS = (
    Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "call" / "voice.ts"
)


def page_lines(gender: str) -> list[str]:
    """The /call page's spoken fixed lines for this voice, read from voice.ts."""
    src = VOICE_TS.read_text(encoding="utf-8")
    out: list[str] = []
    moods = re.search(
        rf"\n  {gender}: \{{\n(.*?)\n  \}},", src[src.index("FILLER_MOODS_BY") :], re.S
    )
    lines = re.search(
        rf"\n  {gender}: \{{\n(.*?)\n  \}},", src[src.index("export const LINES") :], re.S
    )
    for block in (moods, lines):
        if block is None:
            raise SystemExit(f"no {gender} block in voice.ts")
        for key, text in re.findall(r'(\w+): "([^"]+)"', block.group(1)):
            if key not in ("sorry", "calling", "thanks", "tomorrow"):  # shown, not spoken
                out.append(text)
        out += re.findall(r'"([^"]+)"', "".join(re.findall(r"\[([^\]]*)\]", block.group(1))))
    if gender == "male":
        out += re.findall(r'export const (?:DEFAULT_INTRO|OPENING_FALLBACK) = "([^"]+)"', src)
    for line in re.findall(r'\[/[^\]]*?/, "([^"]+)"\]', src):  # topic acknowledgements
        out.append(line.replace("เหรอครับ", "เหรอคะ") if gender == "female" else line)
    return [t for t in dict.fromkeys(out) if "{n}" not in t and not t.isupper()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gender", choices=["male", "female"], required=True)
    ap.add_argument("--dry-run", action="store_true", help="only list the lines")
    args = ap.parse_args()

    backend = [v for k, v in LINES[args.gender].items() if k not in ("intro", "script_open")]
    lines = list(dict.fromkeys([intro_line(None, args.gender), *backend, *page_lines(args.gender)]))
    print(f"{args.gender}: {len(lines)} lines, {sum(map(len, lines))} characters")
    if args.dry_run:
        print("\n".join(lines))
        return 0

    cfn = boto3.client("cloudformation", region_name=REGION)
    params = {
        p["ParameterKey"]: p.get("ParameterValue", "")
        for p in cfn.describe_stacks(StackName="larntorha-app")["Stacks"][0]["Parameters"]
    }
    presets = voice_presets(params.get("TtsVoicePresets", ""), params["ElevenLabsVoiceId"])
    preset = next((v for v in presets.values() if v["gender"] == args.gender), None)
    if preset is None:
        print(
            f"no {args.gender} voice in TtsVoicePresets (deploy the stack first)", file=sys.stderr
        )
        return 1

    secret = boto3.client("secretsmanager", region_name=REGION).get_secret_value(
        SecretId=params["ElevenLabsSecretArn"]
    )
    tts = make_tts(
        "elevenlabs",
        api_key=json.loads(secret["SecretString"])["ELEVENLABS_API_KEY"],
        voice_id=params["ElevenLabsVoiceId"],
        model_id=params.get("ElevenLabsModelId") or "eleven_v4_turbo",
        cache_bucket=params["TtsCacheBucket"],
        region=REGION,
    )
    made = cached = failed = 0
    for text in lines:
        speech = tts.speak(f"warmcache_{uuid.uuid4().hex[:16]}", text, preset["voice_id"])
        if speech.audio is None:
            failed += 1
            print(f"  ✗ {speech.reason}: {text}")
        elif speech.cached:
            cached += 1
        else:
            made += 1
    print(f"new {made} · already cached {cached} · failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

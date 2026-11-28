"""Tester accounts for the user-test days (1-2 Dec, CLAUDE.md 00.3 phase 5).

Each tester is an อสม. account with 2 made-up elders of their own, so testers never see each
other's calls and the demo reset (which clears only the demo account) never touches them.
Passwords are random and go to AWS Secrets Manager only (never printed, never in git):

    cd backend
    uv run python scripts/create_testers.py --table <app table> --count 5
    uv run python scripts/create_testers.py --table <app table> --count 5 --dry   # show plan only

Read the passwords (person running the test day):
    aws secretsmanager get-secret-value --secret-id larntorha/testers
        --query SecretString --output text      (one line)

Usernames are made-up 10-digit numbers 09900000NN: used only to log in, never called.
Running it again keeps existing testers (their passwords stay as they are in the secret).
"""

import argparse
import json
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3
from botocore.exceptions import ClientError

from app.domain.models import Consents, Elder, Guardian, Medication
from app.repo.dynamo import DynamoRepo
from app.repo.osm_accounts import create_in_repo

SECRET = "larntorha/testers"  # noqa: S105 -- the secret's name, not a password
ELDERS = (  # made-up people only
    ("ยายทดสอบ", 76, "09:00", [("ยาความดัน", ["08:00"])]),
    ("ตาทดสอบ", 81, "10:00", [("ยาเบาหวาน", ["07:30", "18:00"])]),
)


def phone(n: int) -> str:
    return f"09900000{n:02d}"


def load_secret(sm: object) -> dict[str, str]:
    try:
        raw = sm.get_secret_value(SecretId=SECRET)["SecretString"]  # type: ignore[attr-defined]
        return dict(json.loads(raw))
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceNotFoundException":
            return {}
        raise


def save_secret(sm: object, data: dict[str, str]) -> None:
    body = json.dumps(data, ensure_ascii=False, sort_keys=True)
    try:
        sm.put_secret_value(SecretId=SECRET, SecretString=body)  # type: ignore[attr-defined]
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        sm.create_secret(  # type: ignore[attr-defined]
            Name=SECRET,
            Description="LarnTorHa tester logins (username = made-up phone): user-test days",
            SecretString=body,
            Tags=[{"Key": "project", "Value": "larntorha"}],
        )


def add_elders(repo: DynamoRepo, osm_id: str, n: int, now: datetime) -> None:
    for k, (name, age, call_time, meds) in enumerate(ELDERS):
        eid = f"eld_tester{n:02d}{'ab'[k]}"
        if repo.get_elder(eid):
            continue
        elder = Elder(
            id=eid,
            name=f"{name} {n}",
            age=age,
            phone=f"099100{n:02d}{k:02d}",
            osm_id=osm_id,
            call_time=call_time,
            plan="standard",
            medications=[Medication(name=m, times=t) for m, t in meds],
            consents=Consents(
                record_conversation=True,
                family_summary=True,
                osm_share=True,
                screening_2q=False,
                given_at=now,
                voice_confirmed_at=now,
            ),
            created_at=now,
        )
        guardian = Guardian(
            id=f"gdn_tester{n:02d}{'ab'[k]}",
            elder_id=eid,
            name=f"ลูกหลานทดสอบ {n}",
            phone=f"099200{n:02d}{k:02d}",
            relation="ลูกสาว",
            line_link_code=f"LTH-{900000 + n * 10 + k}",
            line_link_code_expires_at=now + timedelta(days=14),
            created_at=now,
        )
        repo.create_registration(elder, guardian)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--table", required=True)
    ap.add_argument("--region", default="ap-southeast-1")
    ap.add_argument("--count", type=int, default=5, choices=range(1, 11))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    now = datetime.now(UTC)
    if a.dry:
        for n in range(1, a.count + 1):
            print(f"tester {n}: login {phone(n)} · elders eld_tester{n:02d}a/b")
        return 0
    repo = DynamoRepo(a.table, a.region)
    sm = boto3.client("secretsmanager", region_name=a.region)
    passwords = load_secret(sm)
    for n in range(1, a.count + 1):
        user = phone(n)
        osm = repo.get_osm_by_phone(user)
        if osm is None:
            pw = secrets.token_urlsafe(12)
            osm = create_in_repo(repo, f"ผู้ทดสอบ {n}", user, "ต.ทดสอบ", pw)
            passwords[user] = pw
            print(f"สร้าง tester {n}: {user}")
        else:
            print(f"มีอยู่แล้ว tester {n}: {user}")
        add_elders(repo, osm.id, n, now)
    save_secret(sm, passwords)
    print(f"รหัสผ่านอยู่ใน Secrets Manager: {SECRET} (ไม่ได้พิมพ์ออกมา)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

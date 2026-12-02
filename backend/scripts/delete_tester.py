"""Delete everything of one tester (or all testers) with one command (§00.3 phase 5, PDPA).

Removes the tester's อสม. account, consent, their made-up elders with every item under them
(calls, guardians, alerts, follow-ups, settings, questions, transcripts), the lookups that point
to them, the usage counters of their calls, the AgentCore Memory records + events of their
elders (including the rolling notes of §00.10), and their password in Secrets Manager.

    cd backend
    uv run python scripts/delete_tester.py --table <app table> --phone 0990000001     # dry run
    uv run python scripts/delete_tester.py --table <app table> --phone 0990000001 --yes   # delete
    uv run python scripts/delete_tester.py --table <app table> --all-testers --yes

Only accounts whose username starts with the tester prefix (09900000) can be deleted here.
Memory is cleaned when --memory-id is given (the ElderMemory id).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boto3
from botocore.exceptions import ClientError

from app.ai.memory import make_memory
from app.ai.memory_notes import DynamoPolicy, make_rolling_notes
from app.domain.models import TESTER_PHONE_PREFIX
from app.repo.dynamo import DynamoRepo, _encode, _key
from app.services.consent import erase_conversation

SECRET = "larntorha/testers"  # noqa: S105 - the secret's name


def plan(repo: DynamoRepo, phone: str) -> dict[str, object] | None:
    osm = repo.get_osm_by_phone(phone)
    if osm is None:
        return None
    elders = repo.list_elders_by_osm(osm.id)
    calls = {e.id: [c.id for c in repo.list_calls(e.id, 1000)] for e in elders}
    return {"osm": osm, "elders": elders, "calls": calls}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--table", required=True)
    ap.add_argument("--region", default="ap-southeast-1")
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--phone")
    who.add_argument("--all-testers", action="store_true")
    ap.add_argument("--memory-id", default="")
    ap.add_argument("--yes", action="store_true", help="really delete (default: only show)")
    a = ap.parse_args()
    phones = (
        [f"{TESTER_PHONE_PREFIX}{n:02d}" for n in range(1, 100)] if a.all_testers else [a.phone]
    )
    if not all(p.startswith(TESTER_PHONE_PREFIX) for p in phones):
        sys.exit(f"ลบได้เฉพาะบัญชีผู้ทดสอบ (ขึ้นต้น {TESTER_PHONE_PREFIX})")
    repo = DynamoRepo(a.table, a.region)
    memory = make_memory(a.memory_id, a.region) if a.memory_id else None
    # Rolling notes live in their own hashed namespace: forget_all() does not reach them.
    rolling = (
        make_rolling_notes(a.memory_id, a.region, DynamoPolicy(repo.client, repo.table_name))
        if a.memory_id
        else None
    )
    sm = boto3.client("secretsmanager", region_name=a.region)
    found = 0
    failures = 0
    for phone in phones:
        p = plan(repo, phone)
        if p is None:
            continue
        found += 1
        osm, elders, calls = p["osm"], p["elders"], p["calls"]
        n_calls = sum(len(v) for v in calls.values())  # type: ignore[union-attr]
        print(f"{phone}: {len(elders)} elders, {n_calls} calls")  # type: ignore[arg-type]
        if not a.yes:
            continue
        for e in elders:  # type: ignore[union-attr]
            # The same deletion as a consent withdrawal (services/consent.py), before clear_demo
            # (which then drops the rolling-notes policy item with everything else).
            erased = erase_conversation(repo, memory, rolling, e.id)
            if erased["failed"]:
                print(f"  {e.id}: ลบไม่สำเร็จ {', '.join(erased['failed'])} — รันคำสั่งนี้ใหม่")
                failures += 1
            for cid in calls[e.id]:  # type: ignore[index]
                raw = cid.removeprefix("demo_")
                repo.client.delete_item(
                    TableName=repo.table_name, Key=_encode(_key(f"USAGE#{raw}", "USAGE"))
                )
        deleted = repo.clear_demo(osm.id)  # type: ignore[union-attr]  # one account + its elders
        try:
            pw = json.loads(sm.get_secret_value(SecretId=SECRET)["SecretString"])
            if pw.pop(phone, None) is not None:
                sm.put_secret_value(SecretId=SECRET, SecretString=json.dumps(pw, sort_keys=True))
        except ClientError:
            pass
        print(f"  deleted {deleted} items" + (" + memory" if memory else ""))
    if not found:
        print("ไม่พบบัญชีผู้ทดสอบ")
    elif not a.yes:
        print("(ยังไม่ได้ลบ ใส่ --yes เพื่อลบจริง)")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Cost per call / per user per month (M3, CLAUDE.md §00.8) from measured usage.

Usage counters come from services/usage.py (saved on each demo/test call as `metrics`, u_* keys).
Prices are in app/data/cost_prices.json (marked "verify" where the AWS bill must confirm them).

    uv run python scripts/cost_report.py --measured ../docs/cost-measured.json
    uv run python scripts/cost_report.py --dynamo            # calls with metrics in DynamoDB
    uv run python scripts/cost_report.py --bill              # + last 30 days from Cost Explorer

Assumption from the brief: 1 call a day, 3 minutes each (30 calls a month per user).
"""

import argparse
import json
import os
import statistics
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from app.services.cost import PRICES, call_cost, load_prices  # noqa: E402

CALL_SEC = 180
CALLS_PER_MONTH = 30
SCALES = (1, 100, 1_000, 10_000)


def normalize(row: dict[str, float]) -> dict[str, float]:
    """Scale a call's counters to a 3-minute call (variable parts only)."""
    dur = row.get("duration_sec", 0)
    if not dur:
        return row
    f = CALL_SEC / dur
    return {k: (v * f if k not in ("duration_sec",) else CALL_SEC) for k, v in row.items()}


def from_dynamo(table: str, region: str) -> list[dict[str, float]]:
    import boto3
    from boto3.dynamodb.types import TypeDeserializer

    client, de = boto3.client("dynamodb", region_name=region), TypeDeserializer()
    rows, kw = [], {}
    while True:
        page = client.scan(
            TableName=table,
            FilterExpression="begins_with(SK, :c) AND attribute_exists(#d.#m)",
            ExpressionAttributeNames={"#d": "data", "#m": "metrics"},
            ExpressionAttributeValues={":c": {"S": "CALL#"}},
            **kw,
        )
        for item in page.get("Items", []):
            m = de.deserialize(item["data"]).get("metrics") or {}
            if any(k.startswith("u_") for k in m):
                rows.append({k: float(v) for k, v in m.items()})
        if "LastEvaluatedKey" not in page:
            return rows
        kw = {"ExclusiveStartKey": page["LastEvaluatedKey"]}


def bill(region: str) -> list[tuple[str, float]]:
    import boto3

    ce = boto3.client("ce", region_name="us-east-1")
    end = date.today()
    start = end - timedelta(days=30)
    r = ce.get_cost_and_usage(
        TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    total: dict[str, float] = {}
    for period in r["ResultsByTime"]:
        for g in period["Groups"]:
            total[g["Keys"][0]] = total.get(g["Keys"][0], 0) + float(
                g["Metrics"]["UnblendedCost"]["Amount"]
            )
    return sorted(((k, v) for k, v in total.items() if v >= 0.005), key=lambda kv: -kv[1])


def report(rows: list[dict[str, float]], p: dict[str, Any]) -> str:
    rate = p["usd_to_thb"]
    costs = [call_cost(normalize(r), p) for r in rows]
    parts = list(costs[0])
    per_call = {k: statistics.mean(c[k] for c in costs) for k in parts}
    call_usd = sum(per_call.values())
    fixed = sum(p["fixed_monthly"].values())
    out = [
        f"ข้อมูลจาก {len(rows)} สาย (ปรับเป็นสายละ {CALL_SEC // 60} นาที) · "
        f"อัตรา {rate} บาท/USD · สร้างเมื่อ {datetime.now(UTC):%Y-%m-%d %H:%M} UTC",
        "",
        "### ต้นทุนต่อสาย (ผันแปร)",
        "",
        "| ส่วน | USD/สาย | บาท/สาย | บาท/ผู้ใช้/เดือน (30 สาย) |",
        "|---|---:|---:|---:|",
    ]
    for k, v in sorted(per_call.items(), key=lambda kv: -kv[1]):
        out.append(f"| {k} | {v:.4f} | {v * rate:.2f} | {v * rate * CALLS_PER_MONTH:.2f} |")
    out.append(
        f"| **รวม** | **{call_usd:.4f}** | **{call_usd * rate:.2f}** | "
        f"**{call_usd * rate * CALLS_PER_MONTH:.2f}** |"
    )
    out += [
        "",
        "### ต่อผู้ใช้ต่อเดือน เมื่อรวมค่าคงที่ (ECS, ALB, CloudWatch, Secrets Manager, CloudFront)",
        "",
        "| ผู้ใช้ | ค่าคงที่/เดือน (บาท) | ผันแปร/เดือน (บาท) | รวม/เดือน (บาท) | **ต่อผู้ใช้/เดือน (บาท)** |",
        "|---:|---:|---:|---:|---:|",
    ]
    for n in SCALES:
        tasks = max(1, -(-n // p["users_per_task"]))
        fixed_n = (fixed + (tasks - 1) * p["fixed_monthly"]["ecs_fargate_1task_1vcpu_2gb"]) * rate
        var_n = call_usd * CALLS_PER_MONTH * n * rate
        out.append(
            f"| {n:,} | {fixed_n:,.0f} | {var_n:,.0f} | {fixed_n + var_n:,.0f} | "
            f"**{(fixed_n + var_n) / n:,.2f}** |"
        )
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--measured", type=Path, help="JSON list of per-call usage counters")
    src.add_argument("--dynamo", action="store_true", help="calls with metrics in DynamoDB")
    ap.add_argument("--table", default=os.environ.get("DYNAMODB_TABLE", "larntorha"))
    ap.add_argument("--region", default="ap-southeast-1")
    ap.add_argument("--prices", type=Path, default=PRICES)
    ap.add_argument(
        "--bill", action="store_true", help="also list the last 30 days from Cost Explorer"
    )
    a = ap.parse_args()
    prices = load_prices(a.prices)
    if a.measured:
        rows = [
            {k: float(v) for k, v in r.items() if isinstance(v, (int, float))}
            for r in json.loads(a.measured.read_text(encoding="utf-8"))
        ]
    else:
        rows = from_dynamo(a.table, a.region)
    if not rows:
        print("ยังไม่มีสายที่มีข้อมูลการใช้งาน", file=sys.stderr)
        return 1
    print(report(rows, prices))
    if a.bill:
        print("\n### บิล AWS 30 วันล่าสุด (Cost Explorer, ทั้งบัญชี)\n")
        print("| บริการ | USD |\n|---|---:|")
        for name, usd in bill(a.region):
            print(f"| {name} | {usd:.2f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

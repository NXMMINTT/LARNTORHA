"""อสม. accounts from scripts/create_osm.py.

REPO_DRIVER=dynamodb: the account goes straight into the table (create_in_repo), so it works on
ECS and survives restarts. REPO_DRIVER=memory: the account goes to a local JSON file
(create_account) that build_deps loads at startup. Both hold scrypt hashes only, never plain
passwords, and the file is git-ignored.
"""

import json
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.auth import hash_password
from app.domain.models import Osm
from app.repo.base import Repo

REFERRAL_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I (CLAUDE.md §4)


def read_accounts(path: Path) -> list[Osm]:
    if not path.exists():
        return []
    return [Osm.model_validate(o) for o in json.loads(path.read_text(encoding="utf-8"))]


def load_into(repo: Repo, path: Path) -> int:
    accounts = read_accounts(path)
    for osm in accounts:
        repo.put_osm(osm)
    return len(accounts)


class AccountError(ValueError):
    pass


def _new_account(
    name: str,
    phone: str,
    tambon: str,
    password: str,
    phone_taken: Callable[[str], bool],
    code_taken: Callable[[str], bool],
) -> Osm:
    if not (len(phone) == 10 and phone.isdigit() and phone.startswith("0")):
        raise AccountError("เบอร์โทรต้องเป็นตัวเลข 10 หลัก ขึ้นต้นด้วย 0")
    if len(password) < 8:
        raise AccountError("รหัสผ่านต้องยาวอย่างน้อย 8 ตัวอักษร")
    if not name.strip() or not tambon.strip():
        raise AccountError("ต้องระบุชื่อและตำบล")
    if phone == "0812345678" or phone_taken(phone):  # 0812345678 = demo อสม. in the seed
        raise AccountError("เบอร์นี้มีบัญชี อสม. แล้ว")
    return Osm(
        id=f"osm_{secrets.token_hex(10)}",
        name=name.strip(),
        phone=phone,
        tambon=tambon.strip(),
        password_hash=hash_password(password),
        referral_code=_referral_code(lambda c: c == "OSM-DEMO" or code_taken(c)),
        created_at=datetime.now(UTC),
    )


def create_account(path: Path, name: str, phone: str, tambon: str, password: str) -> Osm:
    """Memory repo: validate, append to the file and return the new account."""
    accounts = read_accounts(path)
    phones = {o.phone for o in accounts}
    codes = {o.referral_code for o in accounts}
    osm = _new_account(
        name, phone, tambon, password, lambda p: p in phones, lambda c: c in codes
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [o.model_dump(mode="json") for o in [*accounts, osm]]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return osm


def create_in_repo(repo: Repo, name: str, phone: str, tambon: str, password: str) -> Osm:
    """DynamoDB (or any repo): validate against the repo, write the account and return it."""
    osm = _new_account(
        name,
        phone,
        tambon,
        password,
        lambda p: repo.get_osm_by_phone(p) is not None,
        lambda c: repo.get_osm_by_referral(c) is not None,
    )
    repo.put_osm(osm)
    return osm


def _referral_code(taken: Callable[[str], bool]) -> str:
    while True:
        code = "OSM-" + "".join(secrets.choice(REFERRAL_ALPHABET) for _ in range(4))
        if not taken(code):
            return code

"""DynamoDB single-table repository (CLAUDE.md §9)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.config import Config
from botocore.exceptions import ClientError
from pydantic import BaseModel

from app.domain.assistant_settings import AssistantSettings
from app.domain.auto_call import AutoCall
from app.domain.models import (
    CallResult,
    Elder,
    FollowUp,
    Guardian,
    NineQTask,
    NotificationLog,
    Osm,
    PendingFollowUp,
    PendingStatus,
    TesterConsent,
    TranscriptTurn,
    UrgentAlert,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient
    from mypy_boto3_dynamodb.type_defs import TransactWriteItemTypeDef

Item = dict[str, Any]
_serializer = TypeSerializer()
_deserializer = TypeDeserializer()


def _encode(item: Item) -> Item:
    return {key: _serializer.serialize(value) for key, value in item.items()}


def _decode(item: Item) -> Item:
    return {key: _deserializer.deserialize(value) for key, value in item.items()}


def _timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds")


def _key(pk: str, sk: str) -> Item:
    return {"PK": pk, "SK": sk}


def _model_item(pk: str, sk: str, model: BaseModel, **attributes: Any) -> Item:
    return {**_key(pk, sk), "data": model.model_dump(mode="json"), **attributes}


def _lookup(kind: str, value: str, **target: str) -> Item:
    return {**_key(f"LOOKUP#{kind}#{value}", "LOOKUP"), **target}


def _condition_failed(exc: ClientError, index: int) -> bool:
    reasons = exc.response.get("CancellationReasons", [])
    return (
        exc.response["Error"]["Code"] == "TransactionCanceledException"
        and len(reasons) > index
        and reasons[index].get("Code") == "ConditionalCheckFailed"
    )


# Code review R12: boto3 waits 60 s by default; a stuck call must not hold a live call's reply.
DYNAMO_CONFIG = Config(
    connect_timeout=3, read_timeout=10, retries={"mode": "standard", "total_max_attempts": 3}
)


class DynamoRepo:
    def __init__(
        self,
        table_name: str,
        region: str,
        endpoint_url: str | None = None,
        client: "DynamoDBClient | None" = None,
    ) -> None:
        self.table_name = table_name
        self.client = (
            client
            if client is not None
            else boto3.client(
                "dynamodb", region_name=region, endpoint_url=endpoint_url, config=DYNAMO_CONFIG
            )
        )

    def _get(self, pk: str, sk: str) -> Item | None:
        result = self.client.get_item(
            TableName=self.table_name, Key=_encode(_key(pk, sk)), ConsistentRead=True
        )
        item = result.get("Item")
        return _decode(item) if item else None

    def _pointer(self, kind: str, value: str) -> Item | None:
        return self._get(f"LOOKUP#{kind}#{value}", "LOOKUP")

    def _query(self, pk: str, prefix: str, *, index: bool = False) -> Iterator[Item]:
        args: dict[str, Any] = {
            "TableName": self.table_name,
            "KeyConditionExpression": "#pk = :pk AND begins_with(#sk, :prefix)",
            "ExpressionAttributeNames": {
                "#pk": "GSI1PK" if index else "PK",
                "#sk": "GSI1SK" if index else "SK",
            },
            "ExpressionAttributeValues": _encode({":pk": pk, ":prefix": prefix}),
        }
        if index:
            args["IndexName"] = "GSI1"
        else:
            args["ConsistentRead"] = True
        while True:
            page = self.client.query(**args)
            yield from (_decode(item) for item in page.get("Items", []))
            if not page.get("LastEvaluatedKey"):
                break
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _scan(self, prefix: str = "") -> Iterator[Item]:
        args: dict[str, Any] = {"TableName": self.table_name, "ConsistentRead": True}
        if prefix:
            args.update(
                FilterExpression="begins_with(#sk, :prefix)",
                ExpressionAttributeNames={"#sk": "SK"},
                ExpressionAttributeValues=_encode({":prefix": prefix}),
            )
        while True:
            page = self.client.scan(**args)
            yield from (_decode(item) for item in page.get("Items", []))
            # Filtered pages can be empty and still have a continuation key.
            if not page.get("LastEvaluatedKey"):
                break
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _put(self, item: Item, *, absent: bool = False) -> "TransactWriteItemTypeDef":
        action: TransactWriteItemTypeDef = {
            "Put": {"TableName": self.table_name, "Item": _encode(item)}
        }
        if absent:
            action["Put"]["ConditionExpression"] = "attribute_not_exists(#pk)"
            action["Put"]["ExpressionAttributeNames"] = {"#pk": "PK"}
        return action

    def _replace(self, item: Item, previous: Item | None) -> "TransactWriteItemTypeDef":
        action = self._put(item, absent=previous is None)
        if previous is not None:
            # A stale writer must not leave an old link pointer behind after a concurrent edit.
            action["Put"]["ConditionExpression"] = "#data = :previous"
            action["Put"]["ExpressionAttributeNames"] = {"#data": "data"}
            action["Put"]["ExpressionAttributeValues"] = _encode({":previous": previous["data"]})
        return action

    def _delete(self, item: Item) -> "TransactWriteItemTypeDef":
        return {
            "Delete": {
                "TableName": self.table_name,
                "Key": _encode(_key(item["PK"], item["SK"])),
            }
        }

    def _change_lookup(
        self, kind: str, old: str | None, new: str | None, **target: str
    ) -> "list[TransactWriteItemTypeDef]":
        if old == new:
            return []
        actions = []
        if old:
            actions.append(self._delete(_lookup(kind, old)))
        if new:
            actions.append(self._put(_lookup(kind, new, **target), absent=True))
        return actions

    def _find_id(self, prefix: str, model_id: str) -> Item | None:
        # Guardian/task IDs are global in MemoryRepo; §9 has no ID index for either type.
        return next((item for item in self._scan(prefix) if item["data"]["id"] == model_id), None)

    def clear_demo(self, osm_id: str) -> int:
        """Demo reset: delete one อสม. (the demo account), their elders with everything under them,
        and the lookups that point to them. Other accounts (testers, real sign-ups) and the usage
        counters are kept. Returns the number of items deleted."""
        elders = {e.id for e in self.list_elders_by_osm(osm_id)}
        mine = {f"OSM#{osm_id}", *(f"ELDER#{e}" for e in elders)}
        n = 0
        for item in self._scan():
            pk = str(item["PK"])
            if pk in mine or (
                pk.startswith("LOOKUP#")
                and (item.get("osm_id") == osm_id or item.get("elder_id") in elders)
            ):
                self.client.delete_item(
                    TableName=self.table_name, Key=_encode(_key(pk, item["SK"]))
                )
                n += 1
        return n

    def clear(self) -> None:
        """Delete the whole table's contents (tests and local dev only)."""
        for item in self._scan():
            self.client.delete_item(
                TableName=self.table_name, Key=_encode(_key(item["PK"], item["SK"]))
            )

    # OSM
    def get_osm(self, osm_id: str) -> Osm | None:
        item = self._get(f"OSM#{osm_id}", "PROFILE")
        return Osm.model_validate(item["data"]) if item else None

    def _lookup_osm(self, kind: str, value: str) -> Osm | None:
        pointer = self._pointer(kind, value)
        return self.get_osm(pointer["osm_id"]) if pointer else None

    def get_osm_by_phone(self, phone: str) -> Osm | None:
        return self._lookup_osm("PHONE", phone)

    def get_osm_by_referral(self, code: str) -> Osm | None:
        return self._lookup_osm("REF", code)

    def get_osm_by_link_code(self, code: str) -> Osm | None:
        return self._lookup_osm("OSMLINK", code)

    def put_osm(self, osm: Osm) -> None:
        previous = self._get(f"OSM#{osm.id}", "PROFILE")
        old = Osm.model_validate(previous["data"]) if previous else None
        actions = [self._replace(_model_item(f"OSM#{osm.id}", "PROFILE", osm), previous)]
        for kind, field in (
            ("PHONE", "phone"),
            ("REF", "referral_code"),
            ("OSMLINK", "line_link_code"),
        ):
            actions.extend(
                self._change_lookup(
                    kind, getattr(old, field) if old else None, getattr(osm, field), osm_id=osm.id
                )
            )
        self.client.transact_write_items(TransactItems=actions)

    # Elders + guardians
    def get_elder(self, elder_id: str) -> Elder | None:
        item = self._get(f"ELDER#{elder_id}", "PROFILE")
        return Elder.model_validate(item["data"]) if item else None

    def update_elder_consents(self, elder: Elder) -> None:
        """Only the consents of the profile change (the rest of it is left as it is)."""
        self.client.update_item(
            TableName=self.table_name,
            Key=_encode(_key(f"ELDER#{elder.id}", "PROFILE")),
            UpdateExpression="SET #d.#c = :c",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#d": "data", "#c": "consents"},
            ExpressionAttributeValues=_encode({":c": elder.consents.model_dump(mode="json")}),
        )

    def list_elders_by_osm(self, osm_id: str) -> list[Elder]:
        return [
            Elder.model_validate(item["data"])
            for item in self._query(f"OSM#{osm_id}", "ELDER#", index=True)
        ]

    def create_registration(self, elder: Elder, guardian: Guardian) -> None:
        if self._find_id("GUARDIAN#", guardian.id):
            raise ValueError("duplicate id")
        actions = [
            self._put(
                _model_item(
                    f"ELDER#{elder.id}",
                    "PROFILE",
                    elder,
                    # no อสม.: no GSI1 keys, so the elder is on no Dashboard
                    **(
                        {"GSI1PK": f"OSM#{elder.osm_id}", "GSI1SK": f"ELDER#{elder.id}"}
                        if elder.osm_id
                        else {}
                    ),
                ),
                absent=True,
            ),
            self._put(
                _model_item(
                    f"ELDER#{guardian.elder_id}",
                    f"GUARDIAN#{guardian.id}",
                    guardian,
                ),
                absent=True,
            ),
            *self._change_lookup(
                "LINK",
                None,
                guardian.line_link_code,
                elder_id=guardian.elder_id,
                guardian_id=guardian.id,
            ),
        ]
        try:
            self.client.transact_write_items(TransactItems=actions)
        except ClientError as exc:
            if _condition_failed(exc, 0) or _condition_failed(exc, 1):
                raise ValueError("duplicate id") from exc
            if _condition_failed(exc, 2):
                raise ValueError("duplicate link code") from exc
            raise

    def list_guardians(self, elder_id: str) -> list[Guardian]:
        return [
            Guardian.model_validate(item["data"])
            for item in self._query(f"ELDER#{elder_id}", "GUARDIAN#")
        ]

    def get_guardian_by_link_code(self, code: str) -> Guardian | None:
        pointer = self._pointer("LINK", code)
        if pointer is None:
            return None
        item = self._get(f"ELDER#{pointer['elder_id']}", f"GUARDIAN#{pointer['guardian_id']}")
        return Guardian.model_validate(item["data"]) if item else None

    def list_guardians_by_line_user(self, line_user_id: str) -> list[Guardian]:
        return [
            Guardian.model_validate(item["data"])
            for item in self._scan("GUARDIAN#")
            if item["data"]["line_user_id"] == line_user_id
        ]

    def put_guardian(self, guardian: Guardian) -> None:
        item = _model_item(f"ELDER#{guardian.elder_id}", f"GUARDIAN#{guardian.id}", guardian)
        previous = self._get(item["PK"], item["SK"])
        previous = previous or self._find_id("GUARDIAN#", guardian.id)
        old = Guardian.model_validate(previous["data"]) if previous else None
        moved = previous is not None and previous["PK"] != item["PK"]
        actions = [self._replace(item, None if moved else previous)]
        if moved and previous:
            actions.append(self._delete(previous))
        actions.extend(
            self._change_lookup(
                "LINK",
                old.line_link_code if old else None,
                guardian.line_link_code,
                elder_id=guardian.elder_id,
                guardian_id=guardian.id,
            )
        )
        if (
            moved
            and guardian.line_link_code
            and old
            and old.line_link_code == guardian.line_link_code
        ):
            actions.append(
                self._put(
                    _lookup(
                        "LINK",
                        guardian.line_link_code,
                        elder_id=guardian.elder_id,
                        guardian_id=guardian.id,
                    )
                )
            )
        self.client.transact_write_items(TransactItems=actions)

    # Calls
    @staticmethod
    def _call_item(call: CallResult) -> Item:
        return _model_item(
            f"ELDER#{call.elder_id}", f"CALL#{_timestamp(call.started_at)}#{call.id}", call
        )

    def call_exists(self, call_id: str) -> bool:
        return self._pointer("CALLID", call_id) is not None

    def put_call_if_absent(self, call: CallResult) -> bool:
        item = self._call_item(call)
        actions = [
            self._put(item, absent=True),
            self._put(
                _lookup("CALLID", call.id, elder_id=call.elder_id, sk=item["SK"]), absent=True
            ),
        ]
        try:
            self.client.transact_write_items(TransactItems=actions)
        except ClientError as exc:
            if _condition_failed(exc, 1):
                return False
            raise
        return True

    def get_call(self, elder_id: str, call_id: str) -> CallResult | None:
        pointer = self._pointer("CALLID", call_id)
        if pointer is None or pointer["elder_id"] != elder_id:
            return None
        item = self._get(f"ELDER#{elder_id}", pointer["sk"])
        return CallResult.model_validate(item["data"]) if item else None

    def list_calls(self, elder_id: str, limit: int) -> list[CallResult]:
        calls = [
            CallResult.model_validate(item["data"])
            for item in self._query(f"ELDER#{elder_id}", "CALL#")
        ]
        calls.sort(key=lambda call: (call.started_at, call.id), reverse=True)
        return calls[:limit]

    def put_call(self, call: CallResult) -> None:
        item = self._call_item(call)
        pointer = self._pointer("CALLID", call.id)
        actions = [
            self._put(item),
            self._put(
                _lookup("CALLID", call.id, elder_id=call.elder_id, sk=item["SK"]),
                absent=pointer is None,
            ),
        ]
        if pointer and (pointer["elder_id"] != call.elder_id or pointer["sk"] != item["SK"]):
            actions.append(self._delete(_key(f"ELDER#{pointer['elder_id']}", pointer["sk"])))
        self.client.transact_write_items(TransactItems=actions)

    # 9Q tasks
    def list_open_tasks(self, elder_id: str) -> list[NineQTask]:
        return [
            NineQTask.model_validate(item["data"])
            for item in self._query(f"ELDER#{elder_id}", "TASK9Q#")
            if item["data"]["status"] == "open"
        ]

    def list_open_tasks_by_osm(self, osm_id: str) -> list[NineQTask]:
        tasks = [
            NineQTask.model_validate(item["data"])
            for item in self._query(f"OSM#{osm_id}", "TASK9Q#open#", index=True)
        ]
        return sorted(tasks, key=lambda task: task.due_at)

    def get_task(self, elder_id: str, task_id: str) -> NineQTask | None:
        item = self._get(f"ELDER#{elder_id}", f"TASK9Q#{task_id}")
        return NineQTask.model_validate(item["data"]) if item else None

    def put_task(self, task: NineQTask) -> None:
        item = _model_item(
            f"ELDER#{task.elder_id}",
            f"TASK9Q#{task.id}",
            task,
            GSI1PK=f"OSM#{task.osm_id}",
            GSI1SK=f"TASK9Q#{task.status}#{_timestamp(task.due_at)}",
        )
        actions = [self._put(item)]
        if self._get(item["PK"], item["SK"]) is None:
            previous = self._find_id("TASK9Q#", task.id)
            if previous:
                actions.append(self._delete(previous))
        self.client.transact_write_items(TransactItems=actions)

    # Notifications
    def add_notification(self, log: NotificationLog) -> None:
        item = _model_item(
            f"ELDER#{log.elder_id}",
            f"NOTIF#{_timestamp(log.at)}#{log.id}",
            log,
            ttl=int((log.at + timedelta(days=180)).timestamp()),
        )
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    # Usage per call (cost per user, services/usage.py): counters added with ADD, so the turns of
    # one call add up across requests and ECS tasks. Kept 180 days like notification logs.
    def add_usage(self, call_id: str, counters: Mapping[str, float]) -> None:
        names = sorted(n for n in counters if counters[n])
        if not names:
            return
        values: dict[str, Any] = {
            f":v{i}": {"N": str(round(counters[n]))} for i, n in enumerate(names)
        }
        values[":ttl"] = {"N": str(int((datetime.now(UTC) + timedelta(days=180)).timestamp()))}
        self.client.update_item(
            TableName=self.table_name,
            Key=_encode(_key(f"USAGE#{call_id}", "USAGE")),
            UpdateExpression="ADD "
            + ", ".join(f"#n{i} :v{i}" for i in range(len(names)))
            + " SET #ttl = :ttl",
            ExpressionAttributeNames={
                **{f"#n{i}": f"u_{n}" for i, n in enumerate(names)},
                "#ttl": "ttl",
            },
            ExpressionAttributeValues=values,
        )

    def get_usage(self, call_id: str) -> dict[str, float]:
        item = self._get(f"USAGE#{call_id}", "USAGE")
        if not item:
            return {}
        return {k[2:]: float(v) for k, v in item.items() if k.startswith("u_")}

    # The family's question of the day (one per elder per Bangkok day, kept 30 days).
    def put_family_question(self, elder_id: str, day: str, text: str, guardian_id: str) -> bool:
        item: Item = {
            **_key(f"ELDER#{elder_id}", f"FAMQ#{day}"),
            "text": text,
            "guardian_id": guardian_id,
            "ttl": int((datetime.now(UTC) + timedelta(days=30)).timestamp()),
        }
        try:
            self.client.put_item(
                TableName=self.table_name,
                Item=_encode(item),
                ConditionExpression="attribute_not_exists(PK)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def get_family_question(self, elder_id: str, day: str) -> str | None:
        item = self._get(f"ELDER#{elder_id}", f"FAMQ#{day}")
        return str(item["text"]) if item else None

    def get_assistant_settings(self, elder_id: str) -> AssistantSettings | None:
        item = self._get(f"ELDER#{elder_id}", "SETTINGS")
        return AssistantSettings.model_validate(item["data"]) if item else None

    def put_assistant_settings(self, elder_id: str, settings: AssistantSettings) -> None:
        item = _model_item(f"ELDER#{elder_id}", "SETTINGS", settings)
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    # อสม. follow-ups (§00.7): ELDER#id / FOLLOWUP#<at>#<id>
    def add_followup(self, followup: FollowUp) -> None:
        item = _model_item(
            f"ELDER#{followup.elder_id}",
            f"FOLLOWUP#{_timestamp(followup.at)}#{followup.id}",
            followup,
        )
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    def list_followups(self, elder_id: str, since: datetime) -> list[FollowUp]:
        rows = [
            FollowUp.model_validate(i["data"])
            for i in self._query(f"ELDER#{elder_id}", "FOLLOWUP#")
        ]
        return sorted((f for f in rows if f.at >= since), key=lambda f: f.at, reverse=True)

    def write_pending_followup(self, item: PendingFollowUp, expected: PendingStatus | None) -> bool:
        args: dict[str, Any] = {
            "TableName": self.table_name,
            "Item": _encode(_model_item(f"ELDER#{item.elder_id}", f"REVIEW#{item.call_id}", item)),
            "ConditionExpression": "attribute_not_exists(PK)",
        }
        if expected is not None:
            args.update(
                ConditionExpression="#d.#s = :expected",
                ExpressionAttributeNames={"#d": "data", "#s": "status"},
                ExpressionAttributeValues=_encode({":expected": expected}),
            )
        try:
            self.client.put_item(**args)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def get_pending_followup(self, elder_id: str, call_id: str) -> PendingFollowUp | None:
        item = self._get(f"ELDER#{elder_id}", f"REVIEW#{call_id}")
        return PendingFollowUp.model_validate(item["data"]) if item else None

    def list_pending_followups(self, elder_id: str) -> list[PendingFollowUp]:
        return [
            PendingFollowUp.model_validate(item["data"])
            for item in self._query(f"ELDER#{elder_id}", "REVIEW#")
            if item["data"]["status"] in ("needs_review", "open")
        ]

    # Retained transcripts (§5A.6): only when RETAIN_TRANSCRIPT_DAYS > 0, always with a ttl
    def delete_conversation_items(self, elder_id: str) -> int:
        n = 0
        for prefix in ("TRANSCRIPT#", "FAMQ#"):
            for item in list(self._query(f"ELDER#{elder_id}", prefix)):
                self.client.delete_item(
                    TableName=self.table_name, Key=_encode(_key(item["PK"], item["SK"]))
                )
                n += 1
        return n

    def put_transcript(
        self, elder_id: str, call_id: str, turns: list[TranscriptTurn], ttl: int
    ) -> None:
        item: Item = {
            **_key(f"ELDER#{elder_id}", f"TRANSCRIPT#{call_id}"),
            "data": [t.model_dump(mode="json", exclude_none=True) for t in turns],
            "ttl": ttl,
        }
        for t in item["data"]:
            t.pop("asr_confidence", None)  # floats are not stored (and not needed to read it)
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    def get_transcript(self, elder_id: str, call_id: str) -> list[TranscriptTurn] | None:
        item = self._get(f"ELDER#{elder_id}", f"TRANSCRIPT#{call_id}")
        if not item:
            return None
        return [TranscriptTurn.model_validate(t) for t in item["data"]]

    # Red alerts during a call (§00.2): ELDER#id / ALERT#<call_id>, kept 180 days
    def _alert_item(self, alert: UrgentAlert) -> Item:
        return _model_item(
            f"ELDER#{alert.elder_id}",
            f"ALERT#{alert.call_id}",
            alert,
            ttl=int((alert.at + timedelta(days=180)).timestamp()),
        )

    def put_alert_if_absent(self, alert: UrgentAlert) -> bool:
        try:
            self.client.put_item(
                TableName=self.table_name,
                Item=_encode(self._alert_item(alert)),
                ConditionExpression="attribute_not_exists(PK)",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def get_alert(self, elder_id: str, call_id: str) -> UrgentAlert | None:
        item = self._get(f"ELDER#{elder_id}", f"ALERT#{call_id}")
        if not item:
            return None
        alert = UrgentAlert.model_validate(item["data"])
        if item.get("escalated_at") and alert.escalated_at is None:
            # the 5-minute Lambda writes a top-level attribute (it does not parse the model)
            alert.escalated_at = datetime.fromisoformat(str(item["escalated_at"]))
        return alert

    def put_alert(self, alert: UrgentAlert) -> None:
        self.client.put_item(TableName=self.table_name, Item=_encode(self._alert_item(alert)))

    def list_alerts(self, elder_id: str) -> list[UrgentAlert]:
        out = []
        for item in self._query(f"ELDER#{elder_id}", "ALERT#"):
            a = UrgentAlert.model_validate(item["data"])
            if item.get("escalated_at") and a.escalated_at is None:
                a.escalated_at = datetime.fromisoformat(str(item["escalated_at"]))
            out.append(a)
        return sorted(out, key=lambda a: a.at, reverse=True)

    # Tester PDPA consent (§00.3 phase 5): OSM#id / TESTERCONSENT (goes with the account)
    def get_tester_consent(self, osm_id: str) -> TesterConsent | None:
        item = self._get(f"OSM#{osm_id}", "TESTERCONSENT")
        return TesterConsent.model_validate(item["data"]) if item else None

    def put_tester_consent(self, consent: TesterConsent) -> None:
        item = _model_item(f"OSM#{consent.osm_id}", "TESTERCONSENT", consent)
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    # The elder's own LINE (§00.1, call in LIFF): code pointer LOOKUP#ELDERCODE#<code> (one use,
    # expires), link pointer LOOKUP#ELDERLINE#<line user> and ELDER#id / LINE (for the push).
    def put_elder_link_code(self, elder_id: str, code: str, expires_at: datetime) -> None:
        item = {
            **_lookup("ELDERCODE", code, elder_id=elder_id),
            "expires_at": expires_at.isoformat(),
            "ttl": int(expires_at.timestamp()),
        }
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    def link_elder_line(self, code: str, line_user_id: str, now: datetime) -> str | None:
        ptr = self._pointer("ELDERCODE", code)
        if ptr is None or datetime.fromisoformat(str(ptr["expires_at"])) < now:
            return None
        elder_id = str(ptr["elder_id"])
        old = self._get(f"ELDER#{elder_id}", "LINE")
        actions: list[Any] = [
            self._delete(_key(f"LOOKUP#ELDERCODE#{code}", "LOOKUP")),
            self._put({**_key(f"ELDER#{elder_id}", "LINE"), "line_user_id": line_user_id}),
            self._put(_lookup("ELDERLINE", line_user_id, elder_id=elder_id)),
        ]
        if old and old.get("line_user_id") and old["line_user_id"] != line_user_id:
            actions.append(self._delete(_key(f"LOOKUP#ELDERLINE#{old['line_user_id']}", "LOOKUP")))
        self.client.transact_write_items(TransactItems=actions)
        return elder_id

    def get_elder_by_line(self, line_user_id: str) -> str | None:
        ptr = self._pointer("ELDERLINE", line_user_id)
        return str(ptr["elder_id"]) if ptr else None

    def get_elder_line(self, elder_id: str) -> str | None:
        item = self._get(f"ELDER#{elder_id}", "LINE")
        return str(item["line_user_id"]) if item and item.get("line_user_id") else None

    def list_line_linked_elders(self) -> list[str]:
        """Elder ids with a linked LINE (ELDER#id / LINE items): the ones a ring can reach."""
        out: list[str] = []
        args: dict[str, Any] = {
            "TableName": self.table_name,
            "FilterExpression": "#sk = :line AND begins_with(#pk, :elder)",
            "ProjectionExpression": "#pk",
            "ExpressionAttributeNames": {"#pk": "PK", "#sk": "SK"},
            "ExpressionAttributeValues": _encode({":line": "LINE", ":elder": "ELDER#"}),
        }
        while True:
            page = self.client.scan(**args)
            out.extend(str(_decode(i)["PK"]).removeprefix("ELDER#") for i in page.get("Items", []))
            if "LastEvaluatedKey" not in page:
                return sorted(out)
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def get_auto_call(self, elder_id: str) -> AutoCall | None:
        item = self._get(f"ELDER#{elder_id}", "AUTOCALL")
        return AutoCall.model_validate(item["data"]) if item else None

    def put_auto_call(self, elder_id: str, auto: AutoCall) -> None:
        item = _model_item(f"ELDER#{elder_id}", "AUTOCALL", auto)
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    def update_elder_call_time(self, elder_id: str, call_time: str) -> None:
        self.client.update_item(
            TableName=self.table_name,
            Key=_encode(_key(f"ELDER#{elder_id}", "PROFILE")),
            UpdateExpression="SET #d.#t = :t",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#d": "data", "#t": "call_time"},
            ExpressionAttributeValues=_encode({":t": call_time}),
        )

    def put_osm_notice(self, osm_id: str, day: str, key: str | None) -> None:
        k = _key(f"OSM#{osm_id}", f"NOTICE#{day}")
        if not key:
            self.client.delete_item(TableName=self.table_name, Key=_encode(k))
            return
        ttl = int((datetime.now(UTC) + timedelta(days=7)).timestamp())
        item: Item = {**k, "notice": key, "ttl": ttl}
        self.client.put_item(TableName=self.table_name, Item=_encode(item))

    def get_osm_notice(self, osm_id: str, day: str) -> str | None:
        item = self._get(f"OSM#{osm_id}", f"NOTICE#{day}")
        return str(item["notice"]) if item and item.get("notice") else None

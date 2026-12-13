import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

_table = None


def reset() -> None:
    global _table
    _table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["RAW_TABLE"])
    return _table


def enabled() -> bool:
    return bool(os.environ.get("RAW_TABLE"))


def sort_key(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def to_dynamo(value):
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, dict):
        return {key: to_dynamo(item) for key, item in value.items()}
    return value


def store_raw(message: dict, measured_at: datetime, message_id: str, received_at: datetime) -> bool:
    item = {
        "sensor_id": message["sensor_id"],
        "measured_at": sort_key(measured_at),
        "sensor_type": message["sensor_type"],
        "value": to_dynamo(message["value"]),
        "unit": message["unit"],
        "location": to_dynamo(message["location"]),
        "message_id": message_id,
        "received_at": sort_key(received_at),
    }
    if message.get("object_key"):
        item["object_key"] = message["object_key"]
    try:
        table().put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(sensor_id) AND attribute_not_exists(measured_at)",
        )
        return True
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def query_history(sensor_id: str, start: Optional[datetime], end: Optional[datetime], limit: int) -> List[dict]:
    condition = Key("sensor_id").eq(sensor_id)
    if start and end:
        condition = condition & Key("measured_at").between(sort_key(start), sort_key(end))
    elif start:
        condition = condition & Key("measured_at").gte(sort_key(start))
    elif end:
        condition = condition & Key("measured_at").lte(sort_key(end))
    result = table().query(KeyConditionExpression=condition, ScanIndexForward=False, Limit=limit)
    return result.get("Items", [])

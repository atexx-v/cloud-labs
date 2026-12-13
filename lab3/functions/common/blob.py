import os
import re
import uuid
from datetime import datetime, timezone

import boto3
from botocore.config import Config

_client = None


def reset() -> None:
    global _client
    _client = None


def client():
    global _client
    if _client is None:
        region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION", "eu-central-1")
        _client = boto3.client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.amazonaws.com",
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )
    return _client


def safe_part(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)[:64] or "sensor"


def new_object_key(sensor_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"{safe_part(sensor_id)}/{stamp}-{uuid.uuid4().hex[:12]}.png"


def presign_upload(bucket: str, key: str, max_bytes: int, ttl: int) -> dict:
    return client().generate_presigned_post(
        Bucket=bucket,
        Key=key,
        Fields={"Content-Type": "image/png"},
        Conditions=[{"Content-Type": "image/png"}, ["content-length-range", 1, max_bytes]],
        ExpiresIn=ttl,
    )


def presign_download(bucket: str, key: str, ttl: int) -> str:
    return client().generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=ttl)


def object_size(bucket: str, key: str):
    from botocore.exceptions import ClientError

    try:
        return client().head_object(Bucket=bucket, Key=key)["ContentLength"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return None
        raise

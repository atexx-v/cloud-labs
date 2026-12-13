import json
from datetime import datetime, timezone

import boto3
import pytest
from moto import mock_aws

from common import blob, nosql
from conftest import sample_measurement
from test_processor import FakeDB, record, run

KEY = "test-key"
BUCKET = "images-test"


@pytest.fixture
def aws(monkeypatch):
    with mock_aws():
        dynamodb = boto3.client("dynamodb")
        dynamodb.create_table(
            TableName="raw",
            KeySchema=[{"AttributeName": "sensor_id", "KeyType": "HASH"}, {"AttributeName": "measured_at", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "sensor_id", "AttributeType": "S"}, {"AttributeName": "measured_at", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        boto3.client("s3", region_name="eu-central-1").create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
        monkeypatch.setenv("RAW_TABLE", "raw")
        monkeypatch.setenv("IMAGES_BUCKET", BUCKET)
        monkeypatch.setenv("BUCKET", BUCKET)
        monkeypatch.setenv("API_KEY", KEY)
        monkeypatch.setenv("AWS_REGION", "eu-central-1")
        nosql.reset()
        blob.reset()
        yield
        nosql.reset()
        blob.reset()


@pytest.fixture
def processor(loader, monkeypatch, aws):
    module = loader("processor")
    fake = FakeDB()
    monkeypatch.setattr(module.db, "run_query", fake)
    return module, fake


def test_raw_message_is_stored_in_dynamodb(processor):
    module, _ = processor
    run(module, record("m1", sample_measurement(value=212.0, unit="F")))
    items = nosql.query_history("temp-01", None, None, 10)
    assert len(items) == 1
    assert float(items[0]["value"]) == 212.0 and items[0]["unit"] == "F"
    assert items[0]["measured_at"] == "2026-12-14T10:15:30.123456Z"


def test_dynamodb_put_is_idempotent(processor):
    module, _ = processor
    body = sample_measurement()
    run(module, record("m1", body))
    run(module, record("m1-again", body))
    assert len(nosql.query_history("temp-01", None, None, 10)) == 1


def test_dynamodb_history_order_range_and_limit(loader, aws):
    for index in range(5):
        nosql.store_raw(sample_measurement(measured_at=f"2026-12-14T10:00:0{index}Z"),
                        datetime(2026, 12, 14, 10, 0, index, tzinfo=timezone.utc), f"m{index}", datetime.now(timezone.utc))
    items = nosql.query_history("temp-01", None, None, 10)
    assert [item["measured_at"][17:19] for item in items] == ["04", "03", "02", "01", "00"]
    window = nosql.query_history("temp-01", datetime(2026, 12, 14, 10, 0, 1, tzinfo=timezone.utc),
                                 datetime(2026, 12, 14, 10, 0, 3, tzinfo=timezone.utc), 10)
    assert [item["measured_at"][17:19] for item in window] == ["03", "02", "01"]
    assert len(nosql.query_history("temp-01", None, None, 2)) == 2


def test_history_from_dynamodb_source(loader, aws):
    nosql.store_raw(sample_measurement(value=71.0, unit="F"), datetime(2026, 12, 14, 10, 15, 30, tzinfo=timezone.utc), "m1", datetime.now(timezone.utc))
    history = loader("history")
    result = history.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "temp-01"},
                              "queryStringParameters": {"source": "dynamodb"}}, None)
    items = json.loads(result["body"])
    assert result["statusCode"] == 200 and items[0]["source"] == "dynamodb" and items[0]["unit"] == "F"


def test_history_rejects_unknown_source(loader, aws):
    history = loader("history")
    result = history.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "temp-01"},
                              "queryStringParameters": {"source": "mongo"}}, None)
    assert result["statusCode"] == 400


def test_upload_returns_presigned_post_with_size_limit(loader, aws):
    upload = loader("upload")
    result = upload.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "cam-01"}, "body": "{}"}, None)
    assert result["statusCode"] == 200
    grant = json.loads(result["body"])
    assert grant["object_key"].startswith("cam-01/") and grant["object_key"].endswith(".png")
    assert grant["url"].startswith("https://") and "key" in grant["fields"]
    assert grant["max_bytes"] == 1048576
    assert "policy" in grant["fields"]


def test_upload_requires_key_and_png(loader, aws):
    upload = loader("upload")
    assert upload.handler({"headers": {}, "pathParameters": {"sensor_id": "cam-01"}}, None)["statusCode"] == 401
    bad = upload.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "cam-01"},
                          "body": json.dumps({"content_type": "image/gif"})}, None)
    assert bad["statusCode"] == 400


def test_upload_sanitizes_sensor_id_in_key(loader, aws):
    upload = loader("upload")
    result = upload.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "../x y"}}, None)
    assert json.loads(result["body"])["object_key"].startswith(".._x_y/")


def camera_body(key="cam-01/a.png", size=5000):
    return sample_measurement(sensor_id="cam-01", sensor_type="camera", unit="bytes", value=size, object_key=key)


def test_camera_message_with_uploaded_image_is_stored(processor):
    module, fake = processor
    boto3.client("s3", region_name="eu-central-1").put_object(Bucket=BUCKET, Key="cam-01/a.png", Body=b"x" * 5000)
    assert run(module, record("m1", camera_body())) == {"batchItemFailures": []}
    assert fake.rows[("cam-01", datetime(2026, 12, 14, 10, 15, 30, 123456, tzinfo=timezone.utc))]["object_key"] == "cam-01/a.png"


def test_camera_message_without_image_is_retried(processor):
    module, fake = processor
    assert run(module, record("m1", camera_body())) == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert not fake.rows


def test_camera_foreign_object_key_is_poison(processor):
    module, fake = processor
    result = run(module, record("m1", camera_body(key="other/a.png")))
    assert result["batchItemFailures"] == [{"itemIdentifier": "m1"}]


def test_history_adds_presigned_image_url(loader, aws):
    nosql.store_raw(camera_body(), datetime(2026, 12, 14, 10, 15, 30, tzinfo=timezone.utc), "m1", datetime.now(timezone.utc))
    history = loader("history")
    result = history.handler({"headers": {"x-api-key": KEY}, "pathParameters": {"sensor_id": "cam-01"},
                              "queryStringParameters": {"source": "dynamodb"}}, None)
    item = json.loads(result["body"])[0]
    assert item["object_key"] == "cam-01/a.png"
    assert item["image_url"].startswith("https://") and "X-Amz-Signature" in item["image_url"]

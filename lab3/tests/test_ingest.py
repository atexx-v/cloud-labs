import json

import boto3
import pytest
from moto import mock_aws

from conftest import sample_measurement

KEY = "test-key"


@pytest.fixture
def ingest(loader, monkeypatch):
    with mock_aws():
        queue_url = boto3.client("sqs").create_queue(QueueName="measurements")["QueueUrl"]
        monkeypatch.setenv("API_KEY", KEY)
        monkeypatch.setenv("QUEUE_URL", queue_url)
        module = loader("ingest")
        yield module, queue_url


def event(body, key=KEY, headers=None):
    all_headers = {"content-type": "application/json"}
    if key is not None:
        all_headers["X-API-Key"] = key
    all_headers.update(headers or {})
    return {"headers": all_headers, "body": body if isinstance(body, str) else json.dumps(body)}


def messages(queue_url):
    sqs = boto3.client("sqs")
    return sqs.receive_message(QueueUrl=queue_url, MaxNumberOfMessages=10, MessageAttributeNames=["All"]).get("Messages", [])


def test_valid_request_returns_202_and_enqueues(ingest):
    module, queue_url = ingest
    result = module.handler(event(sample_measurement()), None)
    assert result["statusCode"] == 202
    message_id = json.loads(result["body"])["message_id"]
    received = messages(queue_url)
    assert len(received) == 1
    assert received[0]["MessageId"] == message_id
    body = json.loads(received[0]["Body"])
    assert body["sensor_id"] == "temp-01"
    assert "received_at" in body
    assert received[0]["MessageAttributes"]["sensor_type"]["StringValue"] == "temperature"


def test_missing_key_is_401_and_nothing_enqueued(ingest):
    module, queue_url = ingest
    result = module.handler(event(sample_measurement(), key=None), None)
    assert result["statusCode"] == 401
    assert messages(queue_url) == []


def test_wrong_key_is_401(ingest):
    module, queue_url = ingest
    assert module.handler(event(sample_measurement(), key="nope"), None)["statusCode"] == 401
    assert messages(queue_url) == []


def test_invalid_body_is_400_with_errors(ingest):
    module, queue_url = ingest
    result = module.handler(event(sample_measurement(value="x", sensor_type="pressure")), None)
    assert result["statusCode"] == 400
    errors = json.loads(result["body"])["errors"]
    assert len(errors) == 2
    assert messages(queue_url) == []


def test_non_json_is_400(ingest):
    module, _ = ingest
    result = module.handler(event("це не json"), None)
    assert result["statusCode"] == 400


def test_json_array_is_400(ingest):
    module, _ = ingest
    assert module.handler(event("[1,2,3]"), None)["statusCode"] == 400


def test_empty_body_is_400(ingest):
    module, _ = ingest
    assert module.handler({"headers": {"x-api-key": KEY}}, None)["statusCode"] == 400


def test_oversized_body_is_400(ingest):
    module, queue_url = ingest
    result = module.handler(event(sample_measurement(sensor_id="a" * 9000)), None)
    assert result["statusCode"] == 400
    assert messages(queue_url) == []

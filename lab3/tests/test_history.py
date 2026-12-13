import json
from datetime import datetime, timezone

import pytest

KEY = "test-key"


@pytest.fixture
def history(loader, monkeypatch):
    module = loader("history")
    monkeypatch.setenv("API_KEY", KEY)
    calls = []

    def fake(sql, params=()):
        calls.append((sql, params))
        t1 = datetime(2026, 12, 14, 10, 0, 2, tzinfo=timezone.utc)
        t0 = datetime(2026, 12, 14, 10, 0, 1, tzinfo=timezone.utc)
        return [
            ("temp-01", "temperature", t1, 21.6, "C", 21.6, "C", 49.84, 24.03, 0.1, False, None, None),
            ("temp-01", "temperature", t0, 21.5, "C", 70.7, "F", 49.84, 24.03, None, True, "причина", None),
        ]

    monkeypatch.setattr(module.db, "run_query", fake)
    return module, calls


def event(path_id="temp-01", query=None, key=KEY):
    headers = {"x-api-key": key} if key else {}
    return {"headers": headers, "pathParameters": {"sensor_id": path_id}, "queryStringParameters": query}


def test_returns_rows_in_given_order_with_iso_times(history):
    module, _ = history
    result = module.handler(event(), None)
    assert result["statusCode"] == 200
    items = json.loads(result["body"])
    assert [item["measured_at"] for item in items] == ["2026-12-14T10:00:02.000000Z", "2026-12-14T10:00:01.000000Z"]
    assert items[1]["is_anomaly"] is True and items[1]["raw_unit"] == "F"
    assert items[0]["location"] == {"lat": 49.84, "lon": 24.03}


def test_query_orders_descending_and_applies_limit(history):
    module, calls = history
    module.handler(event(query={"limit": "5"}), None)
    sql, params = calls[0]
    assert "ORDER BY measured_at DESC LIMIT %s" in sql
    assert params == ("temp-01", 5)


def test_from_and_to_are_bound_parameters(history):
    module, calls = history
    module.handler(event(query={"from": "2026-12-14T10:00:00Z", "to": "2026-12-14T11:00:00Z"}), None)
    sql, params = calls[0]
    assert "measured_at >= %s" in sql and "measured_at <= %s" in sql
    assert params[0] == "temp-01" and params[1].hour == 10 and params[2].hour == 11 and params[3] == 100


def test_sensor_id_is_never_concatenated_into_sql(history):
    module, calls = history
    module.handler(event(path_id="x'; DROP TABLE measurements;--"), None)
    sql, params = calls[0]
    assert "DROP" not in sql and "DROP" in params[0]


@pytest.mark.parametrize("query", [
    {"from": "вчора"}, {"to": "2026-12-14"}, {"limit": "0"}, {"limit": "abc"}, {"limit": "5000"},
    {"from": "2026-12-15T00:00:00Z", "to": "2026-12-14T00:00:00Z"},
])
def test_invalid_query_is_400(history, query):
    module, calls = history
    assert module.handler(event(query=query), None)["statusCode"] == 400
    assert not calls


def test_missing_key_is_401(history):
    module, calls = history
    assert module.handler(event(key=None), None)["statusCode"] == 401
    assert not calls


def test_empty_result_is_empty_array(history, monkeypatch):
    module, _ = history
    monkeypatch.setattr(module.db, "run_query", lambda sql, params=(): [])
    result = module.handler(event(), None)
    assert result["statusCode"] == 200 and json.loads(result["body"]) == []

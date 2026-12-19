"""Structured logging contract (item 99): opt-in JSON lines, plain text default."""

from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from platform_app.app import app
from platform_app.observability import configure_logging, json_logs_enabled, logger


@pytest.fixture()
def restore_logging():
    """Always return logging to the default plain-text configuration afterwards."""
    yield
    configure_logging()


def _log_lines(capsys) -> list[str]:
    captured = capsys.readouterr()
    return [line for line in (captured.out + captured.err).splitlines() if line.strip()]


def test_json_logs_disabled_by_default(monkeypatch):
    monkeypatch.delenv("PLATFORM_LOG_JSON", raising=False)
    assert json_logs_enabled() is False
    monkeypatch.setenv("PLATFORM_LOG_JSON", "0")
    assert json_logs_enabled() is False
    monkeypatch.setenv("PLATFORM_LOG_JSON", "1")
    assert json_logs_enabled() is True


def test_default_log_format_is_plain_text(monkeypatch, capsys, restore_logging):
    monkeypatch.delenv("PLATFORM_LOG_JSON", raising=False)
    configure_logging()
    logger.warning("plain text check", extra={"request_id": "rid-123"})
    lines = _log_lines(capsys)
    assert lines
    line = next(entry for entry in lines if "plain text check" in entry)
    with pytest.raises(json.JSONDecodeError):
        json.loads(line)
    assert "WARNING" in line
    assert "learning-platform" in line
    assert "[rid-123]" in line


def test_json_log_format_emits_one_object_per_line(monkeypatch, capsys, restore_logging):
    monkeypatch.setenv("PLATFORM_LOG_JSON", "1")
    configure_logging()
    logger.info("hello structured", extra={"request_id": "abc-42"})
    logger.warning("no request id here")
    lines = [line for line in _log_lines(capsys) if "hello structured" in line or "no request id here" in line]
    assert len(lines) == 2

    first = json.loads(lines[0])
    assert set(first) == {"ts", "level", "logger", "message", "request_id"}
    assert first["level"] == "INFO"
    assert first["logger"] == "learning-platform"
    assert first["message"] == "hello structured"
    assert first["request_id"] == "abc-42"
    assert "T" in first["ts"]

    second = json.loads(lines[1])
    assert "request_id" not in second
    assert second["level"] == "WARNING"
    assert second["message"] == "no request id here"


def test_json_log_request_id_correlates_http_request(monkeypatch, capsys, restore_logging):
    monkeypatch.setenv("PLATFORM_LOG_JSON", "1")
    configure_logging()
    client = TestClient(app)
    response = client.get("/api/health", headers={"X-Request-Id": "trace-9000"})
    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "trace-9000"

    records = []
    for line in _log_lines(capsys):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("logger") == "learning-platform" and entry.get("message", "").startswith("GET /api/health"):
            records.append(entry)
    assert records, "expected an access log line for /api/health"
    assert all(record["request_id"] == "trace-9000" for record in records)
    assert all({"ts", "level", "logger", "message"} <= set(record) for record in records)


def test_configure_logging_restores_plain_text(monkeypatch, capsys, restore_logging):
    monkeypatch.setenv("PLATFORM_LOG_JSON", "1")
    configure_logging()
    monkeypatch.delenv("PLATFORM_LOG_JSON", raising=False)
    configure_logging()
    logging.getLogger("learning-platform").info("back to text")
    line = next(entry for entry in _log_lines(capsys) if "back to text" in entry)
    assert not line.startswith("{")
    assert "back to text" in line

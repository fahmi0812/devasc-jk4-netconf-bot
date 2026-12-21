"""Unit test offline WebexNotifier (100% mock/monkeypatch, tanpa HTTP nyata)."""

from __future__ import annotations

import requests

from src.webex_notifier import (
    WEBEX_MESSAGES_URL,
    WebexNotifier,
    format_change_message,
)


def _sample_summary(**overrides) -> dict:
    summary = {
        "host": "devnetsandboxiosxec9k.cisco.com",
        "mode": "live",
        "status": "ok",
        "timestamp_utc": "2026-12-21T04:00:00Z",
        "yang_models": ["ietf-interfaces", "iana-if-type", "ietf-ip"],
        "changes": [
            {
                "id": 1,
                "name": "Loopback245",
                "detail": "Create 10.245.5.1/32",
                "verified": True,
            },
            {
                "id": 2,
                "name": "Loopback246",
                "detail": "Create 10.245.6.1/32",
                "verified": True,
            },
            {
                "id": 3,
                "name": "Audit descriptions",
                "detail": "Set standard descriptions",
                "verified": True,
            },
        ],
        "before_state": {
            "Loopback245": {"exists": False, "ip": "", "description": ""},
            "Loopback246": {"exists": False, "ip": "", "description": ""},
        },
        "after_state": {
            "Loopback245": {
                "exists": True,
                "ip": "10.245.5.1",
                "description": "NetDevOps-JK4-Act5-L1-Monitor",
            },
            "Loopback246": {
                "exists": True,
                "ip": "10.245.6.1",
                "description": "NetDevOps-JK4-Act5-L2-Backup",
            },
        },
        "rolled_back": False,
        "error": "",
    }
    summary.update(overrides)
    return summary


class _FakeResponse:
    def __init__(self, status_code: int, json_data: dict | None = None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text
        self.content = b"{}" if json_data is not None else b""

    def json(self) -> dict:
        return self._json_data


def test_format_change_message_memuat_detail_dan_menyamarkan_secret():
    rahasia = "super-secret-webex-token-999"
    summary = _sample_summary(
        error=f"Gagal header Authorization: Bearer {rahasia}",
        token=rahasia,
    )

    msg = format_change_message(summary)

    assert "devnetsandboxiosxec9k.cisco.com" in msg
    assert "ietf-interfaces" in msg
    assert "iana-if-type" in msg
    assert "ietf-ip" in msg
    assert "#1 Loopback245" in msg
    assert "#2 Loopback246" in msg
    assert "#3 Audit descriptions" in msg
    assert "before_exists=False -> exists=True" in msg
    assert "10.245.5.1" in msg
    assert "10.245.6.1" in msg
    assert rahasia not in msg
    assert "[REDACTED]" in msg


def test_mock_mode_tidak_memanggil_http(monkeypatch):
    called = False

    def fake_post(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("requests.post tidak boleh dipanggil pada mode mock")

    monkeypatch.setattr(requests, "post", fake_post)
    notifier = WebexNotifier(mock=True)
    result = notifier.send_change_report(_sample_summary(mode="mock"))

    assert called is False
    assert result["ok"] is True
    assert result["status_code"] == 200
    assert result["message_id"] == "mock-msg-001"
    assert result["error"] == ""
    assert "Loopback245" in result["preview"]


def test_live_mode_sukses_mengembalikan_message_id(monkeypatch):
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResponse(200, json_data={"id": "webex-msg-xyz-123"})

    monkeypatch.setattr(requests, "post", fake_post)
    notifier = WebexNotifier(token="tok-live-abc", room_id="room-123", mock=False)
    result = notifier.send_change_report(_sample_summary())

    assert result["ok"] is True
    assert result["status_code"] == 200
    assert result["message_id"] == "webex-msg-xyz-123"
    assert result["error"] == ""
    assert captured["url"] == WEBEX_MESSAGES_URL
    assert captured["timeout"] == 15
    assert captured["json"]["roomId"] == "room-123"
    assert "Loopback246" in captured["json"]["markdown"]
    assert captured["headers"]["Authorization"] == "Bearer tok-live-abc"


def test_live_mode_menolak_token_atau_room_kosong_dan_placeholder(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("requests.post tidak boleh dipanggil untuk input tidak valid")

    monkeypatch.setattr(requests, "post", fail_if_called)
    monkeypatch.delenv("WEBEX_TOKEN", raising=False)
    monkeypatch.delenv("WEBEX_BOT_TOKEN", raising=False)
    monkeypatch.delenv("WEBEX_ROOM_ID", raising=False)

    kasus = [
        ("", "room-valid"),
        ("tok-valid", ""),
        ("isi_token_webex", "room-valid"),
        ("tok-valid", "isi_room_id"),
    ]
    for token, room_id in kasus:
        notifier = WebexNotifier(token=token, room_id=room_id, mock=False)
        result = notifier.send_change_report(_sample_summary())
        assert result["ok"] is False
        assert result["status_code"] == 0
        assert result["message_id"] == ""
        assert result["error"] != ""


def test_live_mode_http_401_dan_request_exception_tanpa_bocor_token(monkeypatch):
    secret_token = "tok-rahasia-401-xyz"

    def fake_401(*args, **kwargs):
        return _FakeResponse(
            401,
            json_data=None,
            text=f"Unauthorized for Bearer {secret_token} raw={secret_token}",
        )

    monkeypatch.setattr(requests, "post", fake_401)
    notifier = WebexNotifier(token=secret_token, room_id="room-123", mock=False)
    res_401 = notifier.send_change_report(_sample_summary())

    assert res_401["ok"] is False
    assert res_401["status_code"] == 401
    assert secret_token not in res_401["error"]
    assert "[REDACTED]" in res_401["error"]

    def fake_exc(*args, **kwargs):
        raise requests.RequestException(
            f"Connection failed using Bearer {secret_token}"
        )

    monkeypatch.setattr(requests, "post", fake_exc)
    res_exc = notifier.send_change_report(_sample_summary())

    assert res_exc["ok"] is False
    assert res_exc["status_code"] == 0
    assert secret_token not in res_exc["error"]
    assert "[REDACTED]" in res_exc["error"]

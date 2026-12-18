"""Unit test offline untuk payload YANG, NETCONF client, redaksi, dan CLI mock."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from contextlib import contextmanager
from pathlib import Path

import pytest
import requests

import main as app_main
from scripts import setup_webex_room
from src.netconf_client import NetconfAutomationClient
from src.yang_payloads import (
    MOCK_AFTER_XML,
    MOCK_BEFORE_XML,
    build_atomic_changes_payload,
    build_remove_loopbacks_payload,
    parse_interfaces_state,
    pretty_xml,
    redact_secrets,
)


def _sample_config() -> dict:
    return {
        "host": "devnetsandboxiosxec9k.cisco.com",
        "port": 830,
        "primary_id": 245,
        "primary_ip": "10.245.5.1",
        "primary_desc": "NetDevOps-JK4-Act5-L1-Monitor",
        "secondary_id": 246,
        "secondary_ip": "10.245.6.1",
        "secondary_desc": "NetDevOps-JK4-Act5-L2-Backup",
        "netmask": "255.255.255.255",
        "mock": True,
    }


def test_build_atomic_changes_payload_valid_and_single_line_type() -> None:
    """Payload atomik harus XML valid, berisi 2 Loopback + IP /32 + desc, dan <type> 1 baris."""
    cfg = _sample_config()
    payload = build_atomic_changes_payload(cfg)

    expected_type_tag = (
        '<type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
        "ianaift:softwareLoopback</type>"
    )
    assert payload.count(expected_type_tag) == 2

    root = ET.fromstring(payload)
    assert root.tag.endswith("config")

    state = parse_interfaces_state(payload, [245, 246])
    assert state["Loopback245"]["exists"] is True
    assert state["Loopback245"]["ip"] == "10.245.5.1"
    assert state["Loopback245"]["netmask"] == "255.255.255.255"
    assert state["Loopback245"]["description"] == "NetDevOps-JK4-Act5-L1-Monitor"
    assert state["Loopback246"]["exists"] is True
    assert state["Loopback246"]["ip"] == "10.245.6.1"
    assert state["Loopback246"]["description"] == "NetDevOps-JK4-Act5-L2-Backup"


def test_build_remove_loopbacks_payload_uses_nc_remove() -> None:
    """Payload rollback harus memakai atribut nc:operation='remove'."""
    payload = build_remove_loopbacks_payload([245, 246])
    assert 'xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0"' in payload
    assert payload.count('nc:operation="remove"') == 2
    assert (
        '<type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
        "ianaift:softwareLoopback</type>"
    ) in payload

    root = ET.fromstring(payload)
    assert root.tag.endswith("config")


def test_parse_interfaces_state_handles_multi_namespace() -> None:
    """Parser harus membaca state before (kosong) dan after (lengkap) dengan prefix berbeda."""
    before_state = parse_interfaces_state(MOCK_BEFORE_XML, [245, 246])
    assert before_state["Loopback245"]["exists"] is False
    assert before_state["Loopback246"]["exists"] is False

    after_state = parse_interfaces_state(MOCK_AFTER_XML, [245, 246])
    assert after_state["Loopback245"]["exists"] is True
    assert after_state["Loopback245"]["enabled"] is True
    assert after_state["Loopback245"]["ip"] == "10.245.5.1"
    assert after_state["Loopback245"]["netmask"] == "255.255.255.255"
    assert after_state["Loopback245"]["description"] == "NetDevOps-JK4-Act5-L1-Monitor"
    assert after_state["Loopback246"]["exists"] is True
    assert after_state["Loopback246"]["ip"] == "10.245.6.1"
    assert after_state["Loopback246"]["description"] == "NetDevOps-JK4-Act5-L2-Backup"

    prefixed_xml = """<nc:data xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
      <if:interfaces xmlns:if="urn:ietf:params:xml:ns:yang:ietf-interfaces"
                     xmlns:ip="urn:ietf:params:xml:ns:yang:ietf-ip">
        <if:interface>
          <if:name>Loopback245</if:name>
          <if:description>CustomDesc</if:description>
          <if:enabled>true</if:enabled>
          <ip:ipv4>
            <ip:address>
              <ip:ip>10.245.5.1</ip:ip>
              <ip:netmask>255.255.255.255</ip:netmask>
            </ip:address>
          </ip:ipv4>
        </if:interface>
      </if:interfaces>
    </nc:data>"""
    prefixed_state = parse_interfaces_state(prefixed_xml, [245, 246])
    assert prefixed_state["Loopback245"]["exists"] is True
    assert prefixed_state["Loopback245"]["description"] == "CustomDesc"
    assert prefixed_state["Loopback245"]["ip"] == "10.245.5.1"
    assert prefixed_state["Loopback246"]["exists"] is False


def test_apply_three_changes_mock_verifies_all_changes() -> None:
    """apply_three_changes di mode mock harus mengembalikan status ok dan 3 perubahan verified."""
    client = NetconfAutomationClient(
        host="devnetsandboxiosxec9k.cisco.com",
        port=830,
        username="mock-user",
        password="",
        mock=True,
    )
    result = client.apply_three_changes(_sample_config())

    assert result["status"] == "ok"
    assert result["rolled_back"] is False
    assert result["error"] == ""
    assert result["before_state"] != result["after_state"]
    assert len(result["changes"]) == 3
    assert all(item["verified"] is True for item in result["changes"])


def test_rollback_interfaces_mock_restores_before_state() -> None:
    """rollback_interfaces di mode mock harus mengembalikan True dan memulihkan before state."""
    client = NetconfAutomationClient(
        host="devnetsandboxiosxec9k.cisco.com",
        port=830,
        username="mock-user",
        password="",
        mock=True,
    )
    cfg = _sample_config()
    apply_res = client.apply_three_changes(cfg)
    assert apply_res["status"] == "ok"

    assert client.rollback_interfaces([245, 246]) is True
    restored_xml = client.get_running_config()
    restored_state = parse_interfaces_state(restored_xml, [245, 246])
    assert restored_state == apply_res["before_state"]
    assert restored_state["Loopback245"]["exists"] is False
    assert restored_state["Loopback246"]["exists"] is False


def test_redact_secrets_removes_password_and_bearer_token() -> None:
    """redact_secrets harus menyensor password dan token Bearer secara menyeluruh."""
    raw = (
        "Auth failed for pass=SuperSecretPass123! "
        "Header: Authorization: Bearer YXJhLXNlY3JldC10b2tlbi05OTk="
    )
    cleaned = redact_secrets(raw, ["SuperSecretPass123!"])
    assert "SuperSecretPass123!" not in cleaned
    assert "YXJhLXNlY3JldC10b2tlbi05OTk=" not in cleaned
    assert "[REDACTED]" in cleaned


def test_main_mock_non_interactive_end_to_end(tmp_path: Path, monkeypatch) -> None:
    """main.py --mock --non-interactive harus keluar dengan kode 0 dan memanggil run_chatbot_session."""
    monkeypatch.chdir(tmp_path)
    called = {"count": 0}
    real_runner = app_main.run_chatbot_session

    def _spy_runner(*args, **kwargs):
        called["count"] += 1
        return real_runner(*args, **kwargs)

    monkeypatch.setattr(app_main, "run_chatbot_session", _spy_runner)
    exit_code = app_main.main(["--mock", "--non-interactive"])

    assert exit_code == 0
    assert called["count"] == 1
    assert (tmp_path / "evidence" / "yang_models_used.txt").is_file()
    assert (tmp_path / "evidence" / "running_config_before.xml").is_file()
    assert (tmp_path / "evidence" / "running_config_after.xml").is_file()
    assert (tmp_path / "evidence" / "webex_response.json").is_file()
    assert (tmp_path / "evidence" / "run_summary.json").is_file()

    after_xml = (tmp_path / "evidence" / "running_config_after.xml").read_text(
        encoding="utf-8"
    )
    assert 'xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type"' in after_xml
    assert "<type xmlns:ianaift=\"urn:ietf:params:xml:ns:yang:iana-if-type\">ianaift:softwareLoopback</type>" in after_xml


def test_pretty_xml_preserves_namespaces_and_single_line_type() -> None:
    """pretty_xml harus menjaga atribut xmlns:ianaift dan menjaga <type> satu baris."""
    formatted = pretty_xml(MOCK_AFTER_XML)
    assert (
        '<type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
        "ianaift:softwareLoopback</type>"
    ) in formatted


def test_main_live_rejects_missing_or_placeholder_env(tmp_path: Path, monkeypatch) -> None:
    """main.py --live harus mengembalikan exit code 2 jika kredensial kosong atau isi_..."""
    monkeypatch.chdir(tmp_path)
    for var in (
        "NETCONF_HOST",
        "NETCONF_USER",
        "NETCONF_PASS",
        "WEBEX_TOKEN",
        "WEBEX_BOT_TOKEN",
        "WEBEX_ROOM_ID",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("NETCONF_USER", "isi_username_sesi_devnet")
    assert app_main.main(["--live"]) == 2


class _FakeNcclientConn:
    """Fake koneksi ncclient untuk menguji jalur live _edit_config_payload."""

    def __init__(self, capabilities: list[str], fail_on_commit: bool = False) -> None:
        self.server_capabilities = capabilities
        self.fail_on_commit = fail_on_commit
        self.calls: list[tuple] = []

    def __enter__(self) -> _FakeNcclientConn:
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False

    @contextmanager
    def locked(self, target: str):
        self.calls.append(("lock_enter", target))
        try:
            yield
        finally:
            self.calls.append(("lock_exit", target))

    def edit_config(self, target: str, config: str) -> None:
        self.calls.append(("edit_config", target, config))

    def commit(self) -> None:
        self.calls.append(("commit",))
        if self.fail_on_commit:
            raise RuntimeError("commit gagal")

    def discard_changes(self) -> None:
        self.calls.append(("discard_changes",))


def test_edit_config_payload_writable_running_without_commit(monkeypatch) -> None:
    """Jalur :writable-running harus memanggil edit_config(target='running') tanpa commit()."""
    client = NetconfAutomationClient(
        host="devnetsandboxiosxec9k.cisco.com",
        port=830,
        username="devnet",
        password="secret",
        mock=False,
    )
    fake_conn = _FakeNcclientConn(
        capabilities=["urn:ietf:params:netconf:capability:writable-running:1.0"]
    )
    monkeypatch.setattr(client, "_connect", lambda: fake_conn)

    client._edit_config_payload("<config>payload</config>")

    assert fake_conn.calls == [
        ("edit_config", "running", "<config>payload</config>"),
    ]


def test_edit_config_payload_candidate_locks_commits_and_discards_on_error(
    monkeypatch,
) -> None:
    """Jalur :candidate harus lock candidate, edit, commit, dan discard_changes saat gagal."""
    client = NetconfAutomationClient(
        host="devnetsandboxiosxec9k.cisco.com",
        port=830,
        username="devnet",
        password="secret",
        mock=False,
    )

    ok_conn = _FakeNcclientConn(
        capabilities=["urn:ietf:params:netconf:capability:candidate:1.0"]
    )
    monkeypatch.setattr(client, "_connect", lambda: ok_conn)
    client._edit_config_payload("<config>ok</config>")
    assert ok_conn.calls == [
        ("lock_enter", "candidate"),
        ("edit_config", "candidate", "<config>ok</config>"),
        ("commit",),
        ("lock_exit", "candidate"),
    ]

    fail_conn = _FakeNcclientConn(
        capabilities=["urn:ietf:params:netconf:capability:candidate:1.0"],
        fail_on_commit=True,
    )
    monkeypatch.setattr(client, "_connect", lambda: fail_conn)
    with pytest.raises(RuntimeError, match="commit gagal"):
        client._edit_config_payload("<config>fail</config>")

    assert fail_conn.calls == [
        ("lock_enter", "candidate"),
        ("edit_config", "candidate", "<config>fail</config>"),
        ("commit",),
        ("discard_changes",),
        ("lock_exit", "candidate"),
    ]


def test_setup_webex_room_invite_network_error_still_prints_room_id(
    monkeypatch, capsys, tmp_path: Path
) -> None:
    """Jika invite_member gagal jaringan, token tetap disensor dan WEBEX_ROOM_ID tetap tercetak."""
    monkeypatch.chdir(tmp_path)
    secret_token = "SECRET_WEBEX_TOKEN_XYZ"
    monkeypatch.setenv("WEBEX_TOKEN", secret_token)
    monkeypatch.delenv("WEBEX_BOT_TOKEN", raising=False)

    def _fake_post(url, headers=None, json=None, timeout=15):
        if url == setup_webex_room.WEBEX_ROOMS_URL:
            class _Resp:
                status_code = 200
                text = '{"id": "room-123"}'

                @staticmethod
                def json():
                    return {"id": "room-123"}

            return _Resp()
        raise requests.ConnectionError(f"network down with {secret_token}")

    monkeypatch.setattr(setup_webex_room.requests, "post", _fake_post)

    exit_code = setup_webex_room.main(
        ["--non-interactive", "--emails", "teman@example.com"]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "WEBEX_ROOM_ID=room-123" in captured.out
    assert secret_token not in captured.out
    assert secret_token not in captured.err
    assert "[REDACTED]" in captured.out

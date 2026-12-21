"""Unit test offline chatbot L1 (fake/mock, tanpa internet/ncclient/Webex)."""

from __future__ import annotations

from src.chatbot import ALLOWED_COMMANDS, run_chatbot_session

SUMMARY_KEYS = {
    "host", "mode", "status", "timestamp_utc", "yang_models",
    "changes", "before_state", "after_state", "rolled_back", "error",
}


def _config() -> dict:
    return {
        "host": "devnetsandboxiosxec9k.cisco.com", "port": 830,
        "primary_id": 245, "primary_ip": "10.245.5.1",
        "primary_desc": "NetDevOps-JK4-Act5-L1-Monitor",
        "secondary_id": 246, "secondary_ip": "10.245.6.1",
        "secondary_desc": "NetDevOps-JK4-Act5-L2-Backup",
        "netmask": "255.255.255.255", "mock": True,
    }


class FakeNetconf:
    def __init__(self, rollback_ok=True):
        self.rollback_ok = rollback_ok
        self.apply_calls, self.rollback_calls, self.config_calls = [], [], 0

    def get_running_config(self):
        self.config_calls += 1
        return "<config/>"

    def apply_three_changes(self, config):
        self.apply_calls.append(config)
        return {
            "status": "ok", "yang_models": ["ietf-interfaces"],
            "changes": [{"id": 1, "name": "Loopback245", "detail": "ok", "verified": True}],
            "before_state": {}, "after_state": {"Loopback245": {"exists": True}},
            "rolled_back": False, "error": "",
        }

    def rollback_interfaces(self, ids):
        self.rollback_calls.append(ids)
        return self.rollback_ok


class FakeWebex:
    def __init__(self):
        self.reports = []

    def send_change_report(self, summary):
        self.reports.append(summary)
        return {"ok": True, "status_code": 200}


def _run(inputs, netconf=None, webex=None):
    netconf, webex = netconf or FakeNetconf(), webex or FakeWebex()
    it, out = iter(inputs), []
    result = run_chatbot_session(netconf, webex, _config(),
                                 input_fn=lambda prompt="": next(it),
                                 output_fn=out.append)
    return result, netconf, webex, "\n".join(out)


def test_perintah_di_luar_allowlist_ditolak_tanpa_netconf_webex():
    result, netconf, webex, out = _run(["hapus-semua", "keluar"])
    assert "tidak diizinkan" in out
    assert netconf.apply_calls == netconf.rollback_calls == []
    assert netconf.config_calls == 0 and webex.reports == []
    assert set(ALLOWED_COMMANDS) == {"cek-config", "terapkan-perubahan", "rollback", "bantuan", "keluar"}


def test_jawab_tidak_membatalkan_terapkan_dan_rollback():
    for cmd in ("terapkan-perubahan", "rollback"):
        result, netconf, webex, out = _run([cmd, "TIDAK", "keluar"])
        assert result["status"] == "cancelled", cmd
        assert netconf.apply_calls == netconf.rollback_calls == []
        assert webex.reports == []
        # Ringkasan target tampil sebelum konfirmasi, termasuk rollback
        assert "Loopback245" in out and "10.245.5.1/255.255.255.255" in out
        assert "Loopback246" in out and "NetDevOps-JK4-Act5-L2-Backup" in out


def test_jawab_ya_terapkan_memanggil_apply_lalu_webex_summary_lengkap():
    result, netconf, webex, out = _run(["terapkan-perubahan", "YA", "keluar"])
    assert result["status"] == "ok"
    assert netconf.apply_calls == [_config()]
    assert len(webex.reports) == 1
    assert SUMMARY_KEYS <= set(webex.reports[0])
    assert webex.reports[0]["host"] == _config()["host"]
    assert webex.reports[0]["mode"] == "mock"


def test_jawab_ya_rollback_tanpa_webex_dan_gagal_jadi_error():
    result, netconf, webex, out = _run(["rollback", "YA", "keluar"])
    assert result["status"] == "ok" and result["rolled_back"] is True
    assert netconf.rollback_calls == [[245, 246]]
    assert webex.reports == []
    assert "Ringkasan target interface yang akan di-rollback:" in out

    result, netconf, webex, out = _run(
        ["rollback", "YA", "keluar"], netconf=FakeNetconf(rollback_ok=False))
    assert result["status"] == "error"
    assert result["rolled_back"] is False
    assert "Rollback gagal" in result["error"]
    assert netconf.rollback_calls == [[245, 246]] and webex.reports == []

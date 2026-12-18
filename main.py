"""Entry point CLI untuk devasc-jk4-netconf-bot (--mock, --probe, --live)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.chatbot import run_chatbot_session
from src.netconf_client import NetconfAutomationClient
from src.webex_notifier import WebexNotifier
from src.yang_payloads import (
    build_atomic_changes_payload,
    redact_secrets,
    render_yang_model_summary,
)


def _is_missing_or_placeholder(value: str | None) -> bool:
    """Kembalikan True jika nilai kosong atau masih berupa placeholder isi_..."""
    if value is None:
        return True
    cleaned = str(value).strip()
    return not cleaned or cleaned.startswith("isi_")


def build_config_from_env(mock: bool) -> dict:
    """Bangun dictionary config sesuai kontrak dengan default aman untuk --mock."""
    return {
        "host": os.getenv("NETCONF_HOST", "devnetsandboxiosxec9k.cisco.com").strip()
        or "devnetsandboxiosxec9k.cisco.com",
        "port": int(os.getenv("NETCONF_PORT", "830") or "830"),
        "primary_id": int(os.getenv("LOOPBACK_PRIMARY_ID", "245") or "245"),
        "primary_ip": os.getenv("LOOPBACK_PRIMARY_IP", "10.245.5.1").strip()
        or "10.245.5.1",
        "primary_desc": os.getenv(
            "LOOPBACK_PRIMARY_DESC", "NetDevOps-JK4-Act5-L1-Monitor"
        ).strip()
        or "NetDevOps-JK4-Act5-L1-Monitor",
        "secondary_id": int(os.getenv("LOOPBACK_SECONDARY_ID", "246") or "246"),
        "secondary_ip": os.getenv("LOOPBACK_SECONDARY_IP", "10.245.6.1").strip()
        or "10.245.6.1",
        "secondary_desc": os.getenv(
            "LOOPBACK_SECONDARY_DESC", "NetDevOps-JK4-Act5-L2-Backup"
        ).strip()
        or "NetDevOps-JK4-Act5-L2-Backup",
        "netmask": os.getenv("LOOPBACK_MASK", "255.255.255.255").strip()
        or "255.255.255.255",
        "mock": bool(mock),
    }


def _validate_netconf_env() -> list[str]:
    """Validasi variabel NETCONF wajib untuk mode --probe dan --live."""
    missing = []
    for key in ("NETCONF_HOST", "NETCONF_USER", "NETCONF_PASS"):
        if _is_missing_or_placeholder(os.getenv(key)):
            missing.append(key)
    return missing


def _validate_live_env() -> list[str]:
    """Validasi seluruh variabel wajib untuk mode --live."""
    missing = _validate_netconf_env()
    token = os.getenv("WEBEX_TOKEN") or os.getenv("WEBEX_BOT_TOKEN")
    if _is_missing_or_placeholder(token):
        missing.append("WEBEX_TOKEN/WEBEX_BOT_TOKEN")
    if _is_missing_or_placeholder(os.getenv("WEBEX_ROOM_ID")):
        missing.append("WEBEX_ROOM_ID")
    return missing


def _make_scripted_input(commands: list[str]):
    """Buat input_fn non-interaktif dari daftar perintah berurutan."""
    iterator = iter(commands)

    def _scripted_input(prompt: str = "") -> str:
        try:
            value = next(iterator)
        except StopIteration as exc:
            raise EOFError from exc
        print(f"{prompt}{value}")
        return value

    return _scripted_input


def write_evidence_files(
    evidence_dir: Path,
    config: dict,
    session_result: dict,
    secrets: list[str],
    capabilities: list[str] | None = None,
) -> list[Path]:
    """Tulis bukti non-rahasia ke folder evidence/ dengan redaksi secret."""
    netconf_result = session_result.get("netconf_result")
    webex_result = session_result.get("webex_result")
    if not netconf_result and not webex_result:
        return []

    evidence_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    if netconf_result:
        payload_template = build_atomic_changes_payload(config)
        yang_summary = render_yang_model_summary(
            capabilities=capabilities, payload_xml=payload_template
        )
        yang_path = evidence_dir / "yang_models_used.txt"
        yang_path.write_text(
            redact_secrets(yang_summary, secrets), encoding="utf-8"
        )
        written.append(yang_path)

        before_path = evidence_dir / "running_config_before.xml"
        before_path.write_text(
            redact_secrets(netconf_result.get("before_xml", ""), secrets),
            encoding="utf-8",
        )
        written.append(before_path)

        after_path = evidence_dir / "running_config_after.xml"
        after_path.write_text(
            redact_secrets(netconf_result.get("after_xml", ""), secrets),
            encoding="utf-8",
        )
        written.append(after_path)

    if webex_result is not None:
        webex_path = evidence_dir / "webex_response.json"
        webex_json = json.dumps(webex_result, indent=2, ensure_ascii=False)
        webex_path.write_text(
            redact_secrets(webex_json, secrets) + "\n", encoding="utf-8"
        )
        written.append(webex_path)

    summary_payload = {
        "status": session_result.get("status"),
        "commands_executed": session_result.get("commands_executed", []),
        "rolled_back": session_result.get("rolled_back", False),
        "error": session_result.get("error", ""),
        "changes": (netconf_result or {}).get("changes", []),
        "webex_ok": (webex_result or {}).get("ok"),
        "webex_status_code": (webex_result or {}).get("status_code"),
    }
    summary_path = evidence_dir / "run_summary.json"
    summary_path.write_text(
        redact_secrets(
            json.dumps(summary_payload, indent=2, ensure_ascii=False), secrets
        )
        + "\n",
        encoding="utf-8",
    )
    written.append(summary_path)
    return written


def main(argv: list[str] | None = None) -> int:
    """Jalankan CLI netconf-bot dalam mode --mock, --probe, atau --live."""
    load_dotenv(dotenv_path=Path.cwd() / ".env")

    parser = argparse.ArgumentParser(
        description="NetDevOps JK4 Activity 5 - NETCONF/YANG & Webex Automation Bot"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Jalankan mode offline simulasi (default bila --live/--probe tidak dipilih)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Jalankan mode live ke Cisco DevNet Sandbox dan Webex Teams",
    )
    parser.add_argument(
        "--probe",
        action="store_true",
        help="Uji koneksi NETCONF dan cek server capabilities/datastore",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Jalankan skrip perintah otomatis (cek-config, terapkan-perubahan, YA, keluar)",
    )
    args = parser.parse_args(argv)

    if args.mock and (args.live or args.probe):
        print(
            "Error: Flag --mock tidak dapat digabung dengan --live atau --probe.",
            file=sys.stderr,
        )
        return 2

    if args.probe:
        missing = _validate_netconf_env()
        if missing:
            print(
                f"Error: Variabel environment berikut belum valid untuk --probe: {', '.join(missing)}",
                file=sys.stderr,
            )
            return 2

        config = build_config_from_env(mock=False)
        client = NetconfAutomationClient(
            host=config["host"],
            port=config["port"],
            username=os.getenv("NETCONF_USER", "").strip(),
            password=os.getenv("NETCONF_PASS", "").strip(),
            mock=False,
        )
        probe_res = client.probe_capabilities()
        print(json.dumps(probe_res, indent=2, ensure_ascii=False))
        return 0 if probe_res.get("ok") else 1

    is_mock = not args.live
    if not is_mock:
        missing = _validate_live_env()
        if missing:
            print(
                f"Error: Variabel environment berikut belum valid untuk --live: {', '.join(missing)}",
                file=sys.stderr,
            )
            return 2

    config = build_config_from_env(mock=is_mock)
    netconf_user = os.getenv("NETCONF_USER", "mock-user").strip() if not is_mock else "mock-user"
    netconf_pass = os.getenv("NETCONF_PASS", "").strip() if not is_mock else ""
    webex_token = (
        (os.getenv("WEBEX_TOKEN") or os.getenv("WEBEX_BOT_TOKEN") or "").strip()
        if not is_mock
        else ""
    )
    webex_room_id = os.getenv("WEBEX_ROOM_ID", "").strip() if not is_mock else ""

    netconf_client = NetconfAutomationClient(
        host=config["host"],
        port=config["port"],
        username=netconf_user,
        password=netconf_pass,
        mock=is_mock,
    )
    webex_notifier = WebexNotifier(
        token=webex_token,
        room_id=webex_room_id,
        mock=is_mock,
    )

    input_fn = (
        _make_scripted_input(
            ["cek-config", "terapkan-perubahan", "YA", "keluar"]
        )
        if args.non_interactive
        else input
    )

    session_result = run_chatbot_session(
        netconf_client=netconf_client,
        webex_notifier=webex_notifier,
        config=config,
        input_fn=input_fn,
        output_fn=print,
    )

    secrets = [netconf_pass, webex_token]
    capabilities: list[str] | None = None
    if session_result.get("netconf_result"):
        probe_info = netconf_client.probe_capabilities()
        if probe_info.get("ok"):
            capabilities = probe_info.get("yang_capabilities")

    written = write_evidence_files(
        evidence_dir=Path.cwd() / "evidence",
        config=config,
        session_result=session_result,
        secrets=secrets,
        capabilities=capabilities,
    )
    if written:
        print(
            "Bukti non-rahasia tersimpan di: "
            + ", ".join(str(p.relative_to(Path.cwd())) for p in written)
        )

    return 0 if session_result.get("status") != "error" else 1


if __name__ == "__main__":
    sys.exit(main())

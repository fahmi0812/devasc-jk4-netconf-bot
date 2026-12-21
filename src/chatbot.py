"""Chatbot L1 Support final — Muhammad Rhafa Juliandra (2456301039).

Allowlist perintah, pratinjau target sebelum konfirmasi YA/TIDAK untuk
terapkan-perubahan dan rollback, serta status error bila rollback gagal.
"""

from __future__ import annotations

from datetime import datetime, timezone

ALLOWED_COMMANDS = (
    "cek-config",
    "terapkan-perubahan",
    "rollback",
    "bantuan",
    "keluar",
)


def _print_help(output_fn) -> None:
    """Tampilkan daftar perintah allowlist chatbot L1."""
    output_fn("Perintah yang tersedia:")
    output_fn("  cek-config          - Lihat running-config interface saat ini")
    output_fn("  terapkan-perubahan  - Terapkan 3 perubahan aman + kirim laporan Webex")
    output_fn("  rollback            - Hapus interface Loopback uji coba")
    output_fn("  bantuan             - Tampilkan daftar perintah")
    output_fn("  keluar              - Akhiri sesi chatbot")


def _print_target_summary(config: dict, output_fn, heading: str) -> None:
    """Tampilkan ringkasan target interface sebelum meminta konfirmasi."""
    output_fn(heading)
    output_fn(
        f"  1. Loopback{config['primary_id']} -> "
        f"{config['primary_ip']}/{config['netmask']} ({config['primary_desc']})"
    )
    output_fn(
        f"  2. Loopback{config['secondary_id']} -> "
        f"{config['secondary_ip']}/{config['netmask']} ({config['secondary_desc']})"
    )
    output_fn("  3. Penetapan deskripsi audit pada kedua interface")


def _build_webex_summary(config: dict, netconf_result: dict) -> dict:
    """Susun dictionary summary sesuai kontrak lintas modul."""
    return {
        "host": str(config["host"]),
        "mode": "mock" if config.get("mock", True) else "live",
        "status": str(netconf_result["status"]),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "yang_models": list(netconf_result.get("yang_models", [])),
        "changes": list(netconf_result.get("changes", [])),
        "before_state": dict(netconf_result.get("before_state", {})),
        "after_state": dict(netconf_result.get("after_state", {})),
        "rolled_back": bool(netconf_result.get("rolled_back", False)),
        "error": str(netconf_result.get("error", "")),
    }


def run_chatbot_session(
    netconf_client,
    webex_notifier,
    config: dict,
    input_fn=input,
    output_fn=print,
) -> dict:
    """Jalankan sesi chatbot L1 interaktif dengan allowlist dan konfirmasi YA/TIDAK."""
    commands_executed: list[str] = []
    netconf_result: dict | None = None
    webex_result: dict | None = None
    rolled_back = False
    error = ""
    session_status = "ok"

    mode_label = "MOCK" if config.get("mock", True) else "LIVE"
    output_fn(f"=== NetDevOps JK4 Chatbot L1 ({mode_label}) ===")
    _print_help(output_fn)

    while True:
        try:
            raw_cmd = input_fn("Perintah > ")
        except EOFError:
            output_fn("Input selesai (EOF). Menutup sesi.")
            break

        cmd = raw_cmd.strip().lower()
        if not cmd:
            continue

        if cmd not in ALLOWED_COMMANDS:
            output_fn(
                f"Perintah '{cmd}' tidak diizinkan. "
                f"Gunakan salah satu: {', '.join(ALLOWED_COMMANDS)}"
            )
            continue

        commands_executed.append(cmd)

        if cmd == "bantuan":
            _print_help(output_fn)
            continue

        if cmd == "keluar":
            output_fn("Sesi chatbot ditutup.")
            break

        if cmd == "cek-config":
            try:
                xml_cfg = netconf_client.get_running_config()
                output_fn("--- Running Config (ietf-interfaces) ---")
                output_fn(xml_cfg)
            except Exception as exc:
                session_status = "error"
                error = str(exc)
                output_fn(f"Gagal mengambil konfigurasi: {error}")
            continue

        if cmd == "terapkan-perubahan":
            _print_target_summary(config, output_fn, "Pratinjau 3 perubahan aman:")

            try:
                confirm = input_fn("Konfirmasi terapkan perubahan? (YA/TIDAK): ")
            except EOFError:
                session_status = "cancelled"
                output_fn("Konfirmasi dibatalkan (EOF).")
                break

            if confirm.strip().upper() != "YA":
                if netconf_result is None:
                    session_status = "cancelled"
                output_fn("Perubahan dibatalkan oleh operator.")
                continue

            netconf_result = netconf_client.apply_three_changes(config)
            if netconf_result.get("status") == "ok":
                session_status = "ok"
                error = ""
                for item in netconf_result.get("changes", []):
                    output_fn(
                        f"  [OK={item['verified']}] #{item['id']} {item['name']} -> {item['detail']}"
                    )
                summary = _build_webex_summary(config, netconf_result)
                webex_result = webex_notifier.send_change_report(summary)
                output_fn(
                    f"Webex Notifier: ok={webex_result.get('ok')} "
                    f"status_code={webex_result.get('status_code')}"
                )
            else:
                session_status = "error"
                rolled_back = bool(netconf_result.get("rolled_back", False))
                error = str(netconf_result.get("error", "Eksekusi NETCONF gagal."))
                output_fn(f"Error NETCONF: {error} (rolled_back={rolled_back})")
            continue

        if cmd == "rollback":
            _print_target_summary(
                config, output_fn, "Ringkasan target interface yang akan di-rollback:"
            )
            try:
                confirm = input_fn("Konfirmasi rollback Loopback? (YA/TIDAK): ")
            except EOFError:
                session_status = "cancelled"
                output_fn("Rollback dibatalkan (EOF).")
                break

            if confirm.strip().upper() != "YA":
                if netconf_result is None:
                    session_status = "cancelled"
                output_fn("Rollback dibatalkan.")
                continue

            loopback_ids = [int(config["primary_id"]), int(config["secondary_id"])]
            rolled_back = bool(netconf_client.rollback_interfaces(loopback_ids))
            output_fn(f"Status rollback: {rolled_back}")
            if rolled_back:
                session_status = "ok"
                error = ""
            else:
                session_status = "error"
                error = (
                    "Rollback gagal: interface Loopback"
                    f"{loopback_ids[0]} dan Loopback{loopback_ids[1]} "
                    "tidak berhasil dihapus."
                )
                output_fn(f"Error rollback: {error}")

    return {
        "status": session_status,
        "commands_executed": commands_executed,
        "netconf_result": netconf_result,
        "webex_result": webex_result,
        "rolled_back": rolled_back,
        "error": error,
    }

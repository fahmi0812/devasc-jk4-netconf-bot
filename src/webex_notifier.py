"""Modul notifikasi Cisco Webex Teams untuk laporan perubahan NETCONF.

Mengubah ringkasan hasil perubahan YANG menjadi pesan Markdown terstruktur
dan mengirimkannya ke Webex Room (atau mengembalikan respons simulasi pada
mode mock) tanpa membocorkan token maupun rahasia lain.
"""

from __future__ import annotations

import os
import requests

from src.yang_payloads import redact_secrets

WEBEX_MESSAGES_URL = "https://webexapis.com/v1/messages"


def _is_missing_or_placeholder(value: str) -> bool:
    """Periksa apakah nilai konfigurasi kosong atau masih berupa placeholder."""
    stripped = (value or "").strip()
    return not stripped or stripped.lower().startswith("isi_")


def format_change_message(summary: dict) -> str:
    """Format pesan Markdown ringkas untuk laporan perubahan ke Webex Teams."""
    host = summary.get("host", "-")
    mode = str(summary.get("mode", "mock"))
    status = summary.get("status", "unknown")
    timestamp_utc = summary.get("timestamp_utc", "-")
    yang_models = ", ".join(summary.get("yang_models", []))
    changes = summary.get("changes", [])
    before_state = summary.get("before_state", {})
    after_state = summary.get("after_state", {})
    rolled_back = summary.get("rolled_back", False)
    error = summary.get("error", "")

    lines = [
        f"**[NetDevOps JK4 - Activity 5] Laporan Perubahan NETCONF ({mode.upper()})**",
        f"- **Host:** `{host}`",
        f"- **Status:** `{status}`",
        f"- **Waktu (UTC):** `{timestamp_utc}`",
        f"- **YANG Models:** `{yang_models}`",
        "",
        "**Daftar 3 Perubahan:**",
    ]

    for ch in changes:
        mark = "PASS" if ch.get("verified") else "FAIL"
        lines.append(
            f"- [{mark}] #{ch.get('id')} {ch.get('name')}: {ch.get('detail', '')}"
        )

    lines.append("")
    lines.append("**Ringkasan Before -> After:**")
    for iface_name, after_info in after_state.items():
        before_exists = before_state.get(iface_name, {}).get("exists", False)
        after_ip = after_info.get("ip", "")
        after_desc = after_info.get("description", "")
        lines.append(
            f"- `{iface_name}`: before_exists={before_exists} -> "
            f"exists={after_info.get('exists', False)}, ip={after_ip}, desc={after_desc}"
        )

    if rolled_back:
        lines.append(f"- **Rolled Back:** `{rolled_back}`")
    if error:
        lines.append(f"- **Error:** `{error}`")

    known_secrets = [
        os.getenv("WEBEX_TOKEN", ""),
        os.getenv("WEBEX_BOT_TOKEN", ""),
        str(summary.get("token", "")),
    ]
    return redact_secrets("\n".join(lines), known_secrets)


class WebexNotifier:
    """Pengirim notifikasi hasil perubahan NETCONF ke Cisco Webex Teams."""

    def __init__(
        self, token: str = "", room_id: str = "", mock: bool = True
    ) -> None:
        self.token = (
            token
            or os.getenv("WEBEX_TOKEN")
            or os.getenv("WEBEX_BOT_TOKEN")
            or ""
        ).strip()
        self.room_id = (room_id or os.getenv("WEBEX_ROOM_ID") or "").strip()
        self.mock = bool(mock)

    def send_change_report(self, summary: dict) -> dict:
        """Kirim laporan Markdown ke Webex Room atau kembalikan respons mock."""
        preview = redact_secrets(format_change_message(summary), [self.token])

        if self.mock:
            return {
                "ok": True,
                "status_code": 200,
                "message_id": "mock-msg-001",
                "preview": preview,
                "error": "",
            }

        if _is_missing_or_placeholder(self.token) or _is_missing_or_placeholder(
            self.room_id
        ):
            return {
                "ok": False,
                "status_code": 0,
                "message_id": "",
                "preview": preview,
                "error": "WEBEX_TOKEN atau WEBEX_ROOM_ID kosong atau masih placeholder pada mode live.",
            }

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        payload = {"roomId": self.room_id, "markdown": preview}

        try:
            resp = requests.post(
                WEBEX_MESSAGES_URL,
                headers=headers,
                json=payload,
                timeout=15,
            )
            if 200 <= resp.status_code < 300:
                data = resp.json() if resp.content else {}
                return {
                    "ok": True,
                    "status_code": resp.status_code,
                    "message_id": str(data.get("id", "")),
                    "preview": preview,
                    "error": "",
                }

            return {
                "ok": False,
                "status_code": resp.status_code,
                "message_id": "",
                "preview": preview,
                "error": redact_secrets(
                    f"HTTP {resp.status_code}: {resp.text}", [self.token]
                ),
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "status_code": 0,
                "message_id": "",
                "preview": preview,
                "error": redact_secrets(str(exc), [self.token]),
            }

"""STUB AWAL (Fase 0) - Kerangka fungsional minimal Webex Notifier.

Modul ini akan disempurnakan oleh Rizki Azura (2456301053)
di branch feat/zura-webex-notifier.
"""

from __future__ import annotations

import os
import requests

from src.yang_payloads import redact_secrets

WEBEX_MESSAGES_URL = "https://webexapis.com/v1/messages"


def format_change_message(summary: dict) -> str:
    """Format pesan Markdown ringkas untuk laporan perubahan ke Webex Teams."""
    host = summary.get("host", "-")
    mode = summary.get("mode", "mock")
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

    return "\n".join(lines)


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
        )
        self.room_id = room_id or os.getenv("WEBEX_ROOM_ID") or ""
        self.mock = bool(mock)

    def send_change_report(self, summary: dict) -> dict:
        """Kirim laporan Markdown ke Webex Room atau kembalikan respons mock."""
        preview = format_change_message(summary)

        if self.mock:
            return {
                "ok": True,
                "status_code": 200,
                "message_id": "mock-msg-001",
                "preview": preview,
                "error": "",
            }

        if not self.token or not self.room_id:
            return {
                "ok": False,
                "status_code": 0,
                "message_id": "",
                "preview": preview,
                "error": "WEBEX_TOKEN atau WEBEX_ROOM_ID tidak boleh kosong pada mode live.",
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

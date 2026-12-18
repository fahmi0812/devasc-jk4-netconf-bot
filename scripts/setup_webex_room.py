"""Helper interaktif/env untuk membuat room Webex Teams Activity 5."""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

WEBEX_ROOMS_URL = "https://webexapis.com/v1/rooms"
WEBEX_MEMBERSHIPS_URL = "https://webexapis.com/v1/memberships"
DEFAULT_ROOM_TITLE = "NetDevOps JK4 - Activity 5"


def _is_placeholder(value: str) -> bool:
    return not value or value.strip().startswith("isi_")


def create_webex_room(token: str, title: str = DEFAULT_ROOM_TITLE) -> str:
    """Buat room Webex baru dan kembalikan roomId."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    resp = requests.post(
        WEBEX_ROOMS_URL,
        headers=headers,
        json={"title": title},
        timeout=15,
    )
    if not (200 <= resp.status_code < 300):
        raise RuntimeError(
            f"Gagal membuat room Webex (HTTP {resp.status_code}): {resp.text}"
        )
    data = resp.json()
    room_id = str(data.get("id", "")).strip()
    if not room_id:
        raise RuntimeError("Respons Webex API tidak menyertakan room id.")
    return room_id


def invite_member(token: str, room_id: str, email: str) -> tuple[bool, str]:
    """Undang satu email anggota ke room Webex."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(
            WEBEX_MEMBERSHIPS_URL,
            headers=headers,
            json={"roomId": room_id, "personEmail": email},
            timeout=15,
        )
    except requests.RequestException as exc:
        safe_err = str(exc).replace(token, "[REDACTED]") if token else str(exc)
        return False, safe_err
    if 200 <= resp.status_code < 300:
        return True, "ok"
    safe_body = resp.text.replace(token, "[REDACTED]") if token else resp.text
    return False, f"HTTP {resp.status_code}: {safe_body}"


def main(argv: list[str] | None = None) -> int:
    """Jalankan setup room Webex Teams tanpa pernah mencetak token."""
    load_dotenv(dotenv_path=Path.cwd() / ".env")

    parser = argparse.ArgumentParser(
        description="Buat room Webex 'NetDevOps JK4 - Activity 5' dan dapatkan WEBEX_ROOM_ID."
    )
    parser.add_argument(
        "--title",
        default=DEFAULT_ROOM_TITLE,
        help="Nama room Webex yang akan dibuat",
    )
    parser.add_argument(
        "--emails",
        default="",
        help="Daftar email anggota dipisahkan koma (opsional)",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Jangan minta input interaktif jika token/email berasal dari env",
    )
    args = parser.parse_args(argv)

    token = (
        os.getenv("WEBEX_TOKEN") or os.getenv("WEBEX_BOT_TOKEN") or ""
    ).strip()
    if _is_placeholder(token):
        if args.non_interactive:
            print(
                "Error: WEBEX_TOKEN belum diisi pada environment atau .env.",
                file=sys.stderr,
            )
            return 2
        token = getpass.getpass(
            "Masukkan WEBEX_TOKEN (input disembunyikan): "
        ).strip()

    if _is_placeholder(token):
        print("Error: token Webex tidak boleh kosong.", file=sys.stderr)
        return 2

    try:
        room_id = create_webex_room(token=token, title=args.title)
    except Exception as exc:
        safe_msg = str(exc).replace(token, "[REDACTED]")
        print(f"Error: {safe_msg}", file=sys.stderr)
        return 1

    raw_emails = args.emails or os.getenv("WEBEX_INVITE_EMAILS", "")
    if not raw_emails and not args.non_interactive:
        raw_emails = input(
            "Masukkan email anggota untuk diundang (pisahkan koma, Enter untuk lewati): "
        ).strip()

    emails = [e.strip() for e in raw_emails.split(",") if e.strip()]
    for email in emails:
        ok, detail = invite_member(token=token, room_id=room_id, email=email)
        if ok:
            print(f"Undangan terkirim ke: {email}")
        else:
            safe_detail = detail.replace(token, "[REDACTED]")
            print(f"Peringatan undangan gagal untuk {email}: {safe_detail}")

    print("\nRoom Webex berhasil dibuat. Tempel baris ini ke file .env:")
    print(f"WEBEX_ROOM_ID={room_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

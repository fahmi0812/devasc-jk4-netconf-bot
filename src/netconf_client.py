"""Klien otomasi NETCONF untuk mode mock dan Cisco IOS XE sandbox live."""

from __future__ import annotations

from src.yang_payloads import (
    MOCK_AFTER_XML,
    MOCK_BEFORE_XML,
    YANG_MODELS,
    YANG_NAMESPACES,
    build_atomic_changes_payload,
    build_interfaces_filter,
    build_mock_after_xml,
    build_remove_loopbacks_payload,
    parse_interfaces_state,
    pretty_xml,
    redact_secrets,
)


class NetconfClientError(RuntimeError):
    """Error yang dilempar saat operasi NETCONF live gagal."""


class NetconfAutomationClient:
    """Klien NETCONF dengan mode mock offline dan mode live via ncclient."""

    def __init__(
        self,
        host: str,
        port: int = 830,
        username: str = "",
        password: str = "",
        mock: bool = True,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self.mock = bool(mock)
        self._mock_applied = False
        self._mock_after_xml = MOCK_AFTER_XML

    def _connect(self):
        """Buat koneksi SSH NETCONF; lazy-import ncclient hanya saat live."""
        from ncclient import manager

        # hostkey_verify=False khusus untuk lingkungan Cisco DevNet Sandbox lab.
        return manager.connect(
            host=self.host,
            port=self.port,
            username=self.username,
            password=self.password,
            hostkey_verify=False,
            device_params={"name": "iosxe"},
            allow_agent=False,
            look_for_keys=False,
            timeout=30,
        )

    @staticmethod
    def _has_writable_running(capabilities) -> bool:
        """Periksa apakah server NETCONF mendukung datastore writable-running."""
        return any("writable-running" in str(cap) for cap in capabilities)

    @staticmethod
    def _extract_yang_capabilities(capabilities) -> list[str]:
        """Saring daftar capability yang relevan dengan model YANG yang dipakai."""
        relevant = []
        for cap in capabilities:
            cap_str = str(cap)
            if any(model in cap_str for model in YANG_MODELS):
                relevant.append(cap_str)
        return relevant

    def probe_capabilities(self) -> dict:
        """Uji koneksi NETCONF dan laporkan target datastore serta YANG capabilities."""
        if self.mock:
            return {
                "ok": True,
                "target_datastore": "running",
                "yang_capabilities": [
                    f"{YANG_NAMESPACES[model]}?module={model}" for model in YANG_MODELS
                ],
                "error": "",
            }

        try:
            with self._connect() as conn:
                caps = list(conn.server_capabilities)
                datastore = (
                    "running" if self._has_writable_running(caps) else "candidate"
                )
                return {
                    "ok": True,
                    "target_datastore": datastore,
                    "yang_capabilities": self._extract_yang_capabilities(caps),
                    "error": "",
                }
        except Exception as exc:
            return {
                "ok": False,
                "target_datastore": "running",
                "yang_capabilities": [],
                "error": redact_secrets(str(exc), [self.password]),
            }

    def get_running_config(self) -> str:
        """Ambil running-config subtree ietf-interfaces ter-pretty-print."""
        if self.mock:
            raw_xml = self._mock_after_xml if self._mock_applied else MOCK_BEFORE_XML
            return pretty_xml(raw_xml)

        try:
            with self._connect() as conn:
                reply = conn.get_config(
                    source="running",
                    filter=("subtree", build_interfaces_filter()),
                )
                return pretty_xml(reply.data_xml)
        except Exception as exc:
            raise NetconfClientError(
                redact_secrets(str(exc), [self.password])
            ) from exc

    def _edit_config_payload(self, payload_xml: str) -> None:
        """Kirim payload edit-config ke running atau locked candidate + commit."""
        with self._connect() as conn:
            if self._has_writable_running(conn.server_capabilities):
                conn.edit_config(target="running", config=payload_xml)
                return

            with conn.locked("candidate"):
                try:
                    conn.edit_config(target="candidate", config=payload_xml)
                    conn.commit()
                except Exception:
                    try:
                        conn.discard_changes()
                    except Exception:
                        pass
                    raise

    def rollback_interfaces(self, loopback_ids: list[int]) -> bool:
        """Hapus interface Loopback secara idempoten tanpa melempar exception."""
        if self.mock:
            self._mock_applied = False
            return True

        try:
            payload = build_remove_loopbacks_payload(loopback_ids)
            self._edit_config_payload(payload)
            return True
        except Exception:
            return False

    @staticmethod
    def _build_changes_verification(
        config: dict, before_state: dict, after_state: dict
    ) -> list[dict]:
        """Verifikasi 3 perubahan pada state after dibanding konfigurasi target."""
        p_name = f"Loopback{int(config['primary_id'])}"
        s_name = f"Loopback{int(config['secondary_id'])}"
        p_after = after_state.get(p_name, {})
        s_after = after_state.get(s_name, {})
        p_before = before_state.get(p_name, {})
        s_before = before_state.get(s_name, {})

        c1_ok = (
            not p_before.get("exists", False)
            and p_after.get("exists", False)
            and p_after.get("enabled", False) is True
            and p_after.get("ip") == str(config["primary_ip"])
            and p_after.get("netmask") == str(config["netmask"])
        )
        c2_ok = (
            not s_before.get("exists", False)
            and s_after.get("exists", False)
            and s_after.get("enabled", False) is True
            and s_after.get("ip") == str(config["secondary_ip"])
            and s_after.get("netmask") == str(config["netmask"])
        )
        c3_ok = p_after.get("description") == str(
            config["primary_desc"]
        ) and s_after.get("description") == str(config["secondary_desc"])

        return [
            {
                "id": 1,
                "name": f"Buat & aktifkan {p_name} + IPv4 /32",
                "verified": c1_ok,
                "detail": (
                    f"{p_name}: {p_after.get('ip', '')}/{p_after.get('netmask', '')} "
                    f"(enabled={p_after.get('enabled', False)})"
                ),
            },
            {
                "id": 2,
                "name": f"Buat & aktifkan {s_name} + IPv4 /32",
                "verified": c2_ok,
                "detail": (
                    f"{s_name}: {s_after.get('ip', '')}/{s_after.get('netmask', '')} "
                    f"(enabled={s_after.get('enabled', False)})"
                ),
            },
            {
                "id": 3,
                "name": f"Tetapkan deskripsi audit pada {p_name} & {s_name}",
                "verified": c3_ok,
                "detail": (
                    f"{p_name}='{p_after.get('description', '')}', "
                    f"{s_name}='{s_after.get('description', '')}'"
                ),
            },
        ]

    def apply_three_changes(self, config: dict) -> dict:
        """Tangkap before, terapkan 3 perubahan atomik, tangkap after, dan verifikasi."""
        primary_id = int(config["primary_id"])
        secondary_id = int(config["secondary_id"])
        loopback_ids = [primary_id, secondary_id]
        before_xml = ""
        after_xml = ""
        before_state: dict = {}
        after_state: dict = {}

        try:
            before_xml = self.get_running_config()
            before_state = parse_interfaces_state(before_xml, loopback_ids)

            if any(item.get("exists") for item in before_state.values()):
                self.rollback_interfaces(loopback_ids)
                before_xml = self.get_running_config()
                before_state = parse_interfaces_state(before_xml, loopback_ids)

            payload = build_atomic_changes_payload(config)
            if self.mock:
                self._mock_after_xml = build_mock_after_xml(config)
                self._mock_applied = True
            else:
                self._edit_config_payload(payload)

            after_xml = self.get_running_config()
            after_state = parse_interfaces_state(after_xml, loopback_ids)
            changes = self._build_changes_verification(
                config, before_state, after_state
            )

            all_verified = before_state != after_state and all(
                item["verified"] for item in changes
            )
            if not all_verified:
                rolled_back = self.rollback_interfaces(loopback_ids)
                return {
                    "status": "error",
                    "yang_models": list(YANG_MODELS),
                    "before_xml": before_xml,
                    "after_xml": after_xml,
                    "before_state": before_state,
                    "after_state": after_state,
                    "changes": changes,
                    "rolled_back": rolled_back,
                    "error": "Verifikasi 3 perubahan pada running-config after gagal.",
                }

            return {
                "status": "ok",
                "yang_models": list(YANG_MODELS),
                "before_xml": before_xml,
                "after_xml": after_xml,
                "before_state": before_state,
                "after_state": after_state,
                "changes": changes,
                "rolled_back": False,
                "error": "",
            }
        except Exception as exc:
            rolled_back = self.rollback_interfaces(loopback_ids)
            return {
                "status": "error",
                "yang_models": list(YANG_MODELS),
                "before_xml": before_xml,
                "after_xml": after_xml,
                "before_state": before_state,
                "after_state": after_state,
                "changes": [],
                "rolled_back": rolled_back,
                "error": redact_secrets(str(exc), [self.password]),
            }

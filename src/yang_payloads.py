"""Builder payload XML YANG, parser state interface, dan redaksi secret."""

from __future__ import annotations

import re
import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

YANG_MODELS = ["ietf-interfaces", "iana-if-type", "ietf-ip"]

YANG_NAMESPACES = {
    "ietf-interfaces": "urn:ietf:params:xml:ns:yang:ietf-interfaces",
    "iana-if-type": "urn:ietf:params:xml:ns:yang:iana-if-type",
    "ietf-ip": "urn:ietf:params:xml:ns:yang:ietf-ip",
    "netconf": "urn:ietf:params:xml:ns:netconf:base:1.0",
}

MOCK_BEFORE_XML = """<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
    <interface>
      <name>GigabitEthernet1</name>
      <description>MANAGEMENT INTERFACE - DO NOT TOUCH</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:ethernetCsmacd</type>
      <enabled>true</enabled>
      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
        <address>
          <ip>10.10.20.48</ip>
          <netmask>255.255.255.0</netmask>
        </address>
      </ipv4>
    </interface>
  </interfaces>
</data>"""

MOCK_AFTER_XML = """<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
    <interface>
      <name>GigabitEthernet1</name>
      <description>MANAGEMENT INTERFACE - DO NOT TOUCH</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:ethernetCsmacd</type>
      <enabled>true</enabled>
      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
        <address>
          <ip>10.10.20.48</ip>
          <netmask>255.255.255.0</netmask>
        </address>
      </ipv4>
    </interface>
    <interface>
      <name>Loopback245</name>
      <description>NetDevOps-JK4-Act5-L1-Monitor</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
      <enabled>true</enabled>
      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
        <address>
          <ip>10.245.5.1</ip>
          <netmask>255.255.255.255</netmask>
        </address>
      </ipv4>
    </interface>
    <interface>
      <name>Loopback246</name>
      <description>NetDevOps-JK4-Act5-L2-Backup</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
      <enabled>true</enabled>
      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">
        <address>
          <ip>10.245.6.1</ip>
          <netmask>255.255.255.255</netmask>
        </address>
      </ipv4>
    </interface>
  </interfaces>
</data>"""


def _localname(tag: str) -> str:
    """Ambil nama lokal tag XML tanpa URI namespace."""
    return tag.rsplit("}", 1)[-1]


def _render_loopback_block(
    loopback_id: int,
    ip_address: str,
    netmask: str,
    description: str,
) -> str:
    """Bangun satu blok XML <interface> Loopback sesuai YANG IETF."""
    name = escape(f"Loopback{int(loopback_id)}")
    desc = escape(str(description))
    ip_val = escape(str(ip_address))
    mask_val = escape(str(netmask))
    return (
        "    <interface>\n"
        f"      <name>{name}</name>\n"
        f"      <description>{desc}</description>\n"
        '      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
        "ianaift:softwareLoopback</type>\n"
        "      <enabled>true</enabled>\n"
        '      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">\n'
        "        <address>\n"
        f"          <ip>{ip_val}</ip>\n"
        f"          <netmask>{mask_val}</netmask>\n"
        "        </address>\n"
        "      </ipv4>\n"
        "    </interface>"
    )


def build_mock_after_xml(config: dict) -> str:
    """Bangun fixture XML after untuk mode mock sesuai nilai config aktif."""
    primary_block = _render_loopback_block(
        loopback_id=int(config["primary_id"]),
        ip_address=str(config["primary_ip"]),
        netmask=str(config["netmask"]),
        description=str(config["primary_desc"]),
    )
    secondary_block = _render_loopback_block(
        loopback_id=int(config["secondary_id"]),
        ip_address=str(config["secondary_ip"]),
        netmask=str(config["netmask"]),
        description=str(config["secondary_desc"]),
    )
    return (
        '<data xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">\n'
        '  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">\n'
        "    <interface>\n"
        "      <name>GigabitEthernet1</name>\n"
        "      <description>MANAGEMENT INTERFACE - DO NOT TOUCH</description>\n"
        '      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
        "ianaift:ethernetCsmacd</type>\n"
        "      <enabled>true</enabled>\n"
        '      <ipv4 xmlns="urn:ietf:params:xml:ns:yang:ietf-ip">\n'
        "        <address>\n"
        "          <ip>10.10.20.48</ip>\n"
        "          <netmask>255.255.255.0</netmask>\n"
        "        </address>\n"
        "      </ipv4>\n"
        "    </interface>\n"
        f"{primary_block}\n"
        f"{secondary_block}\n"
        "  </interfaces>\n"
        "</data>"
    )


def build_interfaces_filter() -> str:
    """Kembalikan subtree filter XML ietf-interfaces untuk get_config."""
    return '<interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces"/>'


def build_atomic_changes_payload(config: dict) -> str:
    """Bangun 1 payload edit-config atomik berisi 3 perubahan aman."""
    primary_block = _render_loopback_block(
        loopback_id=int(config["primary_id"]),
        ip_address=str(config["primary_ip"]),
        netmask=str(config["netmask"]),
        description=str(config["primary_desc"]),
    )
    secondary_block = _render_loopback_block(
        loopback_id=int(config["secondary_id"]),
        ip_address=str(config["secondary_ip"]),
        netmask=str(config["netmask"]),
        description=str(config["secondary_desc"]),
    )
    return (
        '<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">\n'
        '  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">\n'
        f"{primary_block}\n"
        f"{secondary_block}\n"
        "  </interfaces>\n"
        "</config>"
    )


def build_remove_loopbacks_payload(loopback_ids: list[int]) -> str:
    """Bangun payload idempoten nc:operation='remove' untuk rollback Loopback."""
    blocks = []
    for lid in loopback_ids:
        name = escape(f"Loopback{int(lid)}")
        blocks.append(
            '    <interface nc:operation="remove">\n'
            f"      <name>{name}</name>\n"
            '      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">'
            "ianaift:softwareLoopback</type>\n"
            "    </interface>"
        )
    joined_blocks = "\n".join(blocks)
    return (
        '<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"\n'
        '        xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">\n'
        '  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">\n'
        f"{joined_blocks}\n"
        "  </interfaces>\n"
        "</config>"
    )


def parse_interfaces_state(xml_text: str, loopback_ids: list[int]) -> dict:
    """Ekstrak state interface Loopback dari XML respons NETCONF."""
    result: dict[str, dict] = {
        f"Loopback{int(lid)}": {
            "exists": False,
            "name": f"Loopback{int(lid)}",
            "enabled": False,
            "description": "",
            "ip": "",
            "netmask": "",
        }
        for lid in loopback_ids
    }

    if not xml_text or not xml_text.strip():
        return result

    root = ET.fromstring(xml_text)
    for elem in root.iter():
        if _localname(elem.tag) != "interface":
            continue

        iface_name = ""
        description = ""
        enabled = False
        ip_val = ""
        netmask_val = ""

        for child in elem:
            child_name = _localname(child.tag)
            if child_name == "name" and child.text:
                iface_name = child.text.strip()
            elif child_name == "description" and child.text:
                description = child.text.strip()
            elif child_name == "enabled" and child.text:
                enabled = child.text.strip().lower() == "true"
            elif child_name == "ipv4":
                for ipv4_child in child:
                    if _localname(ipv4_child.tag) != "address":
                        continue
                    for addr_child in ipv4_child:
                        addr_name = _localname(addr_child.tag)
                        if addr_name == "ip" and addr_child.text and not ip_val:
                            ip_val = addr_child.text.strip()
                        elif (
                            addr_name == "netmask"
                            and addr_child.text
                            and not netmask_val
                        ):
                            netmask_val = addr_child.text.strip()

        if iface_name in result:
            result[iface_name] = {
                "exists": True,
                "name": iface_name,
                "enabled": enabled,
                "description": description,
                "ip": ip_val,
                "netmask": netmask_val,
            }

    return result


def _strip_dom_whitespace(node) -> None:
    """Bersihkan text node whitespace murni dari DOM sebelum toprettyxml."""
    to_remove = []
    for child in node.childNodes:
        if child.nodeType == child.TEXT_NODE and not child.data.strip():
            to_remove.append(child)
        elif child.hasChildNodes():
            _strip_dom_whitespace(child)
    for child in to_remove:
        node.removeChild(child)


def pretty_xml(xml_text: str) -> str:
    """Rapikan indentasi XML memakai minidom tanpa menghilangkan deklarasi namespace."""
    cleaned = xml_text.strip()
    if not cleaned:
        return ""

    dom = minidom.parseString(cleaned.encode("utf-8"))
    _strip_dom_whitespace(dom)
    pretty = dom.documentElement.toprettyxml(indent="  ")
    lines = [line for line in pretty.splitlines() if line.strip()]
    return "\n".join(lines) + "\n"


def redact_secrets(text: str, secrets: list[str]) -> str:
    """Ganti seluruh secret non-kosong dan Bearer token dengan [REDACTED]."""
    if not text:
        return text

    sanitized = str(text)
    non_empty = sorted(
        {str(secret) for secret in secrets if secret},
        key=len,
        reverse=True,
    )
    for secret in non_empty:
        sanitized = sanitized.replace(secret, "[REDACTED]")

    sanitized = re.sub(
        r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/=]+",
        r"\1[REDACTED]",
        sanitized,
    )
    return sanitized


def render_yang_model_summary(
    capabilities: list[str] | None = None, payload_xml: str = ""
) -> str:
    """Susun ringkasan modul YANG, namespace, dan template XML untuk evidence."""
    lines = [
        "=== YANG MODELS USED (NetDevOps JK4 - Activity 5) ===",
        "",
        "Standard IETF YANG Models:",
    ]
    for model in YANG_MODELS:
        lines.append(f"- {model}: {YANG_NAMESPACES[model]}")

    lines.extend(["", "NETCONF Base Namespace:", f"- netconf: {YANG_NAMESPACES['netconf']}"])

    if capabilities:
        lines.extend(["", "Relevant Server YANG Capabilities:"])
        for cap in capabilities:
            lines.append(f"- {cap}")

    if payload_xml:
        lines.extend(["", "Atomic <edit-config> Payload Template:", payload_xml])

    return "\n".join(lines) + "\n"

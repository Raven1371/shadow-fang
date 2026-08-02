import json
import socket
import struct
import zipfile
from pathlib import Path
from types import SimpleNamespace

from nmap_flow_analyzer.cli import _run_streaming_adapters
from nmap_flow_analyzer.shadow_evidence import export_shadow_evidence, import_shadow_evidence
from shadow_core.evidence import inspect_package, validate_package
from shadow_core.hashing import sha256_file
from shadow_core.serialization import parse_jsonl

from shadow_fang.evidence import export_case, import_shadow_package


def packet() -> bytes:
    ethernet = bytes.fromhex("00112233445566778899aabb0800")
    udp = struct.pack("!HHHH", 53000, 53, 8, 0)
    ip = bytes([0x45, 0, 0, 28, 0, 1, 0, 0, 64, 17, 0, 0])
    return ethernet + ip + socket.inet_aton("192.0.2.10") + socket.inet_aton("198.51.100.53") + udp


def write_pcap(path: Path) -> None:
    frame = packet()
    path.write_bytes(
        b"\xd4\xc3\xb2\xa1" + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 1_700_000_000, 0, len(frame), len(frame)) + frame
    )


def test_claw_core_fang_round_trip_preserves_adapter_lineage(factory, tmp_path: Path) -> None:
    pcap = tmp_path / "capture.pcap"
    write_pcap(pcap)
    eve = tmp_path / "eve.jsonl"
    eve.write_text(json.dumps({"timestamp": "2026-01-01T00:00:00Z", "event_type": "alert", "flow_id": 7, "host": "sensor-a"}) + "\n", encoding="utf-8")
    nmap = tmp_path / "scan.xml"
    nmap.write_text("<nmaprun/>", encoding="utf-8")
    staging = tmp_path / "claw"
    staging.mkdir()
    (staging / "normalized_data.json").write_text("{}", encoding="utf-8")
    _run_streaming_adapters(SimpleNamespace(
        packet_payload_limit=0, flow_table_limit=100, ingestion_strict=True,
        pcap=[pcap], pcapng=[], suricata_eve=[eve], suricata_rules=[],
    ), staging)
    claw_package = export_shadow_evidence(
        staging, nmap, (), "case-cross-product", "Cross product",
        pcap_paths=[pcap], eve_paths=[eve],
    )
    assert validate_package(claw_package).valid
    claw_inspection = inspect_package(claw_package)
    assert claw_inspection["manifest"]["source_count"] == 2  # Nmap plus capture
    assert claw_inspection["manifest"]["perspective_count"] == 3  # Nmap, native, Suricata
    with zipfile.ZipFile(claw_package) as archive:
        events = parse_jsonl(archive.read("normalized/events.jsonl"))
        packet_event = next(item for item in events if item["message"].endswith("packet record"))
        alert_event = next(item for item in events if item["message"].endswith("suricata.alert record"))
        assert packet_event["shadow"]["independent_source_id"] == alert_event["shadow"]["independent_source_id"]
        assert packet_event["shadow"]["packet_number"] == 1
        assert alert_event["shadow"]["line_number"] == 1
        assert archive.read("evidence/pcap/0/capture.pcap") == pcap.read_bytes()
        assert archive.read("evidence/suricata/eve/0/eve.jsonl") == eve.read_bytes()
    with factory() as session:
        imported = import_shadow_package(session, claw_package, tmp_path / "fang-evidence")
        session.commit()
        assert imported.raw_sha256 == sha256_file(claw_package)
        fang_package = export_case(session, "case-cross-product", tmp_path / "fang-export.shadowevidence.zip")
        session.commit()
    assert validate_package(fang_package).valid
    destination = import_shadow_evidence(fang_package, tmp_path / "claw-reimport")
    assert destination.is_dir()
    assert (destination / "provenance" / "provenance.json").is_file()

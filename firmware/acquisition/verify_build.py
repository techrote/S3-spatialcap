#!/usr/bin/env python3
"""Validate effective target/configuration and summarize hosted-build artifacts.

This catches settings ignored by Kconfig; it never certifies physical behavior.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(build_dir: Path, profile: str) -> dict:
    desc = json.loads((build_dir / "project_description.json").read_text())
    if desc["target"] != "esp32s3":
        raise ValueError("build target is not ESP32-S3")
    config_path = Path(desc["config_file"])
    config = dict(line.split("=", 1) for line in config_path.read_text().splitlines() if line.startswith("CONFIG_") and "=" in line)
    profiles = {"field1": 0x10, "field7": 0x7f0, "field13": 0x7ff6, "usb-serial-jtag": 0x7f0}
    if int(config["CONFIG_SPATIALCAP_CHANNEL_MASK"], 0) != profiles[profile]:
        raise ValueError("effective channel mask does not match requested profile")
    if config.get("CONFIG_FREERTOS_HZ") != "1000":
        raise ValueError("expected 1 kHz configured RTOS tick")
    if profile == "usb-serial-jtag":
        if config.get("CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG") != "y":
            raise ValueError("USB Serial/JTAG console was not selected")
        transport = {"kind": "usb-serial-jtag", "not_usb_otg_midi": True}
    else:
        if config.get("CONFIG_ESP_CONSOLE_UART_CUSTOM") != "y" or config.get("CONFIG_ESP_CONSOLE_UART_BAUDRATE") != "921600":
            raise ValueError("effective UART setting is not custom 921600 baud")
        if config.get("CONFIG_ESP_CONSOLE_UART_NUM") != "0":
            raise ValueError("expected UART0")
        transport = {"kind": "uart0", "baudrate": 921600, "tx_gpio": int(config["CONFIG_ESP_CONSOLE_UART_TX_GPIO"]),
                     "rx_gpio": int(config["CONFIG_ESP_CONSOLE_UART_RX_GPIO"])}
    elf_path = build_dir / desc["app_elf"]
    header = elf_path.read_bytes()[:20]
    if header[:6] != b"\x7fELF\x01\x01" or int.from_bytes(header[18:20], "little") != 94:
        raise ValueError("application is not a 32-bit little-endian Xtensa ELF")
    source = Path(__file__).parent
    identity = (build_dir / "esp-idf/main/source_identity.h").read_text()
    commit = re.search(r'SPATIALCAP_SOURCE_SHA "([^"\n]+)"', identity).group(1)
    files = {}
    for name in (desc["app_bin"], desc["app_elf"], "bootloader/bootloader.bin", "partition_table/partition-table.bin"):
        path = build_dir / name
        files[name] = {"sha256": sha256(path), "bytes": path.stat().st_size}
    return {"profile": profile, "result": "PASS", "evidence_class": "hosted_build", "physical_status": "NOT RUN",
            "target": desc["target"], "sdk_tag": desc["git_revision"], "source_revision_at_configure": commit,
            "compiler": subprocess.check_output([desc["c_compiler"], "--version"], text=True).splitlines()[0],
            "transport": transport, "channel_mask": config["CONFIG_SPATIALCAP_CHANNEL_MASK"],
            "requested_period_ms": int(config["CONFIG_SPATIALCAP_PERIOD_MS"]),
            "sdkconfig_sha256": sha256(config_path), "application_source_sha256": sha256(source / "main/acquisition.c"),
            "files": files}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("--profile", required=True, choices=("field1", "field7", "field13", "usb-serial-jtag"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(verify(args.build_dir.resolve(), args.profile), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")


if __name__ == "__main__":
    main()

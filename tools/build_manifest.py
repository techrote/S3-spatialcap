"""Bind compiled artifacts to exact source/configuration without physical claims."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], text=True).strip()
    if dirty:
        raise SystemExit("tracked source differs from HEAD; commit before producing a qualification manifest")
    description = json.loads((args.build / "project_description.json").read_text())
    if description.get("target") != "esp32s3" or description.get("git_revision") != "v5.5.2":
        raise SystemExit("effective target/SDK differs from esp32s3 / v5.5.2")
    identity = (args.build / "esp-idf/main/source_identity.h").read_text()
    configured_source = re.search(r'SPATIALCAP_SOURCE_SHA "([^"\n]+)"', identity)
    if not configured_source or configured_source.group(1) != source:
        raise SystemExit("configured firmware source identity differs from current HEAD; reconfigure")
    elf = (args.build / description["app_elf"]).read_bytes()
    if elf[:6] != b"\x7fELF\x01\x01" or int.from_bytes(elf[18:20], "little") != 94:
        raise SystemExit("application is not a 32-bit little-endian Xtensa ELF")
    if source.encode("ascii") not in elf:
        raise SystemExit("ELF does not contain its declared source identity")
    config_path = Path(description["config_file"])
    config = dict(line.split("=", 1) for line in config_path.read_text().splitlines()
                  if line.startswith("CONFIG_") and "=" in line)
    if args.profile == "native-usb-midi":
        required = {"CONFIG_TINYUSB_MIDI_COUNT": "1", "CONFIG_ESP_CONSOLE_UART_CUSTOM": "y",
                    "CONFIG_ESP_CONSOLE_UART_BAUDRATE": "921600", "CONFIG_ESP_CONSOLE_UART_NUM": "0",
                    "CONFIG_ESP_CONSOLE_UART_TX_GPIO": "43", "CONFIG_ESP_CONSOLE_UART_RX_GPIO": "44",
                    "CONFIG_FREERTOS_HZ": "1000"}
        if any(config.get(key) != value for key, value in required.items()):
            raise SystemExit("native MIDI effective Kconfig differs from the qualified profile")
        if config.get("CONFIG_TINYUSB_CDC_ENABLED") == "y":
            raise SystemExit("MIDI specimen must leave CDC disabled")
    artifacts = {str(path.relative_to(args.build)): {"bytes": path.stat().st_size, "sha256": digest(path)}
                 for pattern in ("*.bin", "*.elf", "bootloader/*.bin", "partition_table/*.bin", "sdkconfig", "config/sdkconfig.h", "flasher_args.json")
                 for path in args.build.glob(pattern) if path.is_file()}
    if not any(name.endswith(".elf") for name in artifacts):
        raise SystemExit("no target ELF: cannot publish a successful build manifest")
    report = {"evidence_class": "hosted-build", "target": "esp32s3", "sdk_pin": "v5.5.2",
              "profile": args.profile, "source_sha": source, "source_tree": tree,
              "configured_source_sha": configured_source.group(1), "sdkconfig_sha256": digest(config_path),
              "effective_sdk": description["git_revision"], "xtensa_elf_verified": True,
              "platform": platform.platform(), "artifacts": artifacts,
              "physical_flash": "NOT RUN", "physical_acquisition": "NOT RUN",
              "physical_USB": "NOT RUN", "disposition": "Draft/HOLD"}
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"profile": args.profile, "source_sha": source, "artifact_count": len(artifacts)}))


if __name__ == "__main__":
    main()

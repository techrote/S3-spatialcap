"""Bind compiled artifacts to exact source/configuration without physical claims."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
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
    artifacts = {str(path.relative_to(args.build)): {"bytes": path.stat().st_size, "sha256": digest(path)}
                 for pattern in ("*.bin", "*.elf", "bootloader/*.bin", "partition_table/*.bin", "sdkconfig", "config/sdkconfig.h", "flasher_args.json")
                 for path in args.build.glob(pattern) if path.is_file()}
    if not any(name.endswith(".elf") for name in artifacts):
        raise SystemExit("no target ELF: cannot publish a successful build manifest")
    report = {"evidence_class": "hosted-build", "target": "esp32s3", "sdk_pin": "v5.5.2",
              "profile": args.profile, "source_sha": source, "source_tree": tree,
              "platform": platform.platform(), "artifacts": artifacts,
              "physical_flash": "NOT RUN", "physical_acquisition": "NOT RUN",
              "physical_USB": "NOT RUN", "disposition": "Draft/HOLD"}
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"profile": args.profile, "source_sha": source, "artifact_count": len(artifacts)}))


if __name__ == "__main__":
    main()

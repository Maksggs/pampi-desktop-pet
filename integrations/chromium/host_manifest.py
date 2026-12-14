"""Print one-origin Native Messaging manifest; does not install anything."""
import argparse
import json
from pathlib import Path
import re


def manifest(extension_id, executable):
    if not re.fullmatch(r"[a-p]{32}", extension_id):
        raise ValueError("expected one Chromium extension ID")
    host = Path(executable).resolve(strict=True)
    if not host.is_file():
        raise ValueError("native host executable not found")
    return {"name": "io.github.maksggs.pampi", "description": "Pampi local activity hints",
            "path": str(host), "type": "stdio",
            "allowed_origins": [f"chrome-extension://{extension_id}/"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension_id")
    parser.add_argument("--host", default=Path(__file__).with_name("native_host.py"))
    args = parser.parse_args()
    try:
        print(json.dumps(manifest(args.extension_id, args.host), indent=2))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

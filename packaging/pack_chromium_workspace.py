"""Build the optional Linux Chromium addon; never open or register a browser."""
import argparse
import gzip
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "integrations" / "chromium"
FILES = {
    "extension/manifest.json": ("manifest.json", 0o644),
    "extension/search.js": ("search.js", 0o644),
    "extension/worker.js": ("worker.js", 0o644),
    "native-host/host_manifest.py": ("host_manifest.py", 0o644),
    "native-host/native_host.py": ("native_host.py", 0o755),
    "README.md": ("README.md", 0o644),
    "fixture/search.html": ("search_fixture.html", 0o644),
}


def package(source=SOURCE):
    manifest = json.loads((source / "manifest.json").read_bytes())
    # Fail closed if new access, scripts, or top-level declarations are added.
    # Updating this contract requires deliberate review, not merely repackaging.
    if (set(manifest) != {"manifest_version", "name", "description", "version",
                          "permissions", "background", "action"}
            or manifest["manifest_version"] != 3
            or sorted(manifest["permissions"]) != ["activeTab", "nativeMessaging", "scripting"]
            or manifest["background"] != {"service_worker": "worker.js"}
            or set(manifest["action"]) != {"default_title"}):
        raise ValueError("unexpected Chromium manifest access or entry points")
    inputs = {}
    for member, (filename, mode) in FILES.items():
        path = source / filename
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"expected regular source file: {filename}")
        inputs[member] = (path.read_bytes(), mode)
    result = BytesIO()
    with gzip.GzipFile(fileobj=result, mode="wb", mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as archive:
            for name, (payload, mode) in sorted(inputs.items()):
                entry = tarfile.TarInfo(name)
                entry.mode, entry.size = mode, len(payload)
                archive.addfile(entry, BytesIO(payload))
    data = result.getvalue()
    with tarfile.open(fileobj=BytesIO(data), mode="r:gz") as archive:
        actual = archive.getmembers()
        if len(actual) != len(inputs) or set(archive.getnames()) != set(inputs):
            raise ValueError("unexpected Chromium archive members")
        for entry in actual:
            payload, mode = inputs[entry.name]
            if not entry.isfile() or entry.mode != mode or archive.extractfile(entry).read() != payload:
                raise ValueError(f"invalid Chromium archive member: {entry.name}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "chromium-addon")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    artifact = args.out / "Pampi-chromium-addon-test.tar.gz"
    digest = artifact.with_name(artifact.name + ".sha256")
    if artifact.exists() or digest.exists():
        parser.error("output already exists; choose an empty output path")
    data = package()
    with artifact.open("xb") as stream:
        stream.write(data)
    with digest.open("x", encoding="ascii") as stream:
        stream.write(f"{hashlib.sha256(data).hexdigest()}  {artifact.name}\n")
    print(f"Verified Chromium addon: {artifact}")


if __name__ == "__main__":
    main()

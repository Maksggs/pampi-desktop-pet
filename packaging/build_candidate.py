"""Build and smoke-test a local native candidate. Never installs or publishes it."""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys

from build_metadata import bundle_info, stage_info


BINARIES = {
    "Darwin": "Pampi.app/Contents/MacOS/Pampi",
    "Windows": "Pampi/Pampi.exe",
    "Linux": "Pampi/Pampi",
}


def smoke_bundle(bundle: Path, system: str, *, qpa: str | None = None) -> None:
    env = dict(os.environ, QT_QPA_PLATFORM=qpa or "offscreen")
    platform_check = ["--expect-qpa", qpa] if qpa else []
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    binary = bundle.resolve() / BINARIES[system]
    runs = (("--smoke",), ("--smoke-controls",))
    for args in runs:
        subprocess.run([str(binary), *args, *platform_check], cwd=bundle, env=env, timeout=45, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist/candidate")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = Path(args.out).resolve()
    system = platform.system()
    if system not in BINARIES:
        parser.error(f"unsupported platform: {system}")
    if out.exists():
        parser.error("output already exists; choose an empty output path")
    out.mkdir(parents=True)
    metadata = out / "metadata"
    stage_info(root, metadata, system)
    package = [
        sys.executable, "-m", "PyInstaller", "--onedir", "--clean", "--noupx",
        "--name", "Pampi", "--collect-data", "pampi",
        "--exclude-module", "pampi.game_preview", "--exclude-module", "pampi.game_probe",
        "--add-data", f"{metadata}:pampi-build",
        "--workpath", str(out / "build"), "--specpath", str(out / "build"),
        "--distpath", str(out / "bundle"),
    ]
    if system in ("Windows", "Darwin"):
        package.append("--windowed")
    if system == "Darwin":
        package.extend(("--osx-bundle-identifier", "io.github.maksggs.pampi"))
        if platform.machine() == "arm64":
            package.extend(("--target-arch", "arm64"))
    subprocess.run(package + [str(root / "packaging/launcher.py")], cwd=root, check=True)
    bundle_info(out / "bundle", system)
    smoke_bundle(out / "bundle", system)
    print(f"Verification bundle: {out / 'bundle'}")


if __name__ == "__main__":
    main()

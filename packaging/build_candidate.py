"""Local native verification bundle. This script never publishes anything."""
import argparse
from pathlib import Path
import platform
import subprocess
import sys
import os


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist/candidate")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = Path(args.out).resolve()
    if out.exists():
        parser.error("output already exists; choose an empty output path")
    out.mkdir(parents=True)
    package = [
        sys.executable, "-m", "PyInstaller", "--onedir", "--clean", "--noupx",
        "--name", "Pampi", "--collect-data", "pampi",
        "--workpath", str(out / "build"), "--specpath", str(out / "build"),
        "--distpath", str(out / "bundle"),
    ]
    system = platform.system()
    if system in ("Windows", "Darwin"):
        package.append("--windowed")
    if system == "Darwin":
        package.extend(("--osx-bundle-identifier", "io.github.maksggs.pampi"))
    subprocess.run(package + [str(root / "packaging/launcher.py")], cwd=root, check=True)
    binary = {
        "Darwin": "Pampi.app/Contents/MacOS/Pampi",
        "Windows": "Pampi/Pampi.exe",
        "Linux": "Pampi/Pampi",
    }[system]
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    subprocess.run([str(out / "bundle" / binary), "--smoke"], cwd=out, env=env, timeout=45, check=True)
    # Native folders stay intact (including executable permissions and macOS symlinks).
    print(f"Verification bundle: {out / 'bundle'}")


if __name__ == "__main__":
    main()

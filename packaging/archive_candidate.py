"""Archive, unpack and smoke-test a native CI candidate; never publish it."""
import argparse
import hashlib
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import zipfile

from build_candidate import smoke_bundle
from build_metadata import bundle_info

TARGETS = {
    ("Linux", "x86_64"): ("linux-x64", ".tar.gz", "Pampi"),
    ("Windows", "amd64"): ("windows-x64", ".zip", "Pampi"),
    ("Windows", "x86_64"): ("windows-x64", ".zip", "Pampi"),
    ("Darwin", "arm64"): ("macos-arm64", ".zip", "Pampi.app"),
}


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def create_and_unpack(system: str, bundle: Path, bundle_name: str,
                      archive: Path, scratch: Path) -> None:
    # Apple's ditto preserves framework symlinks, permissions and bundle metadata.
    if system == "Darwin":
        subprocess.run(["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(bundle / bundle_name), str(archive)], check=True)
        subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), str(scratch)], check=True)
    elif system == "Windows":
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as zipped:
            for path in sorted((bundle / bundle_name).rglob("*")):
                if path.is_file():
                    zipped.write(path, path.relative_to(bundle).as_posix())
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(scratch)
    else:
        installer = Path(__file__).with_name("install_ubuntu.sh")
        with tarfile.open(archive, "x:gz") as packed:
            packed.add(bundle / bundle_name, arcname=bundle_name)
            packed.add(installer, arcname=installer.name, recursive=False)
        shutil.unpack_archive(archive, scratch, filter="data")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, choices=sorted({target[0] for target in TARGETS.values()}))
    parser.add_argument("--native-window-check", action="store_true",
                        help="Also open the unpacked window using the Windows or macOS Qt backend")
    parser.add_argument("--bundle", type=Path, default=Path("dist/candidate/bundle"))
    parser.add_argument("--out", type=Path, default=Path("dist/candidate/archives"))
    args = parser.parse_args()
    system = platform.system()
    target = TARGETS.get((system, platform.machine().lower()))
    if target is None or target[0] != args.platform:
        parser.error(f"requested {args.platform} on incompatible {system}/{platform.machine()}")
    native_qpa = {"Windows": "windows", "Darwin": "cocoa"}.get(system)
    if args.native_window_check and not native_qpa:
        parser.error("--native-window-check is only for Windows and macOS")
    label, suffix, bundle_name = target
    bundle = args.bundle.resolve()
    if not (bundle / bundle_name).is_dir():
        parser.error(f"bundle missing: {bundle / bundle_name}")
    args.out.mkdir(parents=True, exist_ok=True)
    archive = (args.out / f"Pampi-{label}-test{suffix}").resolve()
    digest = archive.with_name(archive.name + ".sha256")
    if archive.exists() or digest.exists():
        parser.error("candidate archive or checksum already exists")
    expected_info = bundle_info(bundle, system)
    # Verify a copy outside the checkout, in a path containing Unicode and spaces.
    with TemporaryDirectory(prefix="Pampi тест ") as scratch:
        create_and_unpack(system, bundle, bundle_name, archive, Path(scratch))
        if bundle_info(Path(scratch), system) != expected_info:
            raise RuntimeError("archive changed candidate metadata")
        smoke_bundle(Path(scratch), system)
        if system == "Linux":
            installer_probe = Path(__file__).with_name("probes") / "ubuntu_install.sh"
            subprocess.run(["bash", str(installer_probe), scratch], check=True, timeout=60)
        if args.native_window_check:
            smoke_bundle(Path(scratch), system, qpa=native_qpa)
    digest.write_bytes(f"{checksum(archive)}  {archive.name}\n".encode("ascii"))
    print(f"Verified extracted candidate: {archive}")


if __name__ == "__main__":
    main()

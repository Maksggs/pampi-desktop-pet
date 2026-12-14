"""List native payloads and notice evidence without extracting or running a ZIP."""
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from zipfile import ZipFile


INFO_PATHS = {
    "Windows": "Pampi/_internal/pampi-build/BUILD_INFO.json",
    "Darwin": "Pampi.app/Contents/Resources/pampi-build/BUILD_INFO.json",
}
MACH_MAGIC = {bytes.fromhex(mark) for mark in (
    "feedface", "cefaedfe", "feedfacf", "cffaedfe",
    "cafebabe", "bebafeca", "cafebabf", "bfbafeca",
)}


def native_format(head, stream):
    if head[:4] in MACH_MAGIC:
        return "Mach-O"
    if len(head) >= 64 and head[:2] == b"MZ":
        offset = int.from_bytes(head[60:64], "little")
        if 64 <= offset <= 4096:
            # Offsets below 64 point back into the DOS header.
            stream.seek(offset)
            if stream.read(4) == b"PE\0\0":
                return "PE"
    return None


def audit(path):
    with ZipFile(path) as archive:
        members = archive.infolist()
        names = {member.filename for member in members}
        if len(names) != len(members):
            raise ValueError("archive contains duplicate member names")
        descriptors = [(system, name) for system, name in INFO_PATHS.items() if name in names]
        if len(descriptors) != 1:
            raise ValueError("expected exactly one native candidate descriptor")
        system, descriptor = descriptors[0]
        build = json.loads(archive.read(descriptor))
        commit = build.get("commit")
        if build.get("system") != system or not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
            raise ValueError("invalid native candidate system or commit")
        notices = PurePosixPath(descriptor).parent / "notices"
        actual = set()
        native = []
        links = 0
        for member in sorted(members, key=lambda member: member.filename):
            if member.is_dir():
                continue
            if stat.S_ISLNK(member.external_attr >> 16):
                links += 1
                continue
            relative = PurePosixPath(member.filename)
            if relative.parent == notices:
                actual.add(relative.name)
            with archive.open(member) as stream:
                kind = native_format(stream.read(64), stream)
                if kind:
                    stream.seek(0)
                    sha = hashlib.file_digest(stream, "sha256").hexdigest()
                    native.append({"path": member.filename, "format": kind, "sha256": sha,
                                   "bytes": member.file_size})
        if "qt_license_references" in build:
            from build_metadata import check_qt_references
            reference_dir = PurePosixPath(descriptor).parent / "qt-license-reference"
            check_qt_references(build["qt_license_references"],
                                lambda name: archive.read((reference_dir / name).as_posix()))
        declared = {name for files in build["included_notices"].values() for name in files}
        if actual != declared:
            raise ValueError("packaged notice files do not match BUILD_INFO")
        expected = "PE" if system == "Windows" else "Mach-O"
        if not native or any(item["format"] != expected for item in native):
            raise ValueError("archive is missing expected native payloads or has mixed formats")
    with Path(path).open("rb") as stream:
        archive_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "archive_sha256": archive_sha, "build": build, "native_files": native,
        "native_counts_by_suffix": dict(Counter(PurePosixPath(item["path"]).suffix or "(none)"
                                                for item in native)),
        "unique_native_payloads": len({item["sha256"] for item in native}),
        "symlinks_excluded": links, "verified_notice_files": sorted(actual),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python packaging/audit_native_zip.py ARCHIVE.zip")
    print(json.dumps(audit(sys.argv[1]), indent=2, sort_keys=True))

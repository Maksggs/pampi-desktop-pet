"""List actual bundled Linux ELF libraries and locally evidenced providers."""
import argparse
import ast
from collections import Counter
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import re
import subprocess
import tarfile

from build_metadata import DEPENDENCIES, bundle_info

LIB_NAME = re.compile(r"[.]so(?:[.]|$)")
PACKAGE_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def elf_libraries(directory):
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or not path.is_file() or not LIB_NAME.search(path.name):
            continue
        with path.open("rb") as stream:
            if stream.read(4) == b"\x7fELF":
                yield path


def installed_owner(source):
    choices = (source, source.resolve())
    for path in dict.fromkeys(choices):
        result = subprocess.run(["dpkg-query", "-S", str(path)], text=True,
                                capture_output=True, check=False)
        owners = {line.split(": ", 1)[0] for line in result.stdout.splitlines()
                  if ": " in line and line.split(": ", 1)[1] == str(path)}
        if len(owners) == 1 and PACKAGE_NAME.fullmatch(package := owners.pop()):
            return package
    return None


def installed_packages(paths):
    rows = {}
    for package in sorted(set(paths)):
        result = subprocess.run(["dpkg-query", "-W", "-f=${Version}", package], text=True,
                                capture_output=True, check=False)
        notice = Path("/usr/share/doc") / package.split(":", 1)[0] / "copyright"
        rows[package] = {"kind": "dpkg", "provider": package,
                         "version": result.stdout or None,
                         "local_notice_sha256": digest(notice) if notice.is_file() else None}
    return rows


def wheel_sources():
    rows = {}
    for package in DEPENDENCIES:
        dist = distribution(package)
        notices = [dist.locate_file(f) for f in dist.files or ()
                   if f.name.lower().startswith(("license", "copying", "notice", "copyright"))
                   and any(part.endswith(".dist-info") for part in f.parts)]
        hashes = sorted({digest(f) for f in notices if f.is_file()})
        data = {"kind": "wheel", "provider": package, "version": dist.version,
                "local_notice_sha256": hashes[0] if hashes else None}
        for entry in dist.files or ():
            if LIB_NAME.search(entry.name):
                rows[dist.locate_file(entry).resolve()] = data
    return rows


def local_deb(path):
    package, version = [subprocess.check_output(["dpkg-deb", "-f", str(path), field],
                                                text=True).strip() for field in ("Package", "Version")]
    if not PACKAGE_NAME.fullmatch(package):
        raise ValueError("invalid package name")
    files, notice = set(), None
    with subprocess.Popen(["dpkg-deb", "--fsys-tarfile", str(path)], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            for entry in archive:
                if not entry.isfile():
                    continue
                name = Path(entry.name).name
                if LIB_NAME.search(name):
                    files.add(hashlib.file_digest(archive.extractfile(entry), "sha256").hexdigest())
                elif name == "copyright" and entry.name.endswith(f"/share/doc/{package}/copyright"):
                    notice = hashlib.file_digest(archive.extractfile(entry), "sha256").hexdigest()
        if proc.wait():
            raise ValueError("could not read local Debian package")
    return files, {"kind": "local-deb", "provider": package, "version": version,
                   "local_notice_sha256": notice}


def inventory(candidate, packages=()):
    info = bundle_info(candidate / "bundle", "Linux")
    internal = candidate / "bundle" / "Pampi" / "_internal"
    toc = ast.literal_eval((candidate / "build/Pampi/COLLECT-00.toc").read_text(encoding="utf-8"))
    origins = {name: Path(source) for name, source, kind in toc[0] if kind in ("BINARY", "EXTENSION")}
    wheels = wheel_sources()
    debs = [local_deb(path) for path in packages]
    pending, rows = [], []
    for path in elf_libraries(internal):
        relative = path.relative_to(internal).as_posix()
        name, signature = relative, digest(path)
        row = {"file": name, "sha256": signature, "origin": None}
        source = origins.get(relative)
        if source and source.is_file() and digest(source) == signature:
            if origin := wheels.get(source.resolve()):
                row["origin"] = origin
            elif source.resolve().is_relative_to("/usr/lib") or source.is_relative_to("/lib"):
                if owner := installed_owner(source):
                    pending.append((row, owner))
        matches = [meta for hashes, meta in debs if signature in hashes]
        if row["origin"] is None and len(matches) == 1:
            row["origin"] = matches[0]
        rows.append(row)
    installed = installed_packages(owner for _, owner in pending)
    for row, owner in pending:
        row["origin"] = installed[owner]
    counts = Counter(("unknown" if row["origin"] is None else row["origin"]["kind"]) for row in rows)
    return {"schema": 1, "commit": info["commit"], "system": info["system"],
            "counts_by_origin": dict(counts), "included_notices": info["included_notices"],
            "coverage": "ELF files only; local notice availability is not archive inclusion or legal review",
            "libraries": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--deb", type=Path, action="append", default=[],
                        help="optional local Debian archive to match by exact file bytes")
    args = parser.parse_args()
    print(json.dumps(inventory(args.candidate, args.deb), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

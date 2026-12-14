"""Portable provenance and discovered upstream notices for test bundles."""
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tomllib


APP = {"Linux": "Pampi/_internal/pampi-build", "Windows": "Pampi/_internal/pampi-build",
       "Darwin": "Pampi.app/Contents/Resources/pampi-build"}
DEPENDENCIES = ("PySide6-Essentials", "shiboken6", "PyInstaller")
NOTICE_NAMES = ("license", "copying", "notice", "copyright")


def _version(package):
    return distribution(package).version


def _declared_license(package):
    metadata = distribution(package).metadata
    expression = metadata.get("License-Expression")
    label = expression or metadata.get("License")
    # Keep short wheel declarations only. Detailed notices are actual files,
    # not a guessed SPDX expression based on a trove classifier.
    if not isinstance(label, str):
        return None
    label = " ".join(label.split())
    if not label or len(label) > 400 or label.lower() == "unknown":
        return None
    return {"field": "License-Expression" if expression else "License", "value": label}


def _notice_from_distribution(package, destination):
    dist = distribution(package)
    paths = []
    for entry in dist.files or ():
        if not (entry.name.lower().startswith(NOTICE_NAMES)
                and any(part.endswith(".dist-info") for part in entry.parts)):
            continue
        source = dist.locate_file(entry)
        if source.is_file():
            target = destination / (package + "-" + entry.name)
            if not target.exists():
                shutil.copyfile(source, target)
                paths.append(target.name)
    return sorted(paths)


def _qt_reference_files(root, destination, dependencies):
    """Keep tag-pinned reference texts separate from notices found in wheels."""
    source = root / "packaging" / "qt_notices"
    record = json.loads((source / "SOURCES.json").read_text(encoding="utf-8"))
    if any(dependencies.get(name) != record["version"]
           for name in ("PySide6-Essentials", "shiboken6")):
        raise ValueError("update the pinned Qt license references for the new dependency version")
    references = destination / "qt-license-reference"
    references.mkdir()
    for name, entry in record["files"].items():
        if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
            raise ValueError("invalid Qt reference filename")
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Qt reference digest mismatch: {name}")
        (references / name).write_bytes(data)
    return record


def check_qt_references(record, read_bytes):
    if (not isinstance(record, dict) or not re.fullmatch(r"\d+\.\d+\.\d+", record.get("version", ""))
            or not isinstance(record.get("files"), dict) or not record["files"]):
        raise ValueError("invalid Qt reference inventory")
    for name, entry in record["files"].items():
        if (not re.fullmatch(r"[A-Za-z0-9._-]+", name) or not isinstance(entry, dict)
                or not re.fullmatch(r"[a-f0-9]{64}", entry.get("sha256", ""))
                or not entry.get("source", "").startswith("https://github.com/")):
            raise ValueError("invalid Qt reference entry")
        try:
            contents = read_bytes(name)
        except (FileNotFoundError, KeyError) as error:
            raise ValueError(f"missing Qt reference: {name}") from error
        if hashlib.sha256(contents).hexdigest() != entry["sha256"]:
            raise ValueError(f"Qt reference digest mismatch: {name}")


def stage_info(root: Path, destination: Path, system: str) -> dict:
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if not re.fullmatch(r"[a-f0-9]{40,64}", commit):
        raise ValueError("could not identify source commit")
    clean = not subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()
    info = {"schema": 1, "project": "pampi-desktop-pet", "version": version,
            "commit": commit, "source_clean": clean, "tier": "test",
            "system": system, "architecture": platform.machine().lower(),
            "python": platform.python_version(),
            "dependencies": {package: _version(package) for package in DEPENDENCIES}}
    if system == "Linux":
        try:
            release = platform.freedesktop_os_release()
            info["distribution"] = {key.lower(): release[key] for key in ("ID", "VERSION_ID") if key in release}
        except OSError:
            pass
    notices = destination / "notices"
    notices.mkdir(parents=True)
    found = {package: _notice_from_distribution(package, notices) for package in DEPENDENCIES}
    cpython = Path(sys.base_prefix) / "LICENSE.txt"
    if not cpython.is_file() and system == "Linux":
        major, minor = sys.version_info[:2]
        cpython = Path(f"/usr/share/doc/libpython{major}.{minor}-stdlib/copyright")
    found["CPython"] = []
    if cpython.is_file():
        name = "CPython-" + cpython.name
        shutil.copyfile(cpython, notices / name)
        found["CPython"].append(name)
    info["included_notices"] = {k: v for k, v in found.items() if v}
    info["package_license_declarations"] = {package: _declared_license(package) for package in DEPENDENCIES}
    info["packages_without_included_notice"] = sorted(package for package, files in found.items() if not files)
    info["qt_license_references"] = _qt_reference_files(root, destination, info["dependencies"])
    info["notice_coverage"] = "discovered provider notices and pinned references only; not a redistribution approval"
    (destination / "BUILD_INFO.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n",
                                                encoding="utf-8")
    return info


def bundle_info(bundle: Path, system: str) -> dict:
    metadata = bundle / APP[system]
    data = json.loads((metadata / "BUILD_INFO.json").read_text(encoding="utf-8"))
    required = ("version", "architecture", "python")
    if (data.get("schema") != 1 or data.get("tier") != "test" or data.get("system") != system
            or data.get("project") != "pampi-desktop-pet"
            or not re.fullmatch(r"[a-f0-9]{40,64}", data.get("commit", ""))
            or any(not isinstance(data.get(k), str) or not data[k] for k in required)
            or set(data.get("dependencies", {})) != set(DEPENDENCIES)):
        raise ValueError("invalid test bundle metadata")
    included = data["included_notices"]
    if "package_license_declarations" in data:
        declarations = data["package_license_declarations"]
        if not isinstance(declarations, dict) or set(declarations) != set(DEPENDENCIES):
            raise ValueError("invalid package license metadata")
        for entry in declarations.values():
            if entry is not None and (not isinstance(entry, dict) or set(entry) != {"field", "value"}
                                      or entry["field"] not in ("License-Expression", "License")
                                      or not isinstance(entry["value"], str)
                                      or not 1 <= len(entry["value"]) <= 400):
                raise ValueError("invalid package license declaration")
        expected_missing = sorted(({*DEPENDENCIES, "CPython"}) - set(included))
        if data.get("packages_without_included_notice") != expected_missing:
            raise ValueError("inconsistent notice inventory")
    for filenames in included.values():
        for name in filenames:
            if not re.fullmatch(r"[A-Za-z0-9._-]+", name) or not (metadata / "notices" / name).is_file():
                raise ValueError("missing or invalid included notice")
    if "qt_license_references" in data:
        check_qt_references(data["qt_license_references"],
                            lambda name: (metadata / "qt-license-reference" / name).read_bytes())
    return data

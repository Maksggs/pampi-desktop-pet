import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo


spec = importlib.util.spec_from_file_location(
    "audit_native_zip", Path(__file__).parents[1] / "packaging/audit_native_zip.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def fixture(path, system, *, include_notice=True):
    descriptor = module.INFO_PATHS[system]
    root = Path(descriptor).parent.as_posix()
    pe = bytearray(80)
    pe[:2], pe[60:64], pe[76:80] = b"MZ", (76).to_bytes(4, "little"), b"PE\0\0"
    native = bytes(pe) if system == "Windows" else bytes.fromhex("cffaedfe") + bytes(32)
    notice = "Provider-COPYING.txt"
    with ZipFile(path, "w") as archive:
        archive.writestr(descriptor, json.dumps({
            "system": system, "commit": "a" * 40, "included_notices": {"Provider": [notice]},
        }))
        if include_notice:
            archive.writestr(f"{root}/notices/{notice}", b"upstream")
        archive.writestr(f"{root}/native", native)
        archive.writestr(f"{root}/native_copy", native)
        archive.writestr(f"{root}/not_native.dll", b"MZ but not a PE file")
        link = ZipInfo(f"{root}/link")
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        archive.writestr(link, b"native")


class NativeArchiveAuditTests(unittest.TestCase):
    def test_native_payloads_have_hashes_and_symlink_not_counted(self):
        for system, expected in (("Windows", "PE"), ("Darwin", "Mach-O")):
            with self.subTest(system=system), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "build.zip"
                fixture(path, system)
                result = module.audit(path)
                self.assertEqual(result["native_counts_by_suffix"], {"(none)": 2})
                self.assertEqual(result["unique_native_payloads"], 1)
                self.assertEqual(result["verified_notice_files"], ["Provider-COPYING.txt"])
                self.assertEqual(result["symlinks_excluded"], 1)
                self.assertTrue(all(entry["format"] == expected and len(entry["sha256"]) == 64
                                    for entry in result["native_files"]))
                self.assertEqual(len(result["archive_sha256"]), 64)

    def test_missing_notice_is_not_claimed_as_included(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "build.zip"
            fixture(path, "Windows", include_notice=False)
            with self.assertRaisesRegex(ValueError, "notice files"):
                module.audit(path)

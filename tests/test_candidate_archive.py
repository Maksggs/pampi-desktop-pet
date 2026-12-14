import hashlib
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile


class CandidateArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scripts = Path(__file__).resolve().parents[1] / "packaging"
        with patch.object(sys, "path", [str(scripts), *sys.path]):
            cls.script = runpy.run_path(str(scripts / "archive_candidate.py"))

    def test_windows_zip_keeps_app_root_and_dlls(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            app = bundle / "Pampi"
            (app / "_internal").mkdir(parents=True)
            (app / "Pampi.exe").write_bytes(b"fixture")
            (app / "_internal" / "QtCore.dll").write_bytes(b"fixture-dll")
            archive = root / "windows.zip"
            scratch = root / "Unpacked Пампи"
            self.script["create_and_unpack"]("Windows", bundle, "Pampi", archive, scratch)
            with zipfile.ZipFile(archive) as zipped:
                self.assertEqual(set(zipped.namelist()), {"Pampi/Pampi.exe", "Pampi/_internal/QtCore.dll"})
            self.assertEqual((scratch / "Pampi/_internal/QtCore.dll").read_bytes(), b"fixture-dll")
            self.assertEqual(self.script["checksum"](archive),
                             hashlib.sha256(archive.read_bytes()).hexdigest())

    @unittest.skipIf(sys.platform == "win32", "POSIX permissions and symlinks")
    def test_linux_extraction_preserves_relative_links_and_executable_bit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            app = bundle / "Pampi"
            app.mkdir(parents=True)
            binary = app / "Pampi"
            binary.write_bytes(b"fixture")
            binary.chmod(0o755)
            (app / "link").symlink_to("Pampi")
            archive = root / "linux.tar.gz"
            scratch = root / "Unpacked Пампи"
            self.script["create_and_unpack"]("Linux", bundle, "Pampi", archive, scratch)
            unpacked = scratch / "Pampi"
            self.assertEqual((unpacked / "link").readlink(), Path("Pampi"))
            self.assertTrue((unpacked / "Pampi").stat().st_mode & 0o100)

    def test_metadata_survives_windows_fixture_archive_without_leaking_checkout_path(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = root / "bundle"
            app = bundle / "Pampi"
            checkout = Path(__file__).resolve().parents[1]
            scripts = checkout / "packaging"
            with patch.object(sys, "path", [str(scripts), *sys.path]):
                metadata = runpy.run_path(str(scripts / "build_metadata.py"))
            stage = app / "_internal/pampi-build"
            info = metadata["stage_info"](checkout, stage, "Windows")
            info_file = stage / "BUILD_INFO.json"
            self.assertNotIn(str(checkout), info_file.read_text(encoding="utf-8"))
            self.assertNotIn(str(root), info_file.read_text(encoding="utf-8"))
            self.assertEqual(info["tier"], "test")
            self.assertEqual(info["system"], "Windows")
            self.assertIn("PyInstaller", info["dependencies"])
            self.assertEqual(set(info["package_license_declarations"]), set(info["dependencies"]))
            for name in info["packages_without_included_notice"]:
                self.assertNotIn(name, info["included_notices"])
            (app / "Pampi.exe").write_bytes(b"fixture")
            scratch = root / "Unpacked Пампи"
            self.script["create_and_unpack"]("Windows", bundle, "Pampi", root / "windows.zip", scratch)
            self.assertEqual(metadata["bundle_info"](scratch, "Windows"), info)
            refs = info["qt_license_references"]["files"]
            self.assertEqual(len(refs), 4)
            self.assertTrue(all(entry["source"].startswith("https://github.com/") for entry in refs.values()))
            reference = scratch / "Pampi/_internal/pampi-build/qt-license-reference" / next(iter(refs))
            original = reference.read_bytes()
            reference.write_bytes(b"fixture alteration")
            with self.assertRaisesRegex(ValueError, "Qt reference digest mismatch"):
                metadata["bundle_info"](scratch, "Windows")
            reference.write_bytes(original)
            import json

            wrong = dict(info, packages_without_included_notice=["invented notice gap"])
            manifest = scratch / "Pampi/_internal/pampi-build/BUILD_INFO.json"
            manifest.write_text(json.dumps(wrong), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "notice inventory"):
                metadata["bundle_info"](scratch, "Windows")
            with self.assertRaises((ValueError, FileNotFoundError)):
                metadata["bundle_info"](scratch, "Darwin")
            (scratch / "Pampi/_internal/pampi-build/BUILD_INFO.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "metadata"):
                metadata["bundle_info"](scratch, "Windows")

    def test_linux_inventory_lists_unattributed_elf_without_private_path(self):
        checkout = Path(__file__).resolve().parents[1]
        with patch.object(sys, "path", [str(checkout / "packaging"), *sys.path]):
            audit = runpy.run_path(str(checkout / "packaging/audit_linux_bundle.py"))
            metadata = runpy.run_path(str(checkout / "packaging/build_metadata.py"))
        with TemporaryDirectory() as tmp:
            candidate = Path(tmp)
            private_origin = candidate / "private-source.so"
            private_origin.write_bytes(b"\x7fELF synthetic")
            libs = candidate / "bundle/Pampi/_internal"
            metadata["stage_info"](checkout, libs / "pampi-build", "Linux")
            (libs / "example.so.1").write_bytes(private_origin.read_bytes())
            (libs / "non-elf.so").write_text("not a binary", encoding="utf-8")
            obj = candidate / "build/Pampi/COLLECT-00.toc"
            obj.parent.mkdir(parents=True)
            obj.write_text(repr(([("example.so.1", str(private_origin), "BINARY")],)), encoding="utf-8")
            result = audit["inventory"](candidate)
        row, = result["libraries"]
        self.assertEqual(row["file"], "example.so.1")
        self.assertIsNone(row["origin"])
        self.assertEqual(result["counts_by_origin"], {"unknown": 1})
        self.assertNotIn(str(private_origin), repr(result))

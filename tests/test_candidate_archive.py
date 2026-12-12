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

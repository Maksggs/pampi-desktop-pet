import importlib.util
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "packaging" / "pack_chromium_workspace.py"
spec = importlib.util.spec_from_file_location("pampi_chromium_pack", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ChromiumPackTests(unittest.TestCase):
    def test_bundle_reproducible_ordinary_extension_and_executable_host_are_separate(self):
        data = module.package()
        self.assertEqual(data, module.package())
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as bundle:
            self.assertEqual({name for name in bundle.getnames() if name.startswith("extension/")},
                             {"extension/manifest.json", "extension/search.js", "extension/worker.js"})
            self.assertEqual(bundle.getmember("native-host/native_host.py").mode, 0o755)
            self.assertNotIn("host_permissions", json.load(bundle.extractfile("extension/manifest.json")))

    def test_refuses_a_request_for_broader_access(self):
        with tempfile.TemporaryDirectory() as working:
            source = Path(working) / "source"
            shutil.copytree(module.SOURCE, source)
            path = source / "manifest.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            data["host_permissions"] = ["<all_urls>"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "manifest access"):
                module.package(source)

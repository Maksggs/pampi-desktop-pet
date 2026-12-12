from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import tempfile
import unittest


def load(name):
    file = Path(__file__).resolve().parents[1] / "integrations" / "chromium" / f"{name}.py"
    spec = spec_from_file_location(name, file)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


host = load("native_host")
registration = load("host_manifest")


class BrowserBridgeTests(unittest.TestCase):
    def test_exact_native_manifest_scope(self):
        manifest = registration.manifest("a" * 32, host.__file__)
        self.assertEqual(manifest["allowed_origins"], ["chrome-extension://" + "a" * 32 + "/"])
        with self.assertRaises(ValueError):
            registration.manifest("*", host.__file__)

    def test_only_plain_known_signal_reaches_receiver(self):
        events = []
        messages = [b'{"event":"activity"}', b'{"event":"blur","url":"secret"}',
                    b'{"event":"activity","event":"blur"}', b'{"event":"blur"}']
        framed = b"".join(host.HEADER.pack(len(m)) + m for m in messages)
        writer = BytesIO()
        self.assertEqual(host.run(BytesIO(framed), writer, events.append), 0)
        self.assertEqual(events, ["activity", "blur"])
        self.assertEqual(writer.getvalue().count(b'{"ok":false}'), 2)
        self.assertEqual(host.run(BytesIO(host.HEADER.pack(65)), BytesIO(), events.append), 2)

    @unittest.skipUnless(hasattr(__import__("os"), "getuid"), "Linux bridge")
    def test_endpoint_requires_private_runtime(self):
        with tempfile.TemporaryDirectory() as path:
            self.assertEqual(host.endpoint({"XDG_RUNTIME_DIR": path}).name, "pampi-work-browser.sock")
            Path(path).chmod(0o755)
            with self.assertRaises(ValueError):
                host.endpoint({"XDG_RUNTIME_DIR": path})

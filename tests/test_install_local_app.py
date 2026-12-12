import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.install_local_app import BUNDLE_ID, install_app, require_stopped


def write_bundle(app: Path, version: str) -> None:
    contents = app / "Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(
        plistlib.dumps({"CFBundleIdentifier": BUNDLE_ID, "CFBundleShortVersionString": version})
    )


class LocalApplicationInstallTests(unittest.TestCase):
    def test_running_application_blocks_the_replacement(self):
        app = Path("/Applications/SlideFlow.app")
        executable = app / "Contents/MacOS/SlideFlow"
        with patch("scripts.install_local_app.subprocess.check_output", return_value=f"{executable}\n"):
            with self.assertRaisesRegex(RuntimeError, "thoát hẳn SlideFlow"):
                require_stopped(app)

    def test_verification_failure_restores_previous_application(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "Build.app"
            destination = root / "SlideFlow.app"
            write_bundle(source, "2.9.0")
            write_bundle(destination, "2.8.3")

            def verify(path):
                if path == destination:
                    raise OSError("Simulated installed bundle verification failure")

            with patch("scripts.install_local_app.verify_bundle", side_effect=verify):
                with self.assertRaisesRegex(OSError, "verification failure"):
                    install_app(source, destination)

            self.assertEqual(
                plistlib.loads((destination / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"],
                "2.8.3",
            )
            self.assertEqual(list(root.glob(".slideflow-install-*")), [])


if __name__ == "__main__":
    unittest.main()

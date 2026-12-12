import asyncio
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ecademy_download import download_ecademy_video, wait_for_transfer
from main import SlideFlowApp


URL = "https://hoitaimuihongnhi.ecademy.vn/trang-chu/hoi-thao/1333/tong-quan?code=private-fixture"


class EcademyDownloadTests(unittest.TestCase):
    def test_wait_cancels_an_in_progress_transfer(self):
        async def run():
            stopped = []
            cancel = threading.Event()

            async def transfer():
                cancel.set()
                try:
                    await asyncio.sleep(10)
                finally:
                    stopped.append(True)

            with self.assertRaises(InterruptedError):
                await wait_for_transfer(transfer(), cancel)
            self.assertEqual(stopped, [True])

        asyncio.run(run())

    @patch("ecademy_download.LocalVideoFile.open")
    def test_completed_video_is_published_and_staging_is_removed(self, probe):
        async def transfer(_url, conference, staging, _progress, _cancel):
            self.assertEqual(conference, "1333")
            file = staging / "recording.mp4"
            file.write_bytes(b"video fixture")
            return file, "../Bản ghi thử"

        with tempfile.TemporaryDirectory() as output:
            with patch("ecademy_download.download_recording", side_effect=transfer):
                result = download_ecademy_video(URL, output, Mock(), threading.Event())
            self.assertEqual(result.name, "Bản ghi thử.mp4")
            self.assertEqual(result.read_bytes(), b"video fixture")
            self.assertEqual(result.parent.parent, Path(output))
            self.assertEqual(list(Path(output).glob(".slideflow-download-*")), [])
            probe.assert_called_once()

    def test_invalid_video_is_not_left_in_the_output_directory(self):
        async def transfer(_url, _conference, staging, _progress, _cancel):
            file = staging / "recording.mp4"
            file.write_text("Not a playable video")
            return file, "Invalid"

        with tempfile.TemporaryDirectory() as output:
            with patch("ecademy_download.download_recording", side_effect=transfer):
                with self.assertRaises(RuntimeError):
                    download_ecademy_video(URL, output, Mock(), threading.Event())
            self.assertEqual(list(Path(output).iterdir()), [])

    def test_desktop_selects_download_for_local_processing(self):
        app = SimpleNamespace(
            set_running=Mock(), url_entry=Mock(), set_tone=Mock(), set_progress=Mock(),
            status_label=Mock(), status_detail=Mock(), slide_jobs=[],
        )
        path = Path("/tmp/Video test.mp4")
        SlideFlowApp.finish_ecademy_download(app, path)
        app.set_running.assert_called_once_with(False)
        app.url_entry.insert.assert_called_once_with(0, str(path))


if __name__ == "__main__":
    unittest.main()

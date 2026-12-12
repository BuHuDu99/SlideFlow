import tempfile
import threading
import unittest
import wave
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from playwright.sync_api import Error

from ecademy_extractor import EcademyPlayback, EcademySlideExtractor, ecademy_conference_id, open_ecademy_video
from main import SlideFlowApp


CONFERENCE = "https://hoitaimuihongnhi.ecademy.vn/trang-chu/hoi-thao/1333"
INVITATION = f"{CONFERENCE}/tong-quan?code=fixture-invite"


class EcademyTests(unittest.TestCase):
    def test_whisper_can_decode_a_local_audio_file(self):
        from faster_whisper.audio import decode_audio

        with tempfile.TemporaryDirectory() as directory:
            audio = str(Path(directory) / "sample.wav")
            with wave.open(audio, "wb") as output:
                output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                output.writeframes(b"\0\0" * 3200)
            self.assertEqual(decode_audio(audio, sampling_rate=16000).size, 6400)

    def test_accepts_only_https_conference_pages_from_supported_tenant(self):
        self.assertEqual(ecademy_conference_id(INVITATION), "1333")
        self.assertEqual(ecademy_conference_id(f"{CONFERENCE}/noi-dung/67"), "1333")
        for url in (
            CONFERENCE.replace("https://", "http://"),
            CONFERENCE.replace("ecademy.vn", "ecademy.vn.test"),
            CONFERENCE.replace("ecademy.vn", "ecademy.vn:8080"),
            CONFERENCE.replace("https://", "https://user:abc@"),
            CONFERENCE.replace("/1333", "/1333-test"),
            CONFERENCE.replace("/hoi-thao/", "/khoa-hoc/"),
            "https://[invalid",
        ):
            with self.subTest(url=url):
                self.assertIsNone(ecademy_conference_id(url))

    @patch("main.messagebox")
    def test_invitation_enters_single_video_queue(self, messagebox):
        url = INVITATION + "&list=unrelated-query-parameter"
        job = object()
        app = SimpleNamespace(
            update_installing=False,
            stopping_slide_queue=False,
            url_entry=Mock(get=Mock(return_value=url)),
            end_time_var=Mock(),
            end_time_entry=Mock(),
            normalize_time_field=Mock(),
            prepare_output_directory=Mock(return_value="/tmp"),
            make_slide_job=Mock(return_value=job),
            enqueue_slide_jobs=Mock(),
            start_playlist_lookup=Mock(),
            single_video_label=SlideFlowApp.single_video_label,
        )
        SlideFlowApp.start_extraction(app)
        app.make_slide_job.assert_called_once_with(url, "Video hội thảo Ecademy", "/tmp")
        app.enqueue_slide_jobs.assert_called_once_with([job])
        app.start_playlist_lookup.assert_not_called()
        messagebox.showerror.assert_not_called()

    @patch("playwright.sync_api.sync_playwright")
    def test_navigation_failure_closes_browser_and_omits_invitation(self, open_playwright):
        browser = open_playwright.return_value.__enter__.return_value.chromium.launch.return_value
        page = browser.new_page.return_value
        page.goto.side_effect = Error(f"Timeout while navigating to {INVITATION}")
        extractor = EcademySlideExtractor(INVITATION, "/tmp")

        with self.assertRaisesRegex(RuntimeError, "trình phát Ecademy") as raised:
            with open_ecademy_video(extractor):
                self.fail("Browser should not provide a playback when navigation fails")

        page.goto.assert_called_once_with(INVITATION, wait_until="domcontentloaded", timeout=20_000)
        browser.close.assert_called_once()
        self.assertNotIn("fixture-invite", str(raised.exception))

    def test_playback_is_bound_to_original_page_and_cancel_event(self):
        page = SimpleNamespace(url=INVITATION, is_closed=lambda: False)
        video = Mock()
        cancel_event = threading.Event()
        playback = EcademyPlayback(page, video, cancel_event)
        page.url = CONFERENCE + "/noi-dung/7"

        with self.assertRaisesRegex(RuntimeError, "đã thay đổi"):
            playback.state()
        video.evaluate.assert_not_called()

        cancel_event.set()
        with self.assertRaises(InterruptedError):
            playback.state()

    def test_optional_captions_failure_preserves_pdf(self):
        playback = Mock()
        playback.title.return_value = "Bản ghi thử nghiệm"
        playback.captions.side_effect = RuntimeError("Video đã đóng")
        with tempfile.TemporaryDirectory() as output:
            extractor = EcademySlideExtractor(INVITATION, output)
            with (
                patch("ecademy_extractor.open_ecademy_video", return_value=nullcontext(playback)),
                patch.object(extractor, "capture_slides", return_value=([Mock()], 6, 1)),
                patch.object(extractor, "create_pdf", side_effect=lambda _saved, path: path.write_bytes(b"%PDF")),
            ):
                result = extractor.extract()

            self.assertTrue(Path(result.pdf_path).is_file())
            self.assertIsNone(result.transcript_path)


if __name__ == "__main__":
    unittest.main()

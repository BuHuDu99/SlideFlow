import tempfile
import unittest
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import SlideFlowApp
from slide_queue import SequentialSlideQueue, SlideQueueJob
from transcript_extractor import YouTubeCaptionExtractor


URL = "https://www.youtube.com/watch?v=abcdefghijk"
NO_CAPTIONS = {"id": "abcdefghijk", "title": "Test", "subtitles": {}, "automatic_captions": {}}


class CaptionWorkflowTests(unittest.TestCase):
    def test_desktop_ecademy_captions_refer_to_existing_tab(self):
        app = SimpleNamespace(
            update_installing=False,
            url_entry=Mock(get=Mock(return_value="https://hoitaimuihongnhi.ecademy.vn/trang-chu/hoi-thao/1333/tong-quan")),
            prepare_output_directory=Mock(),
            show_progress_area=Mock(), set_progress=Mock(), set_tone=Mock(),
            status_label=Mock(), status_detail=Mock(),
        )
        with patch("main.EcademyTranscriptExtractor") as ecademy:
            SlideFlowApp.start_transcripts(app)
        ecademy.assert_not_called()
        app.prepare_output_directory.assert_not_called()
        app.status_label.configure.assert_called_once_with(text="Lấy phụ đề từ tab Ecademy đang mở")

    def test_caption_request_from_chrome_uses_youtube_source(self):
        app = SimpleNamespace(
            valid_url=SlideFlowApp.valid_url, stopping_slide_queue=False,
            worker_running=False, update_installing=False,
            show_window=Mock(), url_entry=Mock(),
        )
        app.start_transcripts = Mock(side_effect=lambda: setattr(app, "worker_running", True))
        result = SlideFlowApp.handle_extension_message(app, {"action": "captions", "url": URL})
        self.assertTrue(result["ok"])
        app.show_window.assert_called_once()
        app.url_entry.insert.assert_called_once_with(0, URL)
        app.start_transcripts.assert_called_once()

    @patch("transcript_extractor.fetch_caption_text", side_effect=AssertionError("Unexpected secondary request"))
    @patch("transcript_extractor.fetch_site_caption_text", side_effect=AssertionError("Unexpected external site"))
    def test_reports_absence_without_fallback_or_browser_authentication(self, site, extra):
        with tempfile.TemporaryDirectory() as output:
            extractor = YouTubeCaptionExtractor(URL, output)
            downloader = Mock()
            downloader.__enter__ = Mock(return_value=downloader)
            downloader.__exit__ = Mock(return_value=None)
            downloader.extract_info.return_value = NO_CAPTIONS
            with patch("online_extractor.yt_dlp.YoutubeDL", return_value=downloader) as create:
                result = extractor.extract()

            create.assert_called_once()
            self.assertTrue(create.call_args.args[0]["ignore_no_formats_error"])
            self.assertNotIn("cookiesfrombrowser", create.call_args.args[0])
            self.assertEqual((result.saved_count, result.missing_count, result.failed_count), (0, 1, 0))
            self.assertIn("YouTube chưa cung cấp phụ đề", Path(result.report_path).read_text())
            site.assert_not_called()
            extra.assert_not_called()

    def test_empty_caption_response_is_reported_as_failed_delivery(self):
        info = {**NO_CAPTIONS, "subtitles": {"vi": [{"ext": "vtt", "url": "https://test.invalid/subtitles"}]}}
        with tempfile.TemporaryDirectory() as output:
            extractor = YouTubeCaptionExtractor(URL, output)
            with (
                patch.object(extractor, "extract_youtube_info", return_value=info),
                patch.object(extractor, "read_caption_track", return_value=""),
            ):
                result = extractor.extract()
            self.assertEqual((result.saved_count, result.missing_count, result.failed_count), (0, 0, 1))
            self.assertIn("chưa trả dữ liệu", Path(result.report_path).read_text())

    def test_recognized_speech_is_not_reused_as_original_captions(self):
        with tempfile.TemporaryDirectory() as output:
            prior = Path(output) / "Previous scripts"
            prior.mkdir()
            draft = prior / "001 - Test - abcdefghijk.txt"
            original = "[Bản chép lời tự động]\nBản chép lời trước đó.\n"
            draft.write_text(original)
            (prior / "Kết quả lấy script.txt").write_text(f"Nguồn: {URL}\n")
            extractor = YouTubeCaptionExtractor(URL, output)
            info = {**NO_CAPTIONS, "subtitles": {"vi": [{"ext": "vtt", "url": "https://test.invalid/subtitles"}]}}
            with (
                patch.object(extractor, "extract_youtube_info", return_value=info),
                patch.object(extractor, "read_caption_track", return_value="Phụ đề YouTube"),
            ):
                result = extractor.extract()
            self.assertEqual((result.new_count, result.reused_count), (1, 0))
            self.assertEqual(draft.read_text(), original)
            self.assertEqual(Path(result.transcript_paths[0]).read_text().strip(), "Phụ đề YouTube")

    def test_opening_chrome_job_updates_the_composer_to_the_youtube_source(self):
        queue = SequentialSlideQueue()
        job = SlideQueueJob(URL, "Test", "/tmp", 7, 0.92, 1080, True, select_source=True)
        queue.add([job])
        app = SimpleNamespace(
            worker_running=False, stopping_slide_queue=False, slide_jobs=queue,
            cancel_event=Event(), status_label=Mock(), status_detail=Mock(),
            set_running=Mock(), set_progress=Mock(), set_tone=Mock(),
            url_entry=Mock(), refresh_slide_queue_card=Mock(),
            queue_progress=Mock(), run_extraction=Mock(),
        )
        with patch("main.threading.Thread"):
            SlideFlowApp.start_next_slide_job(app)
        app.url_entry.delete.assert_called_once_with(0, "end")
        app.url_entry.insert.assert_called_once_with(0, URL)


if __name__ == "__main__":
    unittest.main()

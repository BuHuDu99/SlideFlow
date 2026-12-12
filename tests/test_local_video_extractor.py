import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import av

from local_video_extractor import LocalVideoSlideExtractor, LocalVideoTranscriptExtractor, local_video_path
from main import SlideFlowApp
from online_extractor import OnlineSlideExtractor


class LocalVideoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.video = cls.root / "Hội thảo & bản ghi.mp4"
        captions = cls.root / "embedded.vtt"
        captions.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:03.000\nPhụ đề gốc.\n", encoding="utf-8")
        subprocess.run([
            OnlineSlideExtractor.ffmpeg_executable(), "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=12",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-i", str(captions), "-map", "0:v", "-map", "1:a", "-map", "2:s",
            "-t", "6", "-c:v", "libx264", "-c:a", "aac", "-c:s", "mov_text", str(cls.video),
        ], check=True, capture_output=True)

    def test_slide_scan_uses_file_and_requested_end_time(self):
        with tempfile.TemporaryDirectory() as output:
            extractor = LocalVideoSlideExtractor(str(self.video), output, interval=2, end_time=3)
            with patch.object(extractor, "extract_youtube_info", side_effect=AssertionError("Video is already local")):
                result = extractor.extract()

            self.assertEqual(result.mode, "local")
            self.assertEqual(result.duration, 3)
            self.assertEqual(result.sampled_count, 2)
            self.assertTrue(Path(result.pdf_path).read_bytes().startswith(b"%PDF"))
            self.assertEqual(Path(result.transcript_path).read_text(encoding="utf-8").strip(), "Phụ đề gốc.")
            self.assertTrue(self.video.is_file())

    def test_subtitle_action_prefers_matching_sidecar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            copy = root / "lesson.mp4"
            shutil.copyfile(self.video, copy)
            copy.with_suffix(".vi.srt").write_text(
                "1\n00:00:00,000 --> 00:00:02,000\nPhụ đề đi kèm.\n", encoding="utf-8",
            )
            result = LocalVideoTranscriptExtractor(str(copy), str(root / "output")).extract()
            self.assertEqual(result.saved_count, 1)
            self.assertEqual(Path(result.transcript_paths[0]).read_text(encoding="utf-8").strip(), "Phụ đề đi kèm.")

    def test_speech_action_passes_temporary_audio_to_recognizer(self):
        files = []

        def recognize(audio, info):
            files.append(audio)
            self.assertNotEqual(audio.parent, self.video.parent)
            with av.open(str(audio)) as stream:
                self.assertEqual(stream.streams.audio[0].sample_rate, 16000)
                self.assertFalse(stream.streams.video)
            self.assertAlmostEqual(info["duration"], 6)
            return "Bản chép thử nghiệm"

        recognizer = Mock(MAX_AUDIO_BYTES=16 * 1024 * 1024, method_label="Test", draft_label="Bản nháp")
        recognizer.transcribe_audio.side_effect = recognize
        with tempfile.TemporaryDirectory() as output:
            result = LocalVideoTranscriptExtractor(str(self.video), output, recognizer=recognizer).extract()
            self.assertIn("Bản chép thử nghiệm", Path(result.transcript_paths[0]).read_text(encoding="utf-8"))
        self.assertEqual(len(files), 1)
        self.assertFalse(files[0].exists())

    def test_local_paths_cannot_select_a_remote_media_url(self):
        self.assertIsNone(local_video_path("https://example.test/lesson.mp4"))
        self.assertIsNone(local_video_path("file:///tmp/lesson.mp4"))
        self.assertIsNone(local_video_path("/tmp/lesson.m3u8"))
        self.assertEqual(local_video_path(str(self.video)), self.video)

    def test_desktop_queues_local_file_as_single_video(self):
        path = self.root / "Bản ghi ?list=example.mp4"
        job = object()
        app = SimpleNamespace(
            update_installing=False,
            stopping_slide_queue=False,
            url_entry=Mock(get=Mock(return_value=str(path))),
            end_time_var=Mock(), end_time_entry=Mock(), normalize_time_field=Mock(),
            prepare_output_directory=Mock(return_value=str(self.root)),
            make_slide_job=Mock(return_value=job), enqueue_slide_jobs=Mock(),
            start_playlist_lookup=Mock(), single_video_label=SlideFlowApp.single_video_label,
        )
        SlideFlowApp.start_extraction(app)
        app.enqueue_slide_jobs.assert_called_once_with([job])
        app.start_playlist_lookup.assert_not_called()


if __name__ == "__main__":
    unittest.main()

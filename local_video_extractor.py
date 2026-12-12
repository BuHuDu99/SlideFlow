"""Read a downloaded recording directly from disk for slides and transcripts."""

from __future__ import annotations

import math
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from online_extractor import OnlineSlideExtractor
from transcript_extractor import (
    AudioTranscriptBatchExtractor, TranscriptBatchExtractor, TranscriptBatchResult, save_single_transcript,
)


VIDEO_FORMATS = {
    ".mp4": "mov", ".mov": "mov", ".m4v": "mov",
    ".mkv": "matroska", ".webm": "matroska", ".avi": "avi",
}
TEXT_SUBTITLE_CODECS = {"ass", "mov_text", "srt", "ssa", "subrip", "text", "webvtt"}


def local_video_path(value: str) -> Path | None:
    """Recognize a file source even if the file is removed while queued."""
    if not value or "://" in value or "\0" in value:
        return None
    path = Path(value)
    if path.suffix.lower() not in VIDEO_FORMATS:
        return None
    try:
        return path.expanduser().absolute()
    except (RuntimeError, OSError):
        return None


@dataclass(frozen=True)
class LocalVideoFile:
    path: Path
    demuxer: str
    duration: float
    video_stream: int
    has_audio: bool
    subtitle_stream: int | None

    @property
    def title(self) -> str:
        return OnlineSlideExtractor.safe_name(self.path.stem, "Video cục bộ")

    @property
    def input_arguments(self) -> list[str]:
        return ["-protocol_whitelist", "file", "-f", self.demuxer, "-i", str(self.path)]

    @classmethod
    def open(cls, source: str) -> LocalVideoFile:
        import av
        from av.stream import Disposition

        path = local_video_path(source)
        if path is None or not path.is_file():
            raise RuntimeError("Hãy chọn tệp video đã tải về máy.")
        demuxer = VIDEO_FORMATS[path.suffix.lower()]
        try:
            with av.open(str(path), format=demuxer, options={"protocol_whitelist": "file"}) as container:
                video = next(
                    (stream for stream in container.streams.video if not stream.disposition & Disposition.attached_pic),
                    None,
                )
                if video is None:
                    raise RuntimeError("Tệp đã chọn không chứa hình ảnh video.")
                if video.duration and video.time_base:
                    duration = float(video.duration * video.time_base)
                else:
                    duration = float((container.duration or 0) / av.time_base)
                if not math.isfinite(duration) or duration <= 0:
                    raise RuntimeError("Không xác định được thời lượng của tệp video.")

                subtitles = [
                    stream for stream in container.streams.subtitles
                    if stream.codec_context and stream.codec_context.name in TEXT_SUBTITLE_CODECS
                ]
                priority = {"vi": 0, "vie": 0, "en": 1, "eng": 1}
                subtitle = min(
                    subtitles,
                    key=lambda stream: priority.get(stream.metadata.get("language", "").lower().split("-")[0], 2),
                    default=None,
                )
                return cls(
                    path, demuxer, duration, video.index, bool(container.streams.audio),
                    subtitle.index if subtitle is not None else None,
                )
        except av.FFmpegError:
            raise RuntimeError("Không mở được tệp video. Hãy kiểm tra tệp đã tải xong và phát được.") from None


def convert_file(
    extractor: OnlineSlideExtractor, arguments: list[str], destination: Path, max_bytes: int,
) -> None:
    extractor.check_cancelled()
    command = [extractor.ffmpeg_executable(), "-hide_banner", "-nostdin", "-v", "error", *arguments, str(destination)]
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=errors,
    ) as worker:
        try:
            while True:
                extractor.check_cancelled()
                if destination.exists() and destination.stat().st_size > max_bytes:
                    raise RuntimeError("Dữ liệu tách từ tệp video vượt quá dung lượng hỗ trợ.")
                if worker.poll() is not None:
                    break
                extractor.cancel_event.wait(0.2)
        finally:
            if worker.poll() is None:
                worker.kill()
        if worker.returncode:
            errors.seek(0)
            detail = errors.read(350).decode("utf-8", errors="replace").strip()
            raise RuntimeError(detail or "Không chuyển đổi được nội dung trong tệp video.")


def read_local_captions(extractor: OnlineSlideExtractor, video: LocalVideoFile) -> str | None:
    sidecars = (
        video.path.with_suffix(suffix)
        for suffix in (".vi.vtt", ".vi.srt", ".vtt", ".srt")
    )
    subtitle_sources = [
        ["-protocol_whitelist", "file", "-f", {".srt": "srt", ".vtt": "webvtt"}[path.suffix], "-i", str(path)]
        for path in sidecars if path.is_file()
    ]
    if video.subtitle_stream is not None:
        subtitle_sources.append([*video.input_arguments, "-map", f"0:{video.subtitle_stream}"])
    if not subtitle_sources:
        return None

    with tempfile.TemporaryDirectory(prefix="slideflow-subtitles-") as temporary:
        captions = Path(temporary) / "captions.vtt"
        for arguments in subtitle_sources:
            captions.unlink(missing_ok=True)
            try:
                convert_file(extractor, [*arguments, "-f", "webvtt"], captions, 32 * 1024 * 1024)
            except RuntimeError:
                continue
            text = extractor.parse_transcript(captions.read_bytes(), "vtt")
            if text:
                return text
    return None


class LocalVideoSlideExtractor(OnlineSlideExtractor):
    scan_label = "Đang quét tệp video"
    read_error = "Không đọc được khung hình trong tệp video. Hãy kiểm tra tệp đã tải xong."
    incomplete_scan_hint = "Hãy kiểm tra tệp video đã tải đầy đủ rồi thử lại."
    result_mode = "local"

    def resolve_video(self) -> dict:
        self.progress("Đang đọc thông tin tệp video…", 0.03)
        self.local_video = LocalVideoFile.open(self.video_url)
        return {"title": self.local_video.title, "duration": self.local_video.duration, "url": str(self.local_video.path)}

    def fetch_frame(self, stream_url, headers, timestamp):
        return super().fetch_frame(
            stream_url, headers, timestamp,
            demuxer=self.local_video.demuxer, video_stream=self.local_video.video_stream,
        )

    def save_available_transcript(self, info: dict, folder: Path, title: str) -> str | None:
        if not self.save_transcript:
            return None
        text = read_local_captions(self, self.local_video)
        if not text:
            return None
        path = folder / f"{title} - transcript.txt"
        TranscriptBatchExtractor.save_text(path, text + "\n")
        return str(path)


class LocalVideoTranscriptExtractor(OnlineSlideExtractor):
    def __init__(self, *args, recognizer: AudioTranscriptBatchExtractor | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.recognizer = recognizer

    def extract(self) -> TranscriptBatchResult:
        self.check_cancelled()
        self.progress("Đang đọc thông tin tệp video…", 0.03)
        video = LocalVideoFile.open(self.video_url)
        if self.recognizer:
            text = self.transcribe_video(video)
            method = self.recognizer.method_label
            missing = "Không nhận dạng được tiếng nói từ tệp video."
        else:
            self.progress("Đang đọc phụ đề trong tệp…", 0.12)
            text = read_local_captions(self, video)
            method = "Phụ đề gốc từ tệp video hoặc tệp phụ đề đi kèm"
            missing = "Không tìm thấy phụ đề đọc được trong video hoặc tệp SRT/VTT đi kèm."
        self.check_cancelled()
        stamp = datetime.now().strftime("%Y-%m-%d %H.%M.%S.%f")
        result = save_single_transcript(
            self.output_root / f"{video.title} - {stamp}", video.title, text,
            source="Tệp video cục bộ", method_label=method, missing_reason=missing,
        )
        self.progress("Hoàn tất", 1.0)
        return result

    def transcribe_video(self, video: LocalVideoFile) -> str | None:
        assert self.recognizer is not None
        if not video.has_audio:
            raise RuntimeError("Tệp đã chọn không có âm thanh để chép lời.")
        self.recognizer.prepare_recognizer()
        self.progress("Đang tách âm thanh từ tệp video…", 0.23)
        with tempfile.TemporaryDirectory(prefix="slideflow-local-audio-") as temporary:
            audio = Path(temporary) / "audio.flac"
            convert_file(
                self, [*video.input_arguments, "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "flac"],
                audio, self.recognizer.MAX_AUDIO_BYTES,
            )
            self.check_cancelled()
            text = self.recognizer.transcribe_audio(audio, {"duration": video.duration})
        return f"[{self.recognizer.draft_label}]\n{text}" if text else None

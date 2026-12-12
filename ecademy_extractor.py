"""Process a recording the user opens in an authenticated Ecademy tab."""

from __future__ import annotations

import base64
import math
import re
import tempfile
import time
from contextlib import contextmanager, suppress
from datetime import datetime
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit

import cv2
import numpy as np

from online_extractor import ExtractionResult, OnlineSlideExtractor, SavedFrame
from transcript_extractor import (
    AudioTranscriptBatchExtractor, TranscriptBatchExtractor, TranscriptBatchResult, save_single_transcript,
)


ECADEMY_HOST = "hoitaimuihongnhi.ecademy.vn"
ECADEMY_WAIT_MESSAGE = "Đang chờ video Ecademy…"
ECADEMY_PLAY_INSTRUCTIONS = "Đăng nhập trong Chrome, mở bản ghi rồi bấm Phát."
PROTECTED_MEDIA = "Trình phát dùng DRM. SlideFlow chỉ xử lý video cho phép trích xuất."


def ecademy_conference_id(url: str) -> str | None:
    if any(ord(character) <= 32 or ord(character) == 127 for character in url):
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.netloc.lower() not in {ECADEMY_HOST, f"{ECADEMY_HOST}:443"}:
        return None
    match = re.fullmatch(r"/trang-chu/hoi-thao/([0-9]+)(?:/.*)?", parsed.path)
    return match[1] if match else None


VIDEO_STATE = """video => ({
    connected: video.isConnected,
    duration: Number.isFinite(video.duration) ? video.duration : null,
    time: video.currentTime,
    playing: !video.paused && !video.ended,
    ended: video.ended,
    ready: video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.videoWidth > 0,
    buffered: video.readyState >= HTMLMediaElement.HAVE_FUTURE_DATA,
    muted: video.muted,
    protected: Boolean(video.mediaKeys),
    failed: Boolean(video.error),
})"""


READ_CAPTIONS = """video => {
    const tracks = Array.from(video.textTracks).filter(track =>
        track.kind === 'captions' || track.kind === 'subtitles');
    const track = tracks.find(item => item.mode === 'showing')
        || tracks.find(item => /^vi(?:-|$)/i.test(item.language))
        || tracks.find(item => /^en(?:-|$)/i.test(item.language))
        || tracks[0];
    if (!track) return null;
    if (track.mode === 'disabled') track.mode = 'hidden';
    return Array.from(track.cues || [], cue => cue.getCueAsHTML().textContent);
}"""


RECORD_AUDIO = """async video => {
    const audio = new AudioContext({sinkId: {type: 'none'}});
    const destination = audio.createMediaStreamDestination();
    const meter = audio.createAnalyser();
    let resumeTimer;
    try {
        const source = audio.createMediaElementSource(video);
        source.connect(meter);
        meter.connect(destination);
        source.connect(audio.destination);
        video.muted = false;
        await Promise.race([audio.resume(), new Promise(resolve => {
            resumeTimer = setTimeout(resolve, 5000);
        })]);
    } catch {
        await audio.close();
        return null;
    } finally {
        clearTimeout(resumeTimer);
    }
    if (audio.state !== 'running') {
        await audio.close();
        return null;
    }

    const samples = new Float32Array(meter.fftSize);
    let hasSignal = false;
    const recorder = new MediaRecorder(destination.stream, {mimeType: 'audio/webm;codecs=opus'});
    const chunks = [];
    let pendingBytes = 0;
    let failed = false;
    const stopped = new Promise(resolve => recorder.addEventListener('stop', resolve, {once: true}));
    recorder.addEventListener('error', () => { failed = true; });
    recorder.addEventListener('dataavailable', ({data}) => {
        if (data.size && pendingBytes + data.size <= 4 * 1024 * 1024) {
            chunks.push(data);
            pendingBytes += data.size;
        } else if (data.size) {
            failed = true;
        }
    });
    const pause = () => { if (recorder.state === 'recording') recorder.pause(); };
    video.addEventListener('pause', pause);
    video.addEventListener('waiting', pause);
    video.addEventListener('playing', () => {
        if (recorder.state === 'paused') recorder.resume();
    });
    const drain = async () => {
        if (!hasSignal) {
            meter.getFloatTimeDomainData(samples);
            hasSignal = samples.some(sample => Math.abs(sample) > 0.00001);
        }
        const pending = chunks.splice(0);
        pendingBytes = 0;
        const data = await Promise.all(pending.map(blob => new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result.split(',')[1]);
            reader.onerror = reject;
            reader.readAsDataURL(blob);
        })));
        return {data, failed, hasSignal};
    };
    recorder.start(1500);
    return {
        drain,
        async finish() {
            if (recorder.state !== 'inactive') recorder.stop();
            let timeout;
            try {
                await Promise.race([stopped, new Promise((_, reject) => {
                    timeout = setTimeout(() => reject(new Error('MediaRecorder stop timed out')), 5000);
                })]);
            } finally {
                clearTimeout(timeout);
            }
            const capture = await drain();
            await audio.close();
            return capture;
        },
    };
}"""


class EcademyPlayback:
    def __init__(self, page, video, cancel_event: Event) -> None:
        self.page = page
        self.video = video
        self.cancel_event = cancel_event
        self.path = urlsplit(page.url).path
        self.conference_id = ecademy_conference_id(page.url)

    def check_scope(self) -> None:
        if self.cancel_event.is_set():
            raise InterruptedError("Đã dừng theo yêu cầu của người dùng.")
        if self.page.is_closed():
            raise RuntimeError("Cửa sổ Chrome của Ecademy đã đóng.")
        url = self.page.url
        if self.conference_id != ecademy_conference_id(url) or self.path != urlsplit(url).path:
            raise RuntimeError("Trang video Ecademy đã thay đổi. Hãy mở lại bản ghi cần xử lý.")

    def state(self) -> dict:
        self.check_scope()
        state = self.video.evaluate(VIDEO_STATE)
        if state["protected"]:
            raise RuntimeError(PROTECTED_MEDIA)
        if state["failed"] or not state["connected"] or not state["duration"]:
            raise RuntimeError("Bản ghi Ecademy đã ngừng phát hoặc không còn khả dụng.")
        return state

    def states(self, *, allow_muted_playback: bool = False):
        last_time = None
        last_advance = time.monotonic()
        while True:
            state = self.state()
            position = state["time"]
            if last_time is None or position > last_time:
                last_advance = time.monotonic()
            elif position < last_time - 0.5:
                raise RuntimeError("Vị trí phát đã lùi. Hãy bắt đầu lại từ mốc cần xử lý.")
            idle = time.monotonic() - last_advance
            if allow_muted_playback and idle >= 3 and state["playing"] and state["buffered"] and not state["muted"]:
                # A missing audio output device can stall buffered playback in Chrome.
                self.video.evaluate("video => { video.muted = true; }")
                allow_muted_playback = False
            if idle >= 300:
                raise RuntimeError("Video Ecademy đã tạm dừng hoặc không tải được trong 5 phút.")
            last_time = position
            yield state
            if state["ended"]:
                return
            self.cancel_event.wait(0.25)

    def title(self) -> str:
        title = self.video.get_attribute("title")
        frame = self.video.owner_frame()
        if not title and frame and frame.parent_frame:
            title = frame.frame_element().get_attribute("title")
        return OnlineSlideExtractor.safe_name(title or self.page.title(), "Video Ecademy")

    def captions(self) -> str:
        deadline = time.monotonic() + 8
        while True:
            self.state()
            cues = self.video.evaluate(READ_CAPTIONS)
            if cues is None:
                return ""
            if cues:
                lines: list[str] = []
                for cue in cues:
                    line = " ".join(cue.split())
                    if line and (not lines or lines[-1] != line):
                        lines.append(line)
                return "\n".join(lines)
            if time.monotonic() >= deadline:
                return ""
            self.cancel_event.wait(0.25)


def wait_for_video(page, conference_id: str, cancel_event: Event) -> EcademyPlayback:
    from playwright.sync_api import Error

    deadline = time.monotonic() + 20 * 60
    while time.monotonic() < deadline:
        if cancel_event.is_set():
            raise InterruptedError("Đã dừng theo yêu cầu của người dùng.")
        if page.is_closed():
            raise RuntimeError("Cửa sổ Chrome của Ecademy đã đóng.")
        if ecademy_conference_id(page.url) == conference_id:
            for frame in page.frames:
                try:
                    candidates = frame.locator("video:visible").element_handles()
                except Error:
                    # The website can replace a frame while navigating to the recording.
                    continue
                selected = None
                try:
                    for video in candidates:
                        try:
                            state = video.evaluate(VIDEO_STATE)
                        except Error:
                            continue
                        if not state["connected"] or not state["playing"]:
                            continue
                        if state["protected"]:
                            raise RuntimeError(PROTECTED_MEDIA)
                        if not state["ready"]:
                            continue
                        if not state["duration"]:
                            raise RuntimeError("Hãy mở một bản ghi có thời lượng xác định trên Ecademy.")
                        if ecademy_conference_id(page.url) == conference_id:
                            selected = video
                            return EcademyPlayback(page, selected, cancel_event)
                finally:
                    for video in candidates:
                        if video is not selected:
                            with suppress(Error):
                                video.dispose()
        cancel_event.wait(0.25)
    raise RuntimeError("Chưa phát hiện bản ghi. Hãy mở video trong cửa sổ Ecademy mà SlideFlow đã mở.")


@contextmanager
def open_ecademy_video(extractor: OnlineSlideExtractor):
    conference_id = ecademy_conference_id(extractor.video_url)
    if conference_id is None:
        raise ValueError("Hãy nhập liên kết HTTPS của hội thảo Ecademy.")
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        raise RuntimeError("Thiếu thành phần mở Chrome. Chạy setup.command để cài các gói của SlideFlow.") from None
    extractor.check_cancelled()
    extractor.progress("Đang mở Ecademy trong Chrome…", 0.02)
    try:
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(
                    channel="chrome", headless=False, chromium_sandbox=True, timeout=15_000,
                )
            except Error:
                extractor.check_cancelled()
                raise RuntimeError("Không mở được Google Chrome. Kiểm tra Chrome đã được cài trên máy Mac.") from None
            try:
                page = browser.new_page(no_viewport=True, accept_downloads=False)
                page.goto(extractor.video_url, wait_until="domcontentloaded", timeout=20_000)
                extractor.progress(ECADEMY_WAIT_MESSAGE, 0.04)
                yield wait_for_video(page, conference_id, extractor.cancel_event)
            finally:
                with suppress(Error):
                    browser.close()
    except Error:
        # Browser errors can include the invitation URL in their call logs.
        extractor.check_cancelled()
        raise RuntimeError("Mất kết nối với trình phát Ecademy. Hãy mở lại hội thảo và phát bản ghi.") from None


def output_folder(extractor: OnlineSlideExtractor, title: str) -> Path:
    stamp = datetime.now().strftime("%Y-%m-%d %H.%M.%S.%f")
    return extractor.output_root / f"{title} - {stamp}"


class EcademySlideExtractor(OnlineSlideExtractor):
    def extract(self) -> ExtractionResult:
        self.last_observed = None
        captions = ""
        with tempfile.TemporaryDirectory(prefix="slideflow-ecademy-") as temporary:
            with open_ecademy_video(self) as playback:
                title = playback.title()
                saved, duration, sampled = self.capture_slides(playback, Path(temporary))
                if self.save_transcript:
                    from playwright.sync_api import Error

                    with suppress(Error, RuntimeError):
                        captions = playback.captions()
            self.check_cancelled()
            self.progress("Đang tạo PDF…", 0.90)
            folder = output_folder(self, title)
            folder.mkdir(parents=True, exist_ok=False)
            pdf_path = folder / f"{title} - Slides.pdf"
            self.create_pdf(saved, pdf_path)
            transcript_path = None
            if captions:
                path = folder / f"{title} - transcript.txt"
                TranscriptBatchExtractor.save_text(path, captions + "\n")
                transcript_path = str(path)

        self.progress("Hoàn tất", 1.0)
        return ExtractionResult(
            title=title, duration=duration, slide_count=len(saved), sampled_count=sampled,
            output_dir=str(folder), pdf_path=str(pdf_path), transcript_path=transcript_path,
            mode="ecademy",
        )

    def capture_slides(self, playback: EcademyPlayback, temporary: Path) -> tuple[list[SavedFrame], float, int]:
        initial = playback.state()
        start = initial["time"]
        end = min(initial["duration"], self.end_time or initial["duration"])
        if end <= start:
            raise RuntimeError("Mốc kết thúc đã qua. Hãy mở bản ghi ở mốc sớm hơn.")

        next_sample = start
        sampled = 0
        saved: list[SavedFrame] = []
        for state in playback.states(allow_muted_playback=True):
            position = state["time"]
            if state["ended"] or position >= end:
                break
            if not state["ready"] or not state["playing"] or position < next_sample:
                continue
            jpeg = playback.video.screenshot(type="jpeg", quality=90, scale="css", timeout=5_000)
            playback.state()
            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                raise RuntimeError("Không đọc được ảnh từ trình phát Ecademy.")
            if frame.shape[0] > self.quality:
                width = round(frame.shape[1] * self.quality / frame.shape[0])
                frame = cv2.resize(frame, (max(1, width), self.quality), interpolation=cv2.INTER_AREA)
            self.select_frame(frame, position, temporary, saved)
            sampled += 1
            next_sample = position + self.interval
            fraction = (position - start) / (end - start)
            clock = self.timestamp_label(position).replace("-", ":")
            self.progress(f"Đang quét bản ghi Ecademy • {clock}", 0.06 + 0.78 * fraction)
        if not saved:
            raise RuntimeError("Không thu được khung hình. Hãy phát lại bản ghi Ecademy.")
        return saved, min(end, position) - start, sampled


class EcademyTranscriptExtractor(OnlineSlideExtractor):
    def __init__(self, *args, recognizer: AudioTranscriptBatchExtractor | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.recognizer = recognizer

    def record_audio(self, playback: EcademyPlayback, path: Path) -> float:
        initial = playback.state()
        recorder = playback.video.evaluate_handle(RECORD_AUDIO)
        if recorder.evaluate("capture => capture === null"):
            raise RuntimeError("Trình phát Ecademy không cung cấp âm thanh cho chức năng chép lời.")

        start = initial["time"]
        duration = initial["duration"] - start
        assert self.recognizer is not None
        self.progress("Đang thu âm thanh từ video Ecademy…", 0.08)
        last_second = -1
        has_signal = False
        with path.open("wb") as output:
            for state in playback.states():
                recorded = max(0.0, state["time"] - start)
                if state["ended"]:
                    chunk = recorder.evaluate("capture => capture.finish()")
                else:
                    chunk = recorder.evaluate("capture => capture.drain()")
                if chunk["failed"]:
                    raise RuntimeError("Chrome không thu được âm thanh từ bản ghi Ecademy.")
                has_signal = chunk["hasSignal"]
                for data in chunk["data"]:
                    output.write(base64.b64decode(data, validate=True))
                if output.tell() > self.recognizer.MAX_AUDIO_BYTES:
                    raise RuntimeError("Âm thanh vượt quá 500 MB.")
                second = int(recorded)
                if last_second != second:
                    last_second = second
                    clock = self.recognizer.clock_label(recorded)
                    ratio = min(1.0, recorded / duration) if duration > 0 else 0
                    self.progress(f"Đang thu âm thanh Ecademy • {clock}", 0.08 + 0.08 * ratio)
        if not has_signal or not path.stat().st_size:
            raise RuntimeError("Không thu được tín hiệu âm thanh từ bản ghi Ecademy.")
        return recorded

    def extract(self) -> TranscriptBatchResult:
        with tempfile.TemporaryDirectory(prefix="slideflow-ecademy-") as temporary:
            audio_path = Path(temporary) / "audio.webm"
            with open_ecademy_video(self) as playback:
                title = playback.title()
                if self.recognizer:
                    duration = self.record_audio(playback, audio_path)
                    text = None
                else:
                    text = playback.captions()

            method_label = "Phụ đề gốc từ trình phát Ecademy"
            missing_reason = "Trình phát Ecademy không có phụ đề có thể đọc."
            if self.recognizer:
                self.check_cancelled()
                self.recognizer.prepare_recognizer()
                text = self.recognizer.transcribe_audio(audio_path, {"duration": duration})
                method_label = self.recognizer.method_label
                missing_reason = "Không nhận dạng được tiếng nói từ bản ghi."
                if text:
                    text = f"[{self.recognizer.draft_label}]\n{text}"

        self.check_cancelled()
        result = save_single_transcript(
            output_folder(self, title), title, text,
            source="Ecademy", method_label=method_label, missing_reason=missing_reason,
        )
        self.progress("Hoàn tất", 1.0)
        return result

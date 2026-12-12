"""Save a recording the Ecademy session makes available as a video file."""

from __future__ import annotations

import asyncio
import base64
import tempfile
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from threading import Event

from ecademy_extractor import ecademy_conference_id
from local_video_extractor import LocalVideoFile, VIDEO_FORMATS
from online_extractor import OnlineSlideExtractor, ProgressCallback


DOWNLOAD_INSTRUCTIONS = "Đăng nhập, mở bản ghi rồi bấm Tải xuống trên Ecademy hoặc bấm Phát."
ATTACHMENT_ONLY = "Hãy dùng nút tải của Ecademy nếu bản ghi có cung cấp."
OPEN_FILE = """async video => {
    const types = {
        'video/mp4': '.mp4', 'video/x-m4v': '.m4v', 'video/webm': '.webm',
        'video/quicktime': '.mov', 'video/x-matroska': '.mkv',
        'video/x-msvideo': '.avi', 'video/avi': '.avi'
    };
    const controller = new AbortController();
    let timer;
    try {
        const url = new URL(video.currentSrc);
        if (!video.isConnected || video.mediaKeys || url.protocol !== 'https:' ||
            url.username || url.password || !Number.isFinite(video.duration) || video.duration <= 0) {
            return null;
        }
        timer = setTimeout(() => controller.abort(), 20000);
        const response = await fetch(url, {
            signal: controller.signal,
            credentials: video.crossOrigin === 'use-credentials' ? 'include' : 'same-origin'
        });
        clearTimeout(timer);
        const type = (response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase();
        const finalUrl = new URL(response.url);
        const suffix = Object.values(types).find(ext => finalUrl.pathname.toLowerCase().endsWith(ext));
        const extension = types[type] || (type === 'application/octet-stream' ? suffix : null);
        if (response.status !== 200 || response.headers.has('Content-Range') || finalUrl.protocol !== 'https:' ||
            !extension || !response.body || video.mediaKeys) {
            controller.abort();
            return null;
        }
        const reader = response.body.getReader();
        return {
            extension,
            size: Number(response.headers.get('Content-Length')) || 0,
            async next() {
                if (!video.isConnected || video.mediaKeys) throw new Error('Video changed');
                const {done, value} = await reader.read();
                if (done) return null;
                let bytes = '';
                for (let offset = 0; offset < value.length; offset += 16384) {
                    bytes += String.fromCharCode(...value.subarray(offset, offset + 16384));
                }
                return btoa(bytes);
            },
            close: () => controller.abort()
        };
    } catch {
        controller.abort();
        return null;
    } finally {
        clearTimeout(timer);
    }
}"""


async def wait_for_transfer(operation, cancelled: Event):
    """Keep Stop responsive while Chrome is waiting on the server."""
    task = asyncio.ensure_future(operation)
    try:
        while not task.done():
            if cancelled.is_set():
                raise InterruptedError("Đã dừng tải video.")
            await asyncio.wait({task}, timeout=0.25)
        if cancelled.is_set():
            raise InterruptedError("Đã dừng tải video.")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        elif not task.cancelled():
            task.exception()


async def save_direct_video(video, staging: Path, progress: ProgressCallback, cancelled: Event) -> Path | None:
    from playwright.async_api import Error

    handle = None
    try:
        handle = await wait_for_transfer(asyncio.wait_for(video.evaluate_handle(OPEN_FILE), 25), cancelled)
        metadata = await handle.evaluate("file => file && ({extension: file.extension, size: file.size})")
        if not metadata:
            return None
        extension = metadata["extension"]
        if extension not in VIDEO_FORMATS:
            return None
        partial = staging / ("recording" + extension)
        size = metadata["size"]
        received = 0
        progress("Đang tải tệp video…", 0.09)
        with partial.open("xb") as output:
            while True:
                chunk = await wait_for_transfer(asyncio.wait_for(handle.evaluate("file => file.next()"), 30), cancelled)
                if chunk is None:
                    break
                output.write(base64.b64decode(chunk, validate=True))
                previous = received
                received = output.tell()
                if received // (1024 * 1024) != previous // (1024 * 1024):
                    ratio = min(1, received / size) if size else 0
                    progress(f"Đang tải video • {received / (1024 * 1024):.0f} MB", 0.09 + 0.84 * ratio)
        if not received or (size and received != size):
            raise RuntimeError("Chrome chỉ nhận được một phần tệp video.")
        return partial
    except (Error, TimeoutError):
        return None
    finally:
        if handle is not None:
            with suppress(Error, TimeoutError):
                await asyncio.wait_for(handle.evaluate("file => file?.close()"), 2)
                await handle.dispose()


async def download_recording(
    url: str, conference_id: str, staging: Path, progress: ProgressCallback, cancelled: Event,
) -> tuple[Path, str]:
    from playwright.async_api import Error, async_playwright

    async with async_playwright() as playwright:
        browser = await wait_for_transfer(
            playwright.chromium.launch(
                channel="chrome", headless=False, chromium_sandbox=True,
                timeout=15_000, downloads_path=staging,
            ),
            cancelled,
        )
        try:
            context = await browser.new_context(no_viewport=True, accept_downloads=True)
            downloads = asyncio.Queue()

            page = await context.new_page()

            def watch_tab(tab):
                def on_download(download):
                    if ecademy_conference_id(page.url) == conference_id:
                        downloads.put_nowait(download)

                tab.on("download", on_download)

            watch_tab(page)
            context.on("page", watch_tab)
            await wait_for_transfer(page.goto(url, wait_until="domcontentloaded", timeout=20_000), cancelled)
            progress("Đang chờ bản ghi Ecademy…", 0.04)
            loop = asyncio.get_running_loop()
            deadline = loop.time() + 20 * 60
            attempted_direct = False
            ready_video = """video => !video.paused && !video.ended && video.readyState >= 1"""
            while loop.time() < deadline:
                if cancelled.is_set():
                    raise InterruptedError("Đã dừng tải video.")
                if not downloads.empty():
                    download = downloads.get_nowait()
                    name = Path(download.suggested_filename)
                    extension = name.suffix.lower()
                    if extension not in VIDEO_FORMATS:
                        await download.cancel()
                        progress("Hãy chọn bản tải có định dạng video.", 0.04)
                        continue
                    progress("Chrome đang tải bản ghi…", 0.08)
                    try:
                        path = await wait_for_transfer(download.path(), cancelled)
                    except InterruptedError:
                        with suppress(Error):
                            await download.cancel()
                        raise
                    return Path(path).rename(staging / ("attachment" + extension)), name.stem
                if page.is_closed():
                    raise RuntimeError("Cửa sổ Chrome của Ecademy đã đóng.")
                if not attempted_direct and ecademy_conference_id(page.url) == conference_id:
                    for frame in page.frames:
                        try:
                            videos = frame.locator("video:visible")
                            candidates = await videos.evaluate_all(f"videos => videos.findIndex({ready_video})")
                            if candidates < 0:
                                continue
                            video = videos.nth(candidates)
                            title = await video.get_attribute("title", timeout=1000) or await page.title()
                        except Error:
                            continue
                        if ecademy_conference_id(page.url) != conference_id:
                            break
                        attempted_direct = True
                        path = await save_direct_video(video, staging, progress, cancelled)
                        if path is not None:
                            return path, title
                        progress(ATTACHMENT_ONLY, 0.04)
                        break
                await asyncio.sleep(0.25)
            raise RuntimeError("Chưa tải được bản ghi. " + ATTACHMENT_ONLY)
        finally:
            with suppress(Error):
                await browser.close()


def download_ecademy_video(
    url: str, destination: str, progress: ProgressCallback, cancelled: Event,
) -> Path:
    conference_id = ecademy_conference_id(url)
    if conference_id is None:
        raise ValueError("Hãy nhập liên kết hội thảo Ecademy.")
    try:
        from playwright.async_api import Error
    except ImportError:
        raise RuntimeError("Thiếu thành phần mở Chrome. Chạy setup.command để cài các gói của SlideFlow.") from None

    root = Path(destination).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".slideflow-download-", dir=root) as temporary:
        try:
            progress("Đang mở Ecademy trong Chrome…", 0.02)
            path, title = asyncio.run(download_recording(url, conference_id, Path(temporary), progress, cancelled))
        except Error:
            if cancelled.is_set():
                raise InterruptedError("Đã dừng tải video.") from None
            raise RuntimeError("Chrome không hoàn tất tải bản ghi Ecademy. Hãy kiểm tra quyền tải và kết nối.") from None
        progress("Đang kiểm tra tệp video…", 0.96)
        LocalVideoFile.open(str(path))
        if cancelled.is_set():
            raise InterruptedError("Đã dừng tải video.")
        name = OnlineSlideExtractor.safe_name(title, "Bản ghi Ecademy")[:50]
        stamp = datetime.now().strftime("%Y-%m-%d %H.%M.%S.%f")
        folder = root / f"{name} - {stamp}"
        folder.mkdir()
        output = folder / f"{name}{path.suffix}"
        try:
            path.replace(output)
        except OSError:
            folder.rmdir()
            raise
    return output

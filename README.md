# SlideFlow

SlideFlow is an open-source macOS app that makes slide PDFs and transcripts from
YouTube lectures, supported Ecademy recordings, and video files. Processing is performed
locally whenever possible. Temporary video and audio files are removed after a
successful run, and Whisper models remain on the user's Mac.

> Giao diện và tài liệu sử dụng trong ứng dụng hiện bằng tiếng Việt.

## Features

- Extract slide changes directly from a YouTube stream without keeping the full video.
- Sample slides and transcribe downloaded recordings directly from disk.
- Process single videos or selected items from a playlist in a sequential queue.
- Default to 1080p and automatically use the highest available quality when 1080p is absent.
- Save existing YouTube captions or transcribe audio locally with Whisper or Qwen (Phụ đề Việt).
- Keep a local history of generated PDFs.
- Send the active YouTube video or playlist, or a YouTube player embedded on Ecademy, from Chrome.
- Package the app and extension together in one DMG.

## Install a release

Download `SlideFlow.dmg` from the [latest GitHub release](https://github.com/BuHuDu99/SlideFlow/releases/latest),
open it, and drag `SlideFlow.app` to **Applications**. The DMG also contains the
Chrome extension installer and Vietnamese installation instructions.

The downloadable build is ad-hoc signed for local use and is not Apple-notarized.
macOS may therefore require the verification step documented in
[`prepare_local_app.command`](prepare_local_app.command). The script verifies the
expected bundle before removing quarantine metadata; it does not disable Gatekeeper.

## Stop slide scanning early

**Kết thúc quét** defaults to `00:00:00`, meaning the full video. Enter
hours:minutes or hours:minutes:seconds: `02:10` means two hours and ten
minutes and automatically becomes `02:10:00` on leaving the field or pressing
Enter. For 90 minutes, enter `01:30` or `01:30:00`; for 45 minutes use `00:45`.
Blank fields also normalize to `00:00:00`. **Toàn bộ video** resets to zero.

Each playlist video has its own default-zero field. **Áp dụng mốc kết thúc
cho tất cả** is off by default; when enabled the shared field overrides the
individual fields for selected videos. Toggling it off preserves the individual
values. A zero shared field means scan all selected videos in full. Each queued
job retains its own limit. Limits beyond the actual duration are clamped.

The result reports the scanned duration. This setting applies to slide sampling,
not optional subtitle files or the separate transcription actions. CLI:
`--end-time 02:10` (hours:minutes) or `--end-time 02:10:00`.

## Xử lý bản ghi Ecademy

1. Cài Google Chrome. Dán liên kết hội thảo từ `hoitaimuihongnhi.ecademy.vn` vào
   SlideFlow, rồi chọn **Tạo slide** hoặc **Chép âm thanh**.
2. Nhập email và mật khẩu trên trang đăng nhập Ecademy trong cửa sổ Chrome do
   SlideFlow mở. Vào nội dung hội thảo, chọn bản ghi cần xử lý và bấm phát.
3. Giữ cửa sổ Chrome mở. Tạo slide và chép âm thanh theo tốc độ phát thực tế.
   **Kết thúc quét** là vị trí trên thanh phát mà tác vụ tạo slide sẽ dừng.
   **Chép âm thanh** dùng Whisper hoặc Qwen (Phụ đề Việt) khi trình phát cho phép
   thu âm thanh từ thẻ video. Chrome phát im lặng trong lúc thu âm thanh.

Mỗi tác vụ dùng một phiên Chrome tạm thời. SlideFlow đóng cửa sổ này khi kết thúc
hoặc khi bấm **Dừng**. Chức năng hỗ trợ bản ghi HTML5 có thời lượng xác định và
tôn trọng giới hạn trích xuất của trình phát.

Để **Lấy phụ đề**, mở bản ghi trong Chrome đang đăng nhập Ecademy. Nhấp phải
biểu tượng **SlideFlow — Gửi video** và chọn **Lấy phụ đề**. Với video nhúng
YouTube, SlideFlow làm việc từ liên kết YouTube và hiển thị kết quả trong ứng
dụng. Với phụ đề văn bản có sẵn trong trình phát Ecademy, tệp được lưu bằng Chrome.

## Xử lý video đã tải về máy

Dán liên kết hội thảo vào SlideFlow và bấm **Tải video**. Trong cửa sổ Chrome,
đăng nhập Ecademy rồi mở bản ghi bạn được phép lưu. Bấm **Tải xuống** nếu trang
có nút tải, hoặc bấm **Phát** để SlideFlow nhận tệp trực tiếp nếu trình phát có
cung cấp. Khi tải xong, video được lưu dưới thư mục kết quả và tự điền vào ô
nguồn. Với bản ghi chỉ hỗ trợ phát, dùng luồng Ecademy ở trên.

Nếu đã có sẵn video, bấm **Tệp video…** và chọn tệp MP4, MOV, M4V, MKV, WebM hoặc
AVI. Sau đó chọn **Tạo slide**, **Lấy phụ đề** hoặc **Chép âm thanh**. SlideFlow
đọc tệp từ ổ đĩa và chạy trong nền. Thời gian xử lý phụ thuộc độ phân giải, mốc
lấy mẫu và bộ nhận dạng đã chọn.

**Lấy phụ đề** đọc phụ đề văn bản trong video hoặc tệp `.srt` hay `.vtt` cùng tên
trong cùng thư mục. Ví dụ, `HoiThao.vi.srt` dùng được với `HoiThao.mp4`.
Whisper tải mô hình ở lần đầu nếu máy chưa có sẵn.

## Lấy phụ đề YouTube

Khi gửi video YouTube từ tiện ích Chrome, SlideFlow chọn liên kết của video
đang được xử lý. **Lấy phụ đề** đọc phụ đề có sẵn trực tiếp từ YouTube.
Nếu video chưa có phụ đề, SlideFlow báo trong kết quả. Dùng **Chép âm thanh**
để tạo bản chép lời từ video đó.

## Khi không đọc được đăng nhập Chrome

SlideFlow thử truy cập video công khai trước và chỉ đọc phiên đăng nhập của trình
duyệt đã chọn khi YouTube yêu cầu xác thực. Yêu cầu này có thể là xác nhận tuổi
hoặc kiểm tra đăng nhập/chống bot.

1. Mở video trong Chrome bằng cùng tài khoản macOS đang chạy SlideFlow, đăng nhập
   YouTube và hoàn tất yêu cầu xác nhận nếu có. Nếu dùng Safari hoặc Firefox,
   chọn đúng trình duyệt tại **Đăng nhập YouTube** trong SlideFlow.
2. Nếu lỗi báo không tìm thấy cookie, kiểm tra Chrome đã được mở và có hồ sơ
   đăng nhập. Lỗi này chưa đủ để kết luận macOS chặn quyền.
3. Nếu báo bị chặn quyền đọc, vào **Cài đặt hệ thống → Quyền riêng tư & Bảo mật →
   Quyền truy cập toàn bộ ổ đĩa (Full Disk Access)**, thêm và bật đúng bản
   `SlideFlow.app` đang chạy. Thoát hẳn rồi mở lại ứng dụng. Khi chạy từ mã nguồn,
   kiểm tra quyền của Terminal hoặc ứng dụng dùng để khởi chạy Python.
   Nếu công tắc đã bật nhưng vẫn lỗi, đặc biệt sau khi thay bản ứng dụng: thoát
   SlideFlow, chọn mục SlideFlow cũ và bấm **Xóa (-)**, rồi **Thêm (+)** đúng
   `/Applications/SlideFlow.app` hiện tại. Xác thực bằng Touch ID/mật khẩu nếu
   macOS yêu cầu và mở lại SlideFlow. Chỉ tắt/bật công tắc có thể chưa làm mới
   bản ghi quyền cho ứng dụng được ký ad-hoc.
4. Nếu macOS hỏi quyền lấy khóa **Chrome Safe Storage** trong Keychain, cho phép
   SlideFlow nếu bạn muốn dùng phiên đăng nhập đó.

Tiện ích Chrome chỉ gửi liên kết video, không chuyển phiên đăng nhập sang
SlideFlow. Cài tiện ích không tự cấp quyền đọc cookie.

## Updates in the app

Starting with 2.8.0, SlideFlow checks the latest stable GitHub release once at
launch. Click the version button at the bottom of the sidebar to check again.
When a newer version is available, click **Cập nhật**, then confirm. SlideFlow
shows a progress window with percentage and downloaded MB, then
downloads the DMG, checks its SHA-256 against GitHub's asset digest, verifies
the bundle identifier, version, arm64 binary and code signature, and restarts
after replacing the app. The window shows download, verification and
installation phases; it reports when the network stops supplying data. Cancel
while downloading/preparing to retain the current app and remove temporary
files. A pending network read may take up to 30 seconds to respond to cancellation.
Active extraction jobs must finish first.

The updater needs write access to the app's containing directory. Install in
`~/Applications` if `/Applications` requires an administrator. A failed download
leaves the current app intact; a failed replacement restores the old app.
Temporary downloads, mounted volumes and staging copies are removed after the
operation. User history, models and generated files stay outside the app bundle.

Devices running 2.7.3 must install 2.8.0 manually once. That older application
does not contain an updater and cannot acquire this feature remotely by itself.
This build supports Apple Silicon Macs only.

To publish a new update, change `APP_VERSION` in `app_version.py`, commit and
push the source, then run `./scripts/publish_release.command` with the packaging
environment installed. It builds `SlideFlow.dmg` in a temporary directory,
uploads it as a stable GitHub release, and removes the temporary files.
GitHub supplies the SHA-256 asset digest. Do not reuse a published version
number. Prereleases and drafts are not offered in the app.

## Run from source

Requirements:

- macOS 13 or later on Apple Silicon
- Python 3.12
- Internet access for YouTube and the first Whisper model download

```bash
git clone https://github.com/BuHuDu99/SlideFlow.git
cd SlideFlow
./setup.command
./run.command
```

`setup.command` creates `.venv` and installs the runtime dependencies. `run.command`
also invokes setup automatically when the environment does not exist.

To complete a playlist with missing scripts, paste the same playlist link and keep
the same output root. Choose **Qwen (Phụ đề Việt)** under **Phụ đề**, then click
**Chép âm thanh**. SlideFlow reuses saved scripts and sends temporary audio to the
installed Phụ đề Việt runtime for offline recognition. Install Phụ đề Việt and
FFmpeg first. When Phụ đề Việt is processing a recording, wait for it to finish
before starting Qwen in SlideFlow.

Whisper's model cache is stored outside the repository at:

```text
~/Library/Application Support/SlideFlow/Models
```

Generated PDFs, transcripts, model files, browser cookies, local history, `.venv`,
build output, and DMG files are not committed to this repository.

## Cài trực tiếp vào Applications

Thoát SlideFlow rồi chạy:

```bash
./setup.command --dev
./build_app.command
```

Bản đã ký được cài vào `/Applications/SlideFlow.app`. Khi cần dựng riêng một
gói ứng dụng đã ký, dùng `./build_app.command --app-only /đường/dẫn/thư_mục`.

## Test

```bash
./setup.command --dev
.venv/bin/python -m unittest discover -s tests -v
```

## Chrome extension

The extension sends a YouTube URL and video title to SlideFlow through Chrome
Native Messaging on the same Mac. On Ecademy it reads the visible YouTube
player addresses when clicked. The **Lấy phụ đề** context menu can also save
captions exposed by the current Ecademy player. See
[`chrome_extension/README.md`](chrome_extension/README.md) for installation details.

## Project layout

- `main.py` — desktop UI and queue/history orchestration
- `online_extractor.py` — online slide extraction
- `ecademy_extractor.py` — slide and transcript extraction from authorized Ecademy playback
- `ecademy_download.py` — authenticated Ecademy downloads for local processing
- `local_video_extractor.py` — slide and transcript extraction from downloaded video files
- `transcript_extractor.py` — captions and local Whisper transcription
- `subtitle_proxy.py` — bounded fallback handling for blocked caption requests
- `chrome_extension/` and `chrome_native_host.c` — local Chrome integration
- `SlideFlow.spec` and `build_app.command` — reproducible macOS packaging
- `tests/` — unit and integration tests

## Privacy and responsible use

Use SlideFlow only with content you are permitted to access and process. Browser
cookies are read only when YouTube requires authentication and are not exported to
project files. Public proxy fallbacks never receive browser cookies. Ecademy keeps
credentials and cookies in the temporary Chrome session. Exported Ecademy reports
identify the source by title and service name.

## Credits and license

SlideFlow is derived from the original
[YouTube Slide Extractor](https://github.com/nishant-Tiwari24/cracker) by Nishant
Tiwari and has been substantially redesigned and extended by BuHuDu.

Released under the [MIT License](LICENSE).

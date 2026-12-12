# SlideFlow — Chrome extension

Extension gửi video hoặc playlist YouTube đang mở vào SlideFlow qua Chrome Native
Messaging. Khi được bấm trên tab hội thảo Ecademy, extension đọc địa chỉ của
trình phát YouTube đang hiển thị và gửi liên kết YouTube chuẩn đến SlideFlow.
Chrome Native Messaging chuyển liên kết và tiêu đề trên cùng máy.

## Cài đặt

1. Đặt `SlideFlow.app` ở vị trí sử dụng lâu dài, thông thường là `/Applications`.
   Nếu di chuyển ứng dụng sau này, chạy lại bước 2.
2. Trong DMG, nhấp đúp **Cài tiện ích Chrome.command**. Khi chạy từ mã nguồn, dùng
   `install_host.command` và có thể truyền đường dẫn ứng dụng:

   ```bash
   ./chrome_extension/install_host.command "/Applications/SlideFlow.app"
   ```

   Trình cài sẽ xác minh bundle, gỡ metadata cách ly của đúng `SlideFlow.app`, rồi
   sao chép cầu nối sang `~/Library/Application Support/SlideFlow/ChromeBridge`.
   Cầu nối là executable macOS thuần được biên dịch từ C và không chứa Python.
   Chrome chỉ chạy bản cầu nối độc lập này, không chạy trực tiếp executable hoặc
   `Python.framework` nằm trong ứng dụng.

   Trình cài cũng chép các file extension vào
   `~/Library/Application Support/SlideFlow/ChromeExtension` để chúng không phụ
   thuộc vào DMG hoặc thư mục mã nguồn.
3. Mở `chrome://extensions`, bật **Developer mode**, chọn **Load unpacked**, rồi
   chọn thư mục `ChromeExtension` mà trình cài vừa mở trong Finder.
4. Ghim extension **SlideFlow — Gửi video** lên thanh công cụ.

## Sử dụng

- Trên trang video YouTube, bấm biểu tượng extension để thêm video ngay vào cuối
  hàng chờ SlideFlow.
- Trên trang playlist, bấm biểu tượng để gửi playlist sang SlideFlow và mở danh
  sách chọn video trong ứng dụng.
- Trên tab hội thảo tại `hoitaimuihongnhi.ecademy.vn`, mở và phát bản ghi YouTube,
  sau đó bấm **SlideFlow — Gửi video**. SlideFlow sẽ xử lý liên kết YouTube từ
  hàng chờ và giữ nguyên luồng xác thực YouTube hiện có. Khi có nhiều trình phát,
  chọn **Xem trên YouTube** trong video cần xử lý rồi bấm tiện ích ở tab YouTube.
- Để lấy phụ đề từ tab đã đăng nhập, nhấp phải **SlideFlow — Gửi video** và chọn
  **Lấy phụ đề**. Với trình phát YouTube, xem kết quả trong SlideFlow. Với trình
  phát Ecademy có phụ đề văn bản, xem tệp trong mục **Tải xuống** của Chrome.
- Dấu `✓` trên biểu tượng nghĩa là SlideFlow đã nhận; dấu `!` nghĩa là cầu nối chưa
  được cài hoặc ứng dụng cần được mở lại.
- Nếu trước đây đã cài phiên bản cầu nối nằm trong `SlideFlow.app`, chỉ cần chạy lại
  `install_host.command`; không cần tải lại hay khởi động lại Chrome.

Extension ID cố định: `lgebdjdlladiamggnnnebcjccadfbcfa`.

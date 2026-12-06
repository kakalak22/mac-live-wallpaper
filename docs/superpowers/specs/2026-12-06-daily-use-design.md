# LiveWallpaper: dùng hằng ngày (thư viện video + tự chạy)

Ngày: 2026-12-06 · Quy mô: thay đổi nhỏ

## Mục đích

Chủ app tự dùng trên MacBook có cắm màn hình ngoài. Mục tiêu: mở máy là có hình nền động, và đổi video nhanh từ menu. Video được tạo bằng Codex, sau này bằng workflow CrewAI, rồi gom vào một thư mục.

## Mục tiêu

- Đóng gói thành `LiveWallpaper.app`, chạy không cần terminal.
- Tự chạy khi đăng nhập, bật/tắt từ menu.
- Thư mục thư viện video: mặc định `~/Movies/LiveWallpaper`, đổi bằng "Chọn thư mục…". Menu liệt kê các video trong đó, video đang phát có dấu tích, bấm vào là đổi.
- Thêm hoặc xoá file trong thư mục thì menu tự cập nhật. File mới **chỉ hiện trong menu**, không tự trở thành hình nền.
- Cắm/rút màn hình ngoài: hình nền tự xuất hiện/biến mất. Sẽ test thật.

## Không làm

- Mỗi màn hình một video (đã xác nhận là không cần).
- Gắn trực tiếp với CrewAI. Hai bên chỉ dùng chung thư mục.
- Tự đổi video theo giờ, xem trước video, chuyển định dạng, màn hình khoá, phát hành cho người khác.

## Thất bại nếu

- Tốn CPU/pin rõ rệt hơn bản MVP (khoảng 2% CPU với video 4K).
- Mở một file đang ghi dở rồi hiện màn hình đen. File mới không tự phát nên tránh được việc này. Nếu người dùng bấm chọn một file hỏng, app giữ nguyên video đang phát.

## Ràng buộc

- Máy chỉ có Command Line Tools, không có Xcode.
- macOS 13 trở lên, chỉ dùng framework có sẵn, không thêm thư viện ngoài.

## Các cách đã cân nhắc

- **A. Giữ Swift Package, thêm script đóng gói. Đã chọn.** `build-app.sh` build bản release, tạo bundle với `Info.plist` (`LSUIElement`), ký ad-hoc, rồi copy vào `/Applications`. Không phải cài gì thêm, code vẫn gọn. Đổi lại, app chỉ chạy được trên máy này.
- **B. Project Xcode + SwiftUI `MenuBarExtra`.** Phải cài Xcode hơn 10 GB và viết lại phần menu. Chưa đáng khi chỉ tự dùng.
- **Electron/web.** Loại bỏ vì nặng và tốn pin.

## Cách làm đã chốt

- Tự chạy khi đăng nhập: `SMAppService.mainApp`. Nếu nó từ chối app ký ad-hoc thì dùng dự phòng là một LaunchAgent plist trong `~/Library/LaunchAgents`.
- Theo dõi thư mục: `DispatchSource` trên thư mục. Có sự kiện thì quét lại, danh sách sắp xếp theo tên. Chỉ nhận file video mà `UTType` khớp `.movie`.
- Bundle id `com.kakalak22.LiveWallpaper`. Cài đặt (thư mục, video đang phát, dừng khi chạy pin) lưu trong UserDefaults của bundle đó.

## Để người làm tự quyết

- Cách đóng gói chính xác của script và cấu trúc file trong `Sources/`.
- Chữ hiển thị trên menu (tiếng Việt) và thứ tự các mục.
- Video đang phát bị xoá khỏi thư mục: giữ phát tiếp hay dừng (đề xuất: phát tiếp cho tới lần đổi sau).

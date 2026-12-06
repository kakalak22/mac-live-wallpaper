# LiveWallpaper

Hình nền video động cho macOS, chạy trên thanh menu (không có icon Dock).

## Chạy

```bash
swift run -c release
```

Lần đầu app sẽ hỏi chọn video. Menu trên thanh menu (icon ▶︎):

- **Chọn video…** (⌘O): đổi video, app nhớ lựa chọn cho lần sau
- **Tạm dừng / Tiếp tục** (⌘P)
- **Dừng khi chạy pin**: mặc định bật
- **Thoát** (⌘Q)

## Cách hoạt động

- Mỗi màn hình có một cửa sổ không viền ở level `desktopWindow`: nằm dưới icon Finder, không nhận chuột, hiện ở mọi Space.
- Video phát bằng `AVPlayerLooper`, tắt tiếng, có giải mã phần cứng.
- Tự dừng khi: cửa sổ bị che hết, màn hình tắt, chạy pin (nếu bật tuỳ chọn).

## Chưa làm

Màn hình khoá, ảnh tĩnh cho Mission Control, hình nền web/shader, mỗi màn hình một video riêng, đóng gói `.app`, tự chạy khi đăng nhập.

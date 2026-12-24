# LiveWallpaper

Hình nền video động cho macOS, chạy trên thanh menu (không có icon Dock).

## Cài đặt

```bash
scripts/build-app.sh --install
```

Lệnh này build bản release, đóng gói `LiveWallpaper.app` (ký ad-hoc, chỉ chạy trên máy này), copy vào `/Applications` rồi mở app. Chỉ cần Command Line Tools, không cần Xcode.

## Thư viện video

App đọc video từ một thư mục, mặc định là `~/Movies/LiveWallpaper`.

**Cửa sổ Thư viện hình nền** hiện các video dưới dạng lưới ảnh xem trước. Bấm vào ảnh để đổi hình nền, video đang dùng có viền xanh. Mở cửa sổ bằng mục "Mở thư viện…" (⌘L) trên menu, hoặc mở lại app từ Spotlight/Launchpad. Cách thứ hai dùng được cả khi icon trên thanh menu bị tai thỏ che.

**Chọn nhanh** (⌃⌥W, dùng được khi đang ở app khác): gõ vài chữ trong tên (không cần dấu), dùng phím mũi tên rồi Enter để đổi hình nền. Esc hoặc bấm ra ngoài để đóng.

Menu trên thanh menu (icon ▶︎):

- **Chọn nhanh…** (⌃⌥W)
- **Mở thư viện…** (⌘L)
- **Danh sách video**: bấm tên video để đổi hình nền, video đang phát có dấu tích. Nếu file chưa phát được (đang ghi dở, bị hỏng), máy kêu bíp và giữ nguyên video cũ.
- **Mở thư mục** / **Chọn thư mục…**
- **Tạm dừng** / **Dừng khi chạy pin** (mặc định bật)
- **Mở khi đăng nhập**
- **Thoát**

File mới thêm vào thư mục **chỉ hiện trong menu**, không tự trở thành hình nền. Vì vậy workflow tạo video (Codex, CrewAI…) chỉ cần ghi file `.mp4` vào `~/Movies/LiveWallpaper`.

Tạo wallpaper mới bằng crewAI + Codex (cần [crewai-workflow](../crewai-workflow) cạnh repo này và `codex login`):

```bash
scripts/make-wallpaper.sh "misty cyberpunk harbor at dawn" cyber-harbor
```

Codex tạo ảnh, `scripts/render_wallpaper.py` render loop 4K 20s, reviewer duyệt; PASS thì file vào thư viện, không thì nằm lại trong `/private/tmp/livewallpaper-*`. Mất khoảng 10 phút một video. Riêng cảnh có `clouds` dài 3 phút để mây trôi chậm mà vẫn lặp khít: reviewer duyệt bản xem trước, script render sau khi PASS, tổng cộng khoảng 25 phút.

Hiệu ứng: `rain` (mưa; cảnh trong nhà dùng mask để mưa chỉ rơi ngoài cửa sổ), `snow` (tuyết), `water` (mặt nước gợn), `stars` (sao lấp lánh + sao băng, chỉ hiện ở vùng trời tối), `petals` (cánh hoa rơi từ cây đang nở hoa, cần mask tán hoa), `fireflies` (đom đóm lập loè trên cỏ/bụi cây cảnh đêm, cần mask), `clouds` (mảng trời mây kiểu anime vẽ riêng rồi cho trôi chậm sau cảnh; cảnh ban ngày hoặc hoàng hôn, trời thoáng). Mặc định Codex tự chọn theo ảnh; muốn chỉ định thì `EFFECTS=snow,stars scripts/make-wallpaper.sh "..." ten-file`.

Định dạng nên dùng: HEVC (H.265) hoặc H.264, độ phân giải bằng màn hình, 30 fps. Không dùng GIF.

## Cách hoạt động

- Mỗi màn hình có một cửa sổ không viền ở level `desktopWindow`: nằm dưới icon Finder, không nhận chuột, hiện ở mọi Space. Cắm hoặc rút màn hình ngoài thì các cửa sổ được tạo lại.
- Video phát bằng `AVPlayerLooper`, tắt tiếng, giải mã bằng phần cứng (khoảng 2% CPU với video 4K).
- Mỗi khi đổi video, app lưu một khung hình vào `~/Library/Application Support/LiveWallpaper/Stills/` và đặt làm **hình nền hệ thống**. Mission Control và màn hình khoá dùng hình nền này (chúng không hiện được cửa sổ video), nên sẽ thấy ảnh tĩnh của video thay vì hình nền cũ. macOS chỉ cho đặt hình nền của desktop (Space) đang hiện, nên các desktop khác được cập nhật khi bạn chuyển sang lần đầu.
- Tự dừng khi: cửa sổ bị che hết, màn hình tắt, chạy pin (nếu bật tuỳ chọn).

## Phát triển

```bash
swift run SelfCheck      # kiểm tra tự động (không có XCTest khi thiếu Xcode)
swift run LiveWallpaper  # chạy bản debug, không cần đóng gói
```

## Chưa làm

Video chuyển động trên màn hình khoá (macOS không có API, chỉ hiện ảnh tĩnh), hình nền web/shader, tự đổi video theo giờ, xem trước dạng video chuyển động, phát hành cho người khác.

# Hiệu ứng `surf`: sóng tràn lên bờ và bọt sóng

Ngày: 2026-12-07 · Quy mô: thay đổi nhỏ

> **Đã bỏ (2026-12-07).** Đã làm và thử trên 4 cảnh, nhưng chủ app thấy sóng tràn vẫn giả nên đã gỡ khỏi script. Gợn mặt nước (`water`) vẫn giữ nguyên. Code nằm trong lịch sử git (commit 3782975..5bd46d0) nếu cần xem lại.

## Mục đích

Những cảnh biển hiện có chỉ có mặt nước gợn nhẹ, nên vùng bờ đứng im và trông giả. Chủ app muốn sóng chân thật hơn, đúng ở chỗ nước gặp cát: sóng tràn lên, bọt trắng, cát ướt. Bản thử `spike-surf-pier` đã được duyệt và giờ được đưa vào script thật.

## Mục tiêu

- Thêm `surf` vào `--effects` của `scripts/render_wallpaper.py`. Mỗi vòng lặp 20 giây có 4 đợt sóng, mỗi đợt gồm:
  - sóng dâng nhanh rồi rút chậm;
  - mép bọt nhấp nhô kèm vệt bọt phía sau;
  - một lớp nước mỏng phủ trên cát;
  - vệt cát ướt khô dần sau khi sóng rút;
  - một đường sóng vỡ ngoài khơi trôi vào ngay trước khi sóng tràn.
- Đường bờ được tìm tự động từ mép dưới của `--water-mask`, bằng cách khớp một đường cong mà đa số cột đồng ý (RANSAC). Những đoạn nước kết thúc trên cầu tàu hoặc đá bị loại, nên các đoạn đó không có sóng.
- Video vẫn đúng chuẩn: 4K, 30 fps, 600 frame, lặp liền mạch (frame 600 trùng frame 0).
- `make-wallpaper.sh`:
  - chấp nhận `surf`;
  - Codex chỉ chọn `surf` khi trong ảnh thấy rõ bãi cát hoặc bờ gặp nước;
  - reviewer kiểm tra đường bờ đã nằm đúng chỗ chưa.

## Không làm

- Sóng ở mép đá hoặc vách đá, bọt quanh chân cầu tàu.
- Tách lớp bọt vẽ sẵn trong ảnh gốc ra khỏi bọt mới. Bọt mới chồng lên bọt cũ, và chấp nhận như vậy.
- Tham số chỉnh tay cho từng cảnh như số đợt sóng hay độ cao sóng.

## Thất bại nếu

- Bọt hoặc vệt ướt xuất hiện trên trời, nhà cửa, cầu tàu, hoặc giữa biển xa bờ.
- Video bị giật ở điểm nối vòng lặp.
- Mask sai mà vẫn ra video "trông được" nhưng bọt nằm sai chỗ, vì không ai nhìn thấy đường bờ để phát hiện.

## Ràng buộc

- Chỉ dùng numpy và Pillow (đã có sẵn), không thêm thư viện.
- `surf` bắt buộc đi kèm `--water-mask`. `surf` có thể dùng riêng hoặc cùng `water`.

## Các cách đã cân nhắc

- **A. Tự tìm đường bờ từ mask nước, thêm hiệu ứng `surf`. Đã chọn**, và đã thử bằng spike. Codex không phải vẽ thêm gì. Đổi lại, mask vẽ dè dặt thì bờ bị lệch ra ngoài, nên cần một lớp hiển thị để kiểm tra.
- **B. Codex vẽ thêm mask riêng cho vùng bờ.** Đặt chỗ chính xác hơn, nhưng Codex vẫn thường vẽ mask thô và vuông vức, và mỗi cảnh phải làm thêm một bước.
- **C. Chỉ làm sóng gợn mạnh hơn, không có bọt.** Dễ nhất, nhưng không giải quyết đúng chỗ chủ app thấy giả.

## Cách làm đã chốt

- Các thông số giữ như spike, tính theo chiều cao ảnh để chạy được ở cả 1080p lẫn 4K:
  - dải hiệu ứng từ 9% chiều cao phía trên bờ đến 7% phía dưới bờ;
  - sóng tràn lên tối đa khoảng 3,5% chiều cao, gần người xem thì lớn hơn;
  - mỗi đợt đến bờ lệch nhau một chút dọc theo bãi.
- Không tìm được bờ (quá ít cột khớp đường cong, ví dụ ảnh chỉ có biển khơi): script báo lỗi rõ ràng thay vì ra video không có sóng. Codex sẽ sửa mask hoặc bỏ `surf`.
- Chế độ `--preview` vẽ đường bờ tìm được bằng màu vàng lên `water-mask-overlay.jpg`. Reviewer duyệt khi đường vàng nằm đúng mép nước và cát.

## Để người làm tự quyết

- Chia code thành hàm (`shoreline`, `surf_field`, `apply_surf`) theo cách `water_field` và `apply_water` đang làm.
- Tối ưu tốc độ ở 4K. Spike chạy 1080p mất khoảng 2 phút 20 giây. Ở 4K, chỉ xử lý dải bờ chứ không xử lý cả khung hình.

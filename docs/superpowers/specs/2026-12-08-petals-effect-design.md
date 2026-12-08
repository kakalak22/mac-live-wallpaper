# Hiệu ứng `petals`: cánh hoa rơi từ cây đang nở hoa

Ngày: 2026-12-08 · Quy mô: thay đổi nhỏ

## Mục đích

Chủ app muốn cây cối trong wallpaper trông sống động. Đã thử lắc lá bằng cách kéo lệch điểm ảnh (liễu, ba bản thử), nhưng trông như nhiễu nên bỏ. Bản thử cánh hoa rơi trên `lantern-river-night` thì đã được duyệt, nay đưa vào script thật.

## Mục tiêu

- Thêm `petals` vào `--effects` của `scripts/render_wallpaper.py`. Cách làm giữ như bản thử:
  - khoảng 260 cánh hoa sinh ra trong vùng tán hoa;
  - cánh hoa bay chéo sang phải và chao qua lại;
  - mỗi cánh xoay và lật nghiêng, sáng tối theo mặt lật;
  - cánh ở gần to hơn, nhanh hơn, bay xa hơn;
  - hiện dần lúc rời cành, mờ dần lúc rơi xuống.
- Vùng sinh cánh hoa lấy từ `--petal-mask` (trắng = tán hoa). Đây là mask thứ ba, cùng kiểu với water và rain mask.
- Màu cánh hoa lấy từ chính các điểm ảnh sáng trong vùng mask, nên hoa đào hồng, hoa mơ trắng hay cảnh đêm đều tự khớp màu, không cố định màu hồng như bản thử.
- Video vẫn đúng chuẩn: 4K, 30 fps, 600 frame, lặp liền mạch.
- `--preview` ghi `work/petal-mask-overlay.jpg` (vùng tán tô hồng) để Codex và reviewer kiểm tra.
- `make-wallpaper.sh`:
  - chấp nhận `petals`;
  - Codex chỉ chọn `petals` khi trong ảnh thấy rõ cây đang nở hoa, và phải vẽ `petal-mask.png`;
  - reviewer kiểm tra vùng hồng trong overlay chỉ nằm trên tán hoa.
- Render lại `lantern-river-night` ở 4K với `water,petals` rồi thay vào thư viện. Bản cũ chuyển vào Thùng rác.

## Không làm

- Lắc lá, lắc cành (đã thử, bỏ).
- Cánh hoa đọng trên mặt nước hay trôi theo dòng.
- Tham số chỉnh tay như số cánh hoa hay hướng gió.

## Thất bại nếu

- Cánh hoa sinh ra từ đèn lồng, mái nhà hoặc cây xa tí hon.
- Video giật ở điểm nối vòng lặp.
- Cánh hoa sáng chói lạc tông trong cảnh đêm.

## Các cách đã cân nhắc

- **A. Codex vẽ `petal-mask.png`. Đã chọn.** Cùng quy trình với water và rain mask, dùng được cho mọi màu hoa, và có overlay để kiểm tra.
- **B. Tự dò màu hồng như bản thử.** Không cần mask, nhưng dễ nhầm với đèn lồng hay ánh hoàng hôn, và không chạy được với hoa trắng.

## Để người làm tự quyết

- Chia hàm theo cách `water_field`/`apply_water`: tính sẵn danh sách cánh hoa một lần, rồi vẽ từng frame.
- Kích thước tính theo chiều cao ảnh (bản thử 1080p dùng 2–6 px, nên ở 4K gấp đôi).

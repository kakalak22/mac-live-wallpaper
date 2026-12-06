# Tạo wallpaper bằng crewAI + Codex

## Mục đích

Gõ một lệnh với concept (ví dụ "cyberpunk góc phố mưa đêm") là có một video wallpaper mới trong menu app, không phải ngồi chat với Codex từng bước như lần làm tay ngày 2026-12-06.

## Mục tiêu / không làm

- Mục tiêu: một lệnh → Codex tạo ảnh → render loop 4K 20s → reviewer duyệt → file `.mp4` nằm trong `~/Movies/LiveWallpaper`.
- Không làm: sửa app Swift, hỗ trợ ảnh tĩnh, chạy theo lịch, tạo nhiều wallpaper một lần.
- Chống mục tiêu: video chưa qua review mà vẫn lọt vào thư viện; đè lên file đã có.

## Cách tiếp cận

- **A. Capture-only của crewai-workflow** (đã chọn): dùng lại worktree, gate, reviewer sẵn có. Đổi lại: mỗi lần chạy tạo một commit attestation trong repo này.
- B. Crew riêng gọi `codex exec`: gọn hơn nhưng không có review, thêm một bộ điều phối phải bảo trì. Bỏ.

Thêm theo yêu cầu: xong là tự chuyển vào `~/Movies/LiveWallpaper`.

## Thiết kế

1. `scripts/render_wallpaper.py`: copy nguyên script Codex viết ngày 2026-12-06 (ảnh tĩnh + mưa/sương/neon, 3840×2160, 30 fps, 600 frame, lặp liền).
2. `.crewai-workflow.toml`: gate `swift build`; `generated_paths = [".build/"]`.
3. `scripts/make-wallpaper.sh "<concept>" <tên>`:
   - Từ chối nếu `~/Movies/LiveWallpaper/<tên>.mp4` đã tồn tại.
   - Ghi file task capture-only vào `wallpaper-tasks/<tên>.md` (thư mục bị `.gitignore`, để repo vẫn "sạch" theo kiểm tra của workflow). Task yêu cầu: dùng image_gen tạo ảnh 16:9 theo concept, chạy `scripts/render_wallpaper.py` (kèm `--preview`), ghi PNG + MP4 + contact sheet + `manifest.json` vào thư mục capture.
   - Chạy `python -m crewai_workflow.cli --task … --implementer codex-cli --capture-output-directory /private/tmp/livewallpaper-<tên>-<timestamp>`.
   - Exit 0 (PASSED) → `mv` file mp4 vào `~/Movies/LiveWallpaper/<tên>.mp4`. Exit khác → giữ nguyên trong `/private/tmp`, in đường dẫn.
4. `.gitignore`: thêm `wallpaper-tasks/`. Commit hoặc ignore `Sources/SelfCheck/Fixtures/` (đang untracked, sẽ chặn mọi lần chạy).

## Đã kiểm chứng

- `codex exec` (workspace-write, approval never) tạo được ảnh qua image_gen bằng login ChatGPT.
- Workflow yêu cầu file task nằm trong repo và repo sạch kể cả file untracked.

## Để người làm tự quyết

Lời văn file task, cách kiểm tra exit code trong script shell, có thêm `--max-iterations 1` hay không (capture không được lặp lại nên remediation vô ích).

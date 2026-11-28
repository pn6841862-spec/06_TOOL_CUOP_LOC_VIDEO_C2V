# BETA TOOL — Tự Động Reup YouTube Sang TikTok

Phần mềm Desktop tự động giám sát kênh YouTube theo thời gian thực: ngay khi kênh mục tiêu vừa đăng tải video mới, tool sẽ tự động phát hiện, tải video gốc chất lượng cao về máy và tự động đăng thẳng lên **TikTok Creator** với đầy đủ tiêu đề và hashtag.

---

## 🚀 So sánh 2 Chế độ Quét YouTube (Có thể tùy chọn trong Tool)

Tool tích hợp sẵn cả **2 phương thức** để bạn linh hoạt sử dụng và kiểm tra:

| Tiêu chí | 🟢 Dùng YouTube RSS Feed (Khuyên dùng) | ⚡ Dùng YouTube Data API v3 |
| :--- | :--- | :--- |
| **Chi phí & Quota** | **100% Miễn phí**, không bao giờ bị giới hạn lượt quét. | Giới hạn 10.000 đơn vị quota/ngày (Tool dùng `playlistItems` chỉ tốn 1 đơn vị/lần). |
| **Cấu hình** | **Cực kỳ đơn giản**: Chỉ cần nhập `@handle`, link kênh hoặc Channel ID. Tool tự động nhận diện. | Cần tạo dự án trên Google Cloud Console, bật API và dán API Key vào tool. |
| **Tốc độ cập nhật** | Xuất hiện sau khi video công chiếu khoảng **1–5 phút**. | Gần như tức thì (1–2 phút). |
| **Dữ liệu trả về** | ID video, link, tiêu đề, mô tả và thumbnail chất lượng cao. | Toàn bộ thông tin chi tiết: thời lượng chính xác từng giây, thẻ tag, danh mục. |

---

## 🛠️ Hướng dẫn sử dụng nhanh

### 1. Khởi động công cụ
- Nhấp đúp vào file [run.bat](file:///c:/Users/vutru/OneDrive/Desktop/tool/cướp%20video/run.bat) để mở giao diện phần mềm.

### 2. Cấu hình kênh YouTube cần theo dõi
1. Tại ô **Kênh YouTube mục tiêu**, nhập:
   - Tên handle (ví dụ: `@MrBeast`, `@vtv24`)
   - Hoặc dán đường dẫn kênh (ví dụ: `https://www.youtube.com/@MrBeast`)
   - Hoặc dán trực tiếp Channel ID (`UC...`)
2. Bấm nút **🔍 Kiểm tra kênh** để tool tự động nhận diện và hiển thị tên kênh.
3. Chọn phương thức:
   - Chọn **🟢 YouTube RSS Feed** nếu muốn chạy miễn phí 24/7 không lo hết hạn ngạch.
   - Chọn **⚡ YouTube Data API v3** nếu bạn đã có sẵn API Key (nhập key tại tab *Cài đặt & API Key*).

### 3. Đăng nhập tài khoản TikTok (Lưu phiên 1 lần duy nhất)
1. Chuyển sang tab **📱 Cài đặt TikTok**.
2. Bấm nút **🔑 Mở trình duyệt đăng nhập TikTok (Lưu phiên)**.
3. Một cửa sổ trình duyệt Chrome sẽ hiện ra: Bạn đăng nhập tài khoản TikTok của mình (bằng mã QR, mật khẩu hoặc Google).
4. Khi đăng nhập thành công, tool sẽ ghi nhớ phiên vào thư mục an toàn `data/tiktok_profile/`. Các lần sau khi đăng video, tool sẽ tự động chạy ngầm mà không cần đăng nhập lại.
5. Chọn quyền riêng tư khi đăng:
   - **Riêng tư (Chỉ mình tôi)**: Khuyên dùng khi bạn mới chạy thử nghiệm để kiểm tra video trước khi công khai.
   - **Công khai (Public)**: Đăng trực tiếp cho mọi người xem ngay lập tức.
   - **Bạn bè (Friends)**.
6. Tùy chỉnh mẫu Caption / Hashtags (mặc định `{title}\n\n#fyp #viral #trending #shorts`).

### 4. Bắt đầu chạy tự động
1. Bấm nút **▶ Bắt đầu tự động** (nút màu xanh lá).
2. Hệ thống sẽ bắt đầu chu kỳ quét định kỳ (mặc định mỗi 2 phút).
3. Khi phát hiện video mới:
   - Tool tự động tải video gốc về thư mục `downloads/`.
   - Lọc theo chế độ bạn chọn (Chỉ Shorts <= 60s, Chỉ video dài, hoặc Cả hai).
   - Tự động điền tiêu đề, gắn hashtag và đăng lên kênh TikTok của bạn.
   - Cập nhật tiến trình vào bảng danh sách và lưu lịch sử chống tải trùng.

> **Mẹo:** Bạn có thể bấm **⚡ Quét thử ngay** bất cứ lúc nào để kiểm tra ngay lập tức mà không cần đợi đếm ngược.


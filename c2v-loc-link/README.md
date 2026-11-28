# BETA TOOL — Lọc Link Video & Tự Động Gom Link (Auto-Scroll)

Tiện ích mở rộng Chrome / Microsoft Edge (Manifest V3) & Web Tool: Tự động trích xuất, làm sạch tracking rác, loại bỏ link trùng, lọc danh sách video từ **TikTok**, **Instagram Reels**, **Facebook Watch/Reels** và **YouTube Shorts/Videos** với tính năng **Tự động cuộn trang (Smart Auto-Scroll)** để sao chép hàng loạt link video phục vụ tải tự động.

---

## 🚀 3 Chế độ sử dụng linh hoạt

### 1. 🔄 Tự động cuộn trang & gom link (Smart Auto-Scroll) — MỚI!
Dành cho việc thu thập hàng trăm video tự động mà không cần dùng tay lướt trang:
1. Mở tab **TikTok**, **Instagram Reels**, **Facebook Watch/Reels** hoặc **YouTube Shorts**.
2. Bấm icon **BETA TOOL** trên thanh công cụ duyệt trình.
3. Chọn tốc độ cuộn phù hợp trong ô chọn:
   - **Nhanh (1.5s)**: Tải trang nhanh, mạng ổn định.
   - **Chuẩn (2.3s)**: Tối ưu cho hầu hết trang feed (khuyên dùng).
   - **Chậm (3.5s)**: Dành cho máy yếu hoặc mạng load video chậm.
4. Bấm **▶ Tự động cuộn trang & gom link**:
   - Tool sẽ tự động cuộn trang và kích hoạt phím chuyển video (ArrowDown) mô phỏng hành vi người dùng đối với các trình phát video dọc (TikTok, Shorts, Reels).
   - Một **Huy hiệu nổi (Floating Widget)** hiển thị ở góc dưới bên phải màn hình web:
     - Hiển thị trực tiếp số lượng link video vừa gom được theo thời gian thực (Real-time count).
     - Nút **⏹ Dừng** nổi cho phép bấm dừng bất cứ lúc nào ngay trên trang web mà không cần mở lại popup tiện ích.
5. Khi đã gom đủ số lượng video mong muốn, bấm **⏹ Dừng** (trên trang web hoặc trong popup).
6. Mở tiện ích và bấm **📋 Copy danh sách** để dán sang công cụ tải video.

### 2. ⚡ Dán & Lọc thủ công (Paste & Filter)
1. Mở tiện ích (hoặc mở trực tiếp file `popup.html`).
2. Dán bất kỳ danh sách link hoặc đoạn văn bản thô (chứa link lộn xộn, dính mã tracking `?igsh=...`, `?fbclid=...`, `?si=...`, link rút gọn `vt.tiktok.com`, `youtu.be`, `fb.watch`...).
3. Bấm **⚡ Lọc & Làm sạch** (hoặc bấm **📥 Dán Clipboard**):
   - Tự động bóc tách tất cả link video hợp lệ.
   - Tự động xóa sạch mã tracking rác (`fbclid`, `igsh`, `si`, `utm_*`...).
   - Tự động loại bỏ link trùng lặp (Deduplication).
   - Phân loại theo thẻ: **Tất cả**, **TikTok**, **Instagram**, **Facebook**, **YouTube**.
4. Bấm **📋 Copy danh sách**.

### 3. 🌐 Quét thủ công từ Tab hiện tại
1. Khi đang lướt mạng xã hội thủ công, tiện ích ngầm thu thập các video bạn đã xem qua.
2. Bấm icon tiện ích → Bấm **🔄 Quét từ tab** để lấy ngay danh sách vào ô lọc.

---

## 🛠️ Cài đặt vào Chrome / Microsoft Edge (Load Unpacked)

1. Mở trình duyệt:
   - Chrome: Gõ `chrome://extensions` vào thanh địa chỉ.
   - Edge: Gõ `edge://extensions` vào thanh địa chỉ.
2. Bật công tắc **Developer mode** (Chế độ dành cho nhà phát triển) ở góc phải trên cùng.
3. Bấm nút **Load unpacked** (Tải tiện ích đã giải nén).
4. Chọn thư mục `c2v-loc-link` (thư mục chứa file `manifest.json`).
5. Ghim tiện ích lên thanh công cụ (biểu tượng mảnh ghép 🧩 → ghim **BETA TOOL — Lọc Link**) để sử dụng thuận tiện.

> **Mẹo:** Nếu bạn vừa cập nhật tiện ích hoặc code mới, chỉ cần vào `chrome://extensions` và bấm nút **Tải lại (🔄 Reload)** ở thẻ tiện ích BETA TOOL.

---

## 📋 Các định dạng link hỗ trợ chuẩn hóa

| Nền tảng | Dạng link hỗ trợ chuẩn hóa |
| :--- | :--- |
| **TikTok** | Video chuẩn `tiktok.com/@user/video/...`, link rút gọn `vt.tiktok.com/...`, `vm.tiktok.com/...`, album ảnh `photo/...` |
| **Instagram** | Reels `instagram.com/reel/...`, bài đăng `instagram.com/p/...`, video IGTV `instagram.com/tv/...` |
| **Facebook** | Reels `facebook.com/reel/...`, Watch `facebook.com/watch/?v=...`, `fb.watch/...`, video chia sẻ `/share/v/...` |
| **YouTube** | Shorts `youtube.com/shorts/...`, video chuẩn `youtube.com/watch?v=...`, link rút gọn `youtu.be/...` |

---

## 🔒 Quyền riêng tư & Bảo mật
- **100% Xử lý nội bộ (Client-Side Local Processing)**: Toàn bộ quá trình quét, cuộn và lọc link diễn ra trực tiếp trên trình duyệt của bạn.
- **Không gửi dữ liệu ra ngoài**: Không kết nối bất kỳ máy chủ bên thứ ba nào, không lưu trữ thông tin cá nhân.
- Giao diện tông sáng độ tương phản cao, dễ nhìn, hiển thị sắc nét trên mọi màn hình.

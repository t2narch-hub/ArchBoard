<div align="center">
  <img src="assets/app_icon.png" alt="ArchBoard Logo" width="88" height="88" />
  <h1>ArchBoard</h1>
  <p>
    <strong>Windows Portable Architectural Whiteboard &amp; Pin-Up App (<code>.exe</code>) with Serverless 2-Way Google Drive Sync</strong>
  </p>
  <p>
    <a href="#tiếng-việt">🇻🇳 Tiếng Việt</a> &nbsp;|&nbsp;
    <a href="#english">🇬🇧 English</a> &nbsp;|&nbsp;
    <a href="https://github.com/t2narch-hub/ArchBoard/releases/tag/latest">⬇️ Download Latest Windows EXE</a>
  </p>
</div>

---

<a id="tiếng-việt"></a>
## 🇻🇳 Tiếng Việt

**ArchBoard** là ứng dụng desktop Windows portable (`.exe`) lấy cảm hứng từ **Microsoft Whiteboard**, tối ưu riêng cho **phác thảo ý tưởng & pin-up bản vẽ kiến trúc / thiết kế**: làm việc mượt với ảnh tham khảo và bản vẽ PDF nhiều trang, hỗ trợ bút vẽ lực nhấn Wacom/Surface, khung trình bày **Frames**, xuất **Vector PDF** giữ nguyên nét bản vẽ gốc, và **đồng bộ 2 chiều với Google Drive** hoàn toàn không cần server trung gian.

### 1. Chạy nhanh (Windows Portable EXE)
- Tải file **`ArchBoard.exe`** mới nhất tại trang [**Releases (latest)**](https://github.com/t2narch-hub/ArchBoard/releases/tag/latest) và chạy trực tiếp.
- Chạy ngay ở chế độ **Local** không cần đăng nhập; khi cần đồng bộ đám mây, bấm **Kết nối Google Drive** trên tab Trang chủ.

### 2. Tính năng nổi bật

1. **Vẽ tay mượt kiểu Microsoft Whiteboard**:
   - **Bút bi (`P`)**, **Bút dạ quang Highlighter (`M`)**, **Bút chì cảm ứng lực (`B`)** hỗ trợ `QTabletEvent` (Wacom, Surface Pen, đầu tẩy bút stylus).
   - **Tẩy cả nét (`E`)** và **Tẩy từng phần (`Shift+E`)** cắt nét thông minh.
   - Giữ **`Shift`** khi vẽ để bắt góc thẳng `0° / 15° / 45° / 90°`, tích hợp **Thước thẳng xoay góc (`R`)** có lực hút nét bút vào cạnh thước.
2. **Dán ảnh & Chèn PDF bản vẽ (Pin-Up Engine)**:
   - Dán ảnh chụp màn hình trực tiếp bằng **`Ctrl+V`**, kéo-thả nhiều ảnh/PDF trực tiếp lên bảng.
   - **PDF Thumbnail Page Picker**: xem khổ giấy (`A1/A3/mm`), chọn nhiều trang bằng `Ctrl`/`Shift`, trải lên bảng theo hàng/lưới và tự động **Khóa nền (Lock)** để vẽ markup đè lên ngay.
   - **Progressive LOD Zoom**: phóng to 400%–800% vẫn tự động render lại sắc nét mà không ngốn RAM.
   - Hỗ trợ **Crop không phá hủy**, **Xoay 90°**, **Opacity**, **Bring to Front / Send to Back**.
3. **Ghi chú, Sơ đồ & Ký hiệu Kiến trúc**:
   - **Sticky Notes (`N`)**, **Text Box (`T`)**, **Hình khối (`U`/`O`/`L`)**, **Mũi tên Connector tự bám đối tượng (`A`)**, **Đám mây sửa đổi Revision Cloud (`C`)**, **Callout chỉ dẫn (`K`)**.
4. **Khung trình bày (Frames) & Đa Tab**:
   - Giao diện tối giản với **Floating Toolbar** + **Contextual Bar** khi chọn đối tượng + **Thanh Tab kiểu Chrome** (Tab Home + nhiều Board mở song song, copy-paste qua lại giữa các Board).
   - **Minimap & Frame Navigator**: nhảy nhanh đến từng khu vực/Frame (`16:9`, `A3`...).
5. **Đồng bộ Google Drive 2 chiều không cần server**:
   - Lưu mỗi Board thành **thư mục gói `.archboard/`**: `board.json` siêu nhẹ (<1 giây đồng bộ) + thư mục `assets/` chống trùng lặp theo mã **SHA-256** (ảnh & PDF nặng chỉ upload 1 lần duy nhất).
   - Duyệt trực tiếp **Thư mục ArchBoard mặc định**, **Drive của tôi**, **Được chia sẻ với tôi (Shared with Me)** và **Ghim thư mục dự án**.
   - **Offline-first + Auto-sync nền** (tự lưu local ngay, tự đẩy Drive sau 5 giây rảnh hoặc `Ctrl+S`), cảnh báo **Soft-lock**, và **Gộp thông minh 3 chiều theo đối tượng (3-Way Object Merge)** khi xảy ra xung đột.
6. **Xuất file linh hoạt (`Ctrl+E`)**:
   - **Vector PDF**: giữ nguyên chất lượng vector của bản vẽ PDF gốc (`show_pdf_page`) kết hợp nét bút/ký hiệu vector ở trên; hỗ trợ xuất **mỗi Frame = 1 trang PDF**.
   - **PNG độ phân giải cao (`1x–4x`)** và **Gói 1 file `.wboard` (ZIP)** để gửi offline.
   - 4 phạm vi xuất: **Toàn bộ bảng (All)**, **Vị trí khung nhìn hiện tại (Current Viewport)**, **Theo Frame**, và **Vùng chọn (Selection)**.

### 3. Cấu hình kết nối Google Drive OAuth2 (1 lần duy nhất)
1. Mở [Google Cloud Console](https://console.cloud.google.com/) → Tạo project mới → Bật **Google Drive API**.
2. Vào **APIs & Services → Credentials → Create Credentials → OAuth client ID → Desktop app**.
3. Tải file `client_secret.json` về.
4. Trong ArchBoard: mở **⚙ Cài đặt → Google Drive OAuth2 → Nhập file `client_secret.json`...** rồi bấm **Kết nối Google Drive**.
   - *Mẹo cho team*: đặt file `client_secret.json` cạnh `ArchBoard.exe` (hoặc ở thư mục gốc khi chạy `build_exe.bat`) để mọi thành viên bấm **Đăng nhập Google** 1 chạm.

---

<a id="english"></a>
## 🇬🇧 English

**ArchBoard** is a portable Windows desktop app (`.exe`) inspired by **Microsoft Whiteboard** and tailored for **architectural sketching, PDF drawing markup, and moodboard pin-ups**, with **serverless 2-way Google Drive sync**.

### Running from Source
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Running Tests
```bash
pytest -v
```

### Building Portable Windows `.exe`
Run `build_exe.bat` on Windows (if `client_secret.json` is present in the project root, it is optionally bundled for 1-click internal team sign-in).

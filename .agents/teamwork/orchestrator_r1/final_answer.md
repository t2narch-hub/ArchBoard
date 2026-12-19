Dưới đây là giải thích rõ ràng về **Releases**, **Packages** (kèm **Actions Artifacts**) gắn trực tiếp với ảnh chụp màn hình và trạng thái thực tế của repo **`t2narch-hub/ArchBoard`**, cùng hướng dẫn chi tiết cách tìm lại bản cũ trước bản mới nhất.

---

## 1. Releases, Packages (và Actions Artifacts) trên GitHub là gì?

### 1.1. Releases (Phát hành phiên bản cho người dùng cuối)
- **Là gì?** Nơi đóng gói và phát hành các phiên bản phần mềm hoàn chỉnh gắn với **Git tag** (ví dụ `v1.0.0`, `v1.1.0`, `latest`), kèm ghi chú thay đổi (*Release Notes*), file chạy biên dịch sẵn (`.exe`, `.dmg`, `.AppImage`, `.zip`…) và tự động đính kèm bản chụp mã nguồn (`Source code .zip / .tar.gz`).
- **Đặc điểm:**
  - Lưu **vĩnh viễn** (không tự động hết hạn), mỗi file đính kèm tối đa **2 GiB** (tối đa 1.000 file/release).
  - Với repo công khai (*Public*) như `ArchBoard`, **ai cũng tải trực tiếp được mà không cần đăng nhập GitHub**.
- **Gắn với ảnh chụp của bạn (`Releases 1 — ArchBoard Latest (Windows ...`, `yesterday`):**
  - Hiện mục **Releases** của `ArchBoard` chỉ có **đúng 1 bản** tên `ArchBoard Latest (Windows .exe)` (tag `latest`: `https://github.com/t2narch-hub/ArchBoard/releases/tag/latest`).
  - Lý do: Workflow `.github/workflows/build-windows-exe.yml` (dòng 94–108) đang gán cứng `$tag = "latest"` và dùng lệnh `gh release upload latest "ArchBoard.exe" --clobber` — tức là **mỗi lần push code mới lên `main`, GitHub Actions ghi đè trực tiếp file `ArchBoard.exe` vào đúng 1 bản `latest` đó** thay vì tạo thêm bản mới.
  - Vì lệnh ghi đè không đổi ngày tạo ban đầu (`published_at: 2026-12-18T07:14:11Z`), cột phải vẫn hiện chữ **`yesterday`**, dù file `ArchBoard.exe` bên trong thực tế đã được cập nhật từ commit mới nhất **`7e39c4b`** vào `2026-12-19T07:28:15Z`.
  - *(Lưu ý kỹ thuật nhỏ: Git tag `latest` trên GitHub hiện vẫn đang trỏ về commit đầu tiên `0c65b56`, nên nút `Source code (zip)` trên trang Release `latest` là mã nguồn cũ `0c65b56`, còn file `ArchBoard.exe` là bản build mới nhất từ `7e39c4b`.)*

### 1.2. Packages (GitHub Packages — Kho gói cho lập trình viên)
- **Là gì?** Kho lưu trữ gói thư viện / container image tích hợp sẵn trên GitHub dành cho lập trình viên và hệ thống CI/CD — hỗ trợ **npm**, **Docker / Container Registry (`ghcr.io`)**, **NuGet**, **Maven**, **Gradle**, **RubyGems**.
- **Cách dùng:** Cài đặt tự động qua công cụ quản lý gói như `npm install`, `docker pull`, `dotnet add package`… chứ không phải nơi để người dùng cuối tải file `.exe` chạy trực tiếp.
- **Gắn với ảnh chụp của bạn (`Packages — No packages published`):**
  - `ArchBoard` là ứng dụng desktop Windows đóng gói thành 1 file `ArchBoard.exe` độc lập cho người dùng cuối, không phải thư viện hay Docker image (và repo không cấu hình publish package nào). Vì vậy mục **Packages** trống là **hoàn toàn bình thường**.
  - *(Tránh nhầm lẫn: Mục **`Deployments 3 — github-pages`** ở ngay phía trên Packages trong ảnh là trang web tĩnh Homepage / Privacy Policy / Terms phục vụ Google OAuth từ thư mục `docs/`, không phải file `.exe`.)*

### 1.3. Actions Artifacts (Khái niệm thứ 3 — Nơi đang lưu các bản `.exe` cũ của `ArchBoard`)
- **Là gì?** File đầu ra tạm thời của **từng lần chạy GitHub Actions**. Trong `.github/workflows/build-windows-exe.yml` (dòng 87–92), mỗi lần build đều lưu riêng 1 artifact tên **`ArchBoard-Windows-EXE`** (chứa `ArchBoard.exe`).
- **Đặc điểm:**
  - Có **thời hạn lưu trữ**: mặc định của GitHub là 90 ngày, nhưng `ArchBoard` đang đặt **`retention-days: 30`** → mỗi bản build `.exe` được giữ **30 ngày** rồi tự động xóa.
  - Khi tải trên trình duyệt, GitHub nén thành file `.zip` (`ArchBoard-Windows-EXE.zip`), giải nén ra là có `ArchBoard.exe`; khi tải bằng GitHub CLI (`gh run download`) thì tự giải nén sẵn.
  - **Bắt buộc đăng nhập tài khoản GitHub** để tải (kể cả với repo công khai).

### Bảng so sánh nhanh

| Tiêu chí | **Releases** | **Packages** | **Actions Artifacts** |
|---|---|---|---|
| **Mục đích** | Phát hành bản cài / `.exe` cho người dùng cuối | Kho thư viện / Docker image cho lập trình viên | Lưu tạm kết quả build của từng lần chạy CI |
| **Định dạng** | `.exe`, `.dmg`, `.zip` + mã nguồn | npm, Docker (`ghcr.io`), NuGet, Maven, RubyGems… | File `.zip` chứa file build |
| **Thời hạn lưu** | **Vĩnh viễn** | Vĩnh viễn (trừ khi chủ repo xóa) | **Có hạn** (mặc định 90 ngày; `ArchBoard` đặt **30 ngày**) |
| **Cần đăng nhập để tải (repo public)?** | **Không** | Tùy registry (container public không cần; npm/NuGet cần token) | **Có** (bắt buộc đăng nhập GitHub) |
| **Trạng thái hiện tại ở `ArchBoard`** | 1 bản rolling `latest` (bị ghi đè mỗi lần build) | Trống (`0` package — bình thường) | Còn đủ **8 bản `.exe`** (hết hạn `17–18/01/2027` UTC) |

---

## 2. Để tìm lại một phiên bản cũ trước bản mới nhất thì tìm ở đâu?

### A. Trên GitHub nói chung (với đa số dự án khác)
1. **Mục `Releases` (`/releases`) và tab `Tags` (`/tags`):** Cách chuẩn và phổ biến nhất. Các dự án đánh phiên bản riêng (`v1.0.0`, `v1.1.0`, `v1.2.0`…) sẽ liệt kê đầy đủ từng bản cũ; chỉ cần bấm vào **Releases** ở cột phải → cuộn xuống bản cần tìm → mở **Assets** để tải.
2. **Mục `Packages`** *(nếu là thư viện hoặc Docker image)*: Bấm vào tên package → chọn **View and manage all versions** để chọn đúng số phiên bản cũ.
3. **Tab `Actions` → `Artifacts`:** Tải lại bản build của từng commit cụ thể trong thời hạn lưu trữ.
4. **Lịch sử `Commits` (`/commits/main`):** Luôn lưu vĩnh viễn toàn bộ mã nguồn của mọi phiên bản trước đó.

### B. Cụ thể trên repo `t2narch-hub/ArchBoard` ngay lúc này

Vì mục **Releases** của `ArchBoard` hiện chỉ giữ 1 bản `latest` bị ghi đè liên tục, bạn có **2 cách** để lấy lại bản cũ:

#### Cách 1 (Nhanh nhất — Tải sẵn file `ArchBoard.exe` cũ, không cần tự build): Qua **GitHub Actions → Artifacts**

> **Lưu ý quan trọng về bản ngay trước bản mới nhất:**
> Commit mới nhất hiện tại là **`7e39c4b`**. Hai commit liền trước đó là `81c0b1c` và `30c7f0b` đều có gắn `[skip ci]` vì chỉ thêm trang web tĩnh GitHub Pages (OAuth / Search Console), không đổi code app và không chạy build `.exe`.
> Vì vậy, **bản `ArchBoard.exe` ngay trước bản mới nhất** chính là commit **`a9d9b25`** (*Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization* — **Run `#7`**, ID `50276083969`).

**Tải trên trình duyệt (Web UI):**
1. Đảm bảo bạn **đã đăng nhập tài khoản GitHub** (nếu chưa đăng nhập sẽ không bấm tải Artifact được).
2. Mở trực tiếp trang bản cũ ngay trước bản mới nhất:
   `https://github.com/t2narch-hub/ArchBoard/actions/runs/50276083969`
   *(Hoặc xem toàn bộ danh sách các lần build tại: `https://github.com/t2narch-hub/ArchBoard/actions/workflows/build-windows-exe.yml`)*
3. Cuộn xuống mục **Artifacts** ở cuối trang → bấm **`ArchBoard-Windows-EXE`** (~148 MiB) để tải file `.zip` → giải nén ra để chạy `ArchBoard.exe`.

**Danh sách đầy đủ các bản `ArchBoard.exe` hiện còn tải được** *(tất cả đều đang còn hạn)*:

| Thứ tự | Commit | Mô tả thay đổi | Run & Link trực tiếp | Thời điểm build (UTC) | Hết hạn Artifact (UTC) |
|---|---|---|---|---|---|
| **Mới nhất** | `7e39c4b` | Fix dark QSplitter handle, quick Light/Dark toggle, clean up Drive Settings | [Run `#8` (`50459648710`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50459648710) | `2026-12-19 07:28` | `2027-01-18 07:27` |
| **Ngay trước mới nhất** | **`a9d9b25`** | **Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization** | **[Run `#7` (`50276083969`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50276083969)** | `2026-12-18 10:30` | `2027-01-17 10:30` |
| Cũ hơn | `2283e2d` | Default Drive saves to ArchBoard folder, Home delete board, Material tab close | [Run `#6` (`50269280078`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50269280078) | `2026-12-18 09:48` | `2027-01-17 09:48` |
| Cũ hơn | `33027c7` | Default Google Drive OAuth scope to `drive.file` | [Run `#5` (`50266596840`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50266596840) | `2026-12-18 09:32` | `2027-01-17 09:32` |
| Cũ hơn | `d547c12` | Material Design 3 UI, English default, Smart Align, Ctrl+Drag, double-click rename | [Run `#4` (`50264816834`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50264816834) *(chạy tay)* · [Run `#3` (`50262022212`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50262022212) *(push)* | `2026-12-18 09:21` / `09:04` | `2027-01-17 09:21` / `09:04` |
| Cũ hơn | `55d0f16` | Update ArchBoard logo (dark neon blueprint identity) | [Run `#2` (`50246835114`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50246835114) | `2026-12-18 07:19` | `2027-01-17 07:19` |
| Bản đầu tiên | `0c65b56` | Initial ArchBoard v1.0 — architectural whiteboard with 2-way Google Drive sync | [Run `#1` (`50246016474`)](https://github.com/t2narch-hub/ArchBoard/actions/runs/50246016474) | `2026-12-18 07:13` | `2027-01-17 07:13` |

**Hoặc tải nhanh bằng GitHub CLI (`gh`)** *(tự tải và tự giải nén ra `ArchBoard.exe`; lưu ý đúng chữ hoa/thường `ArchBoard-Windows-EXE`)*:
```bash
# Xem danh sách các lần build Windows EXE
gh run list -R t2narch-hub/ArchBoard --workflow build-windows-exe.yml

# Tải bản .exe ngay trước bản mới nhất (commit a9d9b25, Run ID 50276083969)
gh run download 50276083969 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./ArchBoard-a9d9b25
```

#### Cách 2 (Lưu vĩnh viễn — dùng được ngay cả sau 30 ngày khi Artifact đã hết hạn): Qua **Lịch sử Commits**
- **Trên trình duyệt:**
  1. Vào trang lịch sử commit: `https://github.com/t2narch-hub/ArchBoard/commits/main`
  2. Tìm commit cũ cần lấy (ví dụ `a9d9b25`) → bấm biểu tượng **`<>`** (*Browse the repository at this point in the history*) ở bên phải.
  3. Bấm nút xanh **Code** → **Download ZIP** để tải toàn bộ mã nguồn tại mốc đó.
  4. Chạy trực tiếp bằng `python main.py` hoặc tự đóng gói lại thành `dist\ArchBoard.exe` trên Windows bằng file `build_exe.bat` có sẵn trong repo.
- **Bằng Git trên máy:**
  ```bash
  git checkout a9d9b25
  # Chạy từ mã nguồn: python main.py
  # Hoặc build lại .exe trên Windows: build_exe.bat

  # Khi xong, quay về bản mới nhất:
  git checkout main
  ```

---

## 3. Gợi ý cho tương lai (nếu muốn giữ các bản `.exe` cũ vĩnh viễn ngay trong Releases)

Hiện file `.github/workflows/build-windows-exe.yml` đã có sẵn dòng trigger `tags: ["v*"]` (dòng 6), nhưng bước phát hành (dòng 99–108) lại gán cứng `$tag = "latest"` nên dù bạn push tag `v1.0.1` thì workflow vẫn ghi đè lên `latest`.

Nếu sau này bạn muốn **lưu trữ vĩnh viễn từng mốc phiên bản (`v1.0.0`, `v1.0.1`, `v1.1.0`…) ngay trong mục Releases** (không bao giờ hết hạn sau 30 ngày và ai cũng tải được không cần đăng nhập GitHub), có thể nâng cấp nhẹ bước publish của workflow để:
- Push lên `main` → tiếp tục cập nhật bản `latest` như hiện tại.
- Push tag `v*` (ví dụ `git tag v1.0.1 && git push origin v1.0.1`) → tự động tạo một **Release cố định riêng** cho tag đó, không bị các bản sau ghi đè.

*(Hiện tại mình giữ nguyên toàn bộ repo, chưa chỉnh sửa file nào. Nếu bạn muốn mình cập nhật workflow theo hướng giữ cả `latest` lẫn các bản `v*` cố định, cứ báo mình nhé!)*

# Handoff Report — `explorer_concepts_retrieval`

**Executive Summary:** Verified official GitHub documentation for **Releases**, **Packages**, and **Actions Artifacts**, inspected the user's screenshot, `.github/workflows/build-windows-exe.yml`, and live `t2narch-hub/ArchBoard` GitHub metadata. Because `ArchBoard`'s CI workflow overwrites a single rolling `latest` release on every push to `main`, older compiled `ArchBoard.exe` builds are NOT listed under `Releases`, but 8 historical builds (including the immediately prior build at commit `a9d9b25`) are currently downloadable via **GitHub Actions → Build Windows EXE → Artifacts** (`ArchBoard-Windows-EXE`, 30-day retention).

---

## 1. Observation

### 1.1 Original Request
- File: `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/ORIGINAL_REQUEST.md` (lines 4–13)
- User question (Vietnamese):
  > `release, package trên github là như thế nào, Để tìm lại một bản version cũ trước bản mới nhất thì tìm ở đâu?`
- Context note discrepancy caught during verification: `ORIGINAL_REQUEST.md` line 11 informally writes the artifact name as `ArchBoard-windows-exe`, whereas the actual workflow file and live GitHub API use exact casing **`ArchBoard-Windows-EXE`**.

### 1.2 Attached Screenshot Inspection
- File: `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`
- Shows the right sidebar of `https://github.com/t2narch-hub/ArchBoard`:
  - **About**: `"Windows portable architectural Whiteboard & Pin-Up desktop app (PySide6 + PyMuPDF) with serverless Google Drive 2-way sync"`
  - **Releases `1`**: Tag icon + `ArchBoard Latest (Windows ...` with green `Latest` badge, timestamp `yesterday`.
  - **Deployments `3`**: Green check `github-pages` `1 hour ago`.
  - **Packages**: `No packages published` + link `Publish your first package`.
  - **Contributors `2`**: `t2narch-hub vincentsgn`, `web-flow GitHub Web Flow`.

### 1.3 Repository Workflow Inspection
- Directory `/home/antigravity/t2narch-hub/ArchBoard/.github/workflows/` contains 1 file: `build-windows-exe.yml` (109 lines).
- Key lines in `.github/workflows/build-windows-exe.yml`:
  - **Lines 3–7 (Triggers)**:
    ```yaml
    on:
      push:
        branches: ["main"]
        tags: ["v*"]
      workflow_dispatch:
    ```
  - **Lines 87–92 (Build Artifact upload)**:
    ```yaml
    - name: Upload Build Artifact
      uses: actions/upload-artifact@v4
      with:
        name: ArchBoard-Windows-EXE
        path: ArchBoard.exe
        retention-days: 30
    ```
    Note: Explicitly configured for **30 days** retention (shorter than GitHub's 90-day default), artifact name is **`ArchBoard-Windows-EXE`**.
  - **Lines 94–108 (Rolling `latest` Release overwrite)**:
    ```powershell
    $tag = "latest"
    $shortSha = $env:GITHUB_SHA.Substring(0, 7)
    $notes = "Automated single-file Windows x64 build from commit ``$shortSha``..."
    gh release view $tag 2>$null
    if ($LASTEXITCODE -eq 0) {
      gh release upload $tag "ArchBoard.exe" --clobber
      gh release edit $tag --notes $notes --target main
    } else {
      gh release create $tag "ArchBoard.exe" --title "ArchBoard Latest (Windows .exe)" --notes $notes --target main
    }
    ```
    Note: Even though `tags: ["v*"]` is listed as a trigger (line 6), line 99 hardcodes `$tag = "latest"` and line 104 uses `--clobber`, overwriting the existing `ArchBoard.exe` on the single `latest` release rather than creating separate versioned releases.

### 1.4 Live Git & GitHub State (`t2narch-hub/ArchBoard`)
Commands executed (strictly read-only):
- `git log -n 10 --oneline --decorate` & `git tag -l`
- `gh repo view t2narch-hub/ArchBoard --json name,visibility,url`
- `gh release list -R t2narch-hub/ArchBoard --limit 10`
- `gh release view latest -R t2narch-hub/ArchBoard --json tagName,name,body,publishedAt,assets`
- `gh api repos/t2narch-hub/ArchBoard/tags --jq '.[].name'`
- `gh run list -R t2narch-hub/ArchBoard --workflow build-windows-exe.yml --limit 15 --json databaseId,displayTitle,headSha,conclusion,status,createdAt`
- `gh api repos/t2narch-hub/ArchBoard/actions/artifacts`

Verified live results:
- **Repository visibility**: `PUBLIC` (`https://github.com/t2narch-hub/ArchBoard`).
- **Git tags**: Only 1 tag exists on GitHub: `latest`.
- **Releases**: Only 1 release exists:
  - `tagName`: `latest`, `name`: `ArchBoard Latest (Windows .exe)`
  - `publishedAt`: `2026-12-18T07:14:11Z` (explains `"yesterday"` in the user's screenshot)
  - `body`: `"Automated single-file Windows x64 build from commit `7e39c4b`..."`
  - Asset: `ArchBoard.exe` (`155,861,580` bytes, `updatedAt`: `2026-12-19T07:28:15Z`, direct URL: `https://github.com/t2narch-hub/ArchBoard/releases/download/latest/ArchBoard.exe`)
- **Commits with `[skip ci]`**:
  - `81c0b1c`: `Add Google Search Console verification file [skip ci]`
  - `30c7f0b`: `Add GitHub Pages Homepage, Privacy Policy, and Terms for OAuth [skip ci]`
  - Because of `[skip ci]`, neither commit triggered `Build Windows EXE` (they only deployed `github-pages` — explaining `Deployments 3` in the screenshot). Thus the immediately preceding compiled `.exe` build before `7e39c4b` is commit **`a9d9b25`**.
- **Active `ArchBoard-Windows-EXE` Build Artifacts (8 runs, all `expired: false`, ~155 MB zipped)**:

| # | Run ID | Commit | Summary | Built (UTC) | Artifact Expires (UTC) |
|---|--------|--------|---------|-------------|------------------------|
| 1 (Latest) | `50459648710` | `7e39c4b` | Fix dark QSplitter handle, quick Light/Dark toggle, clean up Drive Settings | `2026-12-19T07:25Z` | `2027-01-18T07:27Z` |
| 2 (Prev EXE) | `50276083969` | `a9d9b25` | Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization | `2026-12-18T10:27Z` | `2027-01-17T10:30Z` |
| 3 | `50269280078` | `2283e2d` | Default Drive saves to ArchBoard folder, Home delete board, Material tab close | `2026-12-18T09:45Z` | `2027-01-17T09:48Z` |
| 4 | `50266596840` | `33027c7` | Default Google Drive OAuth scope to `drive.file` | `2026-12-18T09:29Z` | `2027-01-17T09:32Z` |
| 5 | `50264816834` | `d547c12` | Manual/re-run of `Build Windows EXE` on `d547c12` | `2026-12-18T09:18Z` | `2027-01-17T09:21Z` |
| 6 | `50262022212` | `d547c12` | Google Material Design 3 UI, English default, Smart Align, Ctrl+Drag | `2026-12-18T09:00Z` | `2027-01-17T09:04Z` |
| 7 | `50246835114` | `55d0f16` | Update ArchBoard logo to match PDFOverlay/CADFlow dark neon blueprint | `2026-12-18T07:17Z` | `2027-01-17T07:19Z` |
| 8 (Initial) | `50246016474` | `0c65b56` | Initial ArchBoard v1.0 — architectural whiteboard with 2-way Drive sync | `2026-12-18T07:11Z` | `2027-01-17T07:13Z` |

### 1.5 Verified Official GitHub Documentation Facts
All facts verified via `google_search` against `docs.github.com` and `cli.github.com`:

1. **GitHub Releases** (`docs.github.com/en/repositories/releasing-projects-on-github/about-releases` & `viewing-your-repositorys-releases-and-tags`):
   - Releases are deployable software iterations tied to **Git tags**, containing release notes, attached binary files (e.g., `.exe`, `.dmg`, `.AppImage`), and auto-generated **Source code (.zip / .tar.gz)** snapshots at the tag's commit.
   - **Quotas & durability**: Up to **1,000 release assets** per release; each file must be **under 2 GiB**; **no limit on total release size or bandwidth**, and releases **do not expire** automatically.
   - **Access**: Anyone with read access (including anonymous visitors without a GitHub account on public repositories) can view and download release assets directly.
   - **Mutability caveat**: Normally each version gets its own tag (`v1.0.0`, `v1.1.0`), preserving full history. However, unless immutable releases are enabled, a release's assets/notes can be edited or overwritten via `--clobber` on a rolling tag like `latest`.

2. **GitHub Packages** (`docs.github.com/en/packages/learn-github-packages/introduction-to-github-packages` & `viewing-packages` & `deleting-and-restoring-a-package`):
   - A software package hosting platform/registry integrated into GitHub for **developer dependencies and container images**.
   - **Supported registries**: **npm**, **RubyGems**, **Apache Maven**, **Gradle**, **NuGet**, and **Container registry (`ghcr.io`)** for Docker/OCI images (plus legacy Docker registry).
   - **Usage**: Consumed programmatically via package managers (`npm install`, `docker pull`, `dotnet add package`, Maven/Gradle dependency declarations). Package landing pages include README, download stats, and version history (`View and manage all versions`).
   - **Auth**: Classic registries require authentication (PAT classic or `GITHUB_TOKEN` in Actions); public container images on `ghcr.io` can be pulled publicly.
   - **Relevance to ArchBoard**: NOT intended for standalone Windows desktop `.exe` distribution to end users — hence `No packages published` is completely normal and expected for `ArchBoard`.

3. **GitHub Actions Artifacts** (`docs.github.com/en/actions/tutorials/store-and-share-data`, `downloading-workflow-artifacts`, `configuring-the-retention-period-for-github-actions-artifacts-and-logs-in-your-organization`, `cli.github.com/manual/gh_run_download`):
   - Temporary build/test outputs uploaded by CI workflow runs (via `actions/upload-artifact`).
   - **Format**: When downloaded from the GitHub Web UI, GitHub always serves the artifact as a **`.zip` archive** (so downloading `ArchBoard-Windows-EXE` yields `ArchBoard-Windows-EXE.zip`, containing `ArchBoard.exe`). When downloaded via `gh run download <run-id> -n ArchBoard-Windows-EXE`, GitHub CLI automatically extracts it into the target directory.
   - **Retention**: GitHub default is **90 days** (configurable 1–90 days for public repos, 1–400 days for private repos). In `ArchBoard`, `.github/workflows/build-windows-exe.yml:92` sets `retention-days: 30` — after 30 days, the `.exe` artifact is automatically deleted.
   - **Login requirement**: Per GitHub Docs (`Downloading workflow artifacts`), **"People who are signed into GitHub and have read access to a repository can download..."** — meaning even for a public repo like `ArchBoard`, downloading an artifact via browser **requires signing in to a GitHub account** (unlike Releases, which allow anonymous direct downloads).

---

## 2. Logic Chain

1. **Connecting the screenshot to GitHub concepts** (Obs 1.2 + Obs 1.5):
   - In the screenshot, the user sees `Releases (1)` and `Packages (No packages published)` in the right sidebar of `ArchBoard`.
   - `Releases` is GitHub's distribution channel for end-user software versions (like `ArchBoard.exe`), whereas `Packages` is a developer package registry (npm/Docker/NuGet/Maven/Gradle/RubyGems). Therefore, `Packages` being empty is completely normal for a standalone Windows PyInstaller `.exe` app.
   - `Deployments (3) — github-pages` in the same sidebar refers only to the static web pages (Homepage/Privacy Policy/Terms for Google OAuth), not the Windows `.exe`.

2. **Explaining why `Releases` only shows 1 entry (`latest`)** (Obs 1.3 + Obs 1.4):
   - `build-windows-exe.yml` lines 99–105 hardcode `$tag = "latest"` and run `gh release upload latest "ArchBoard.exe" --clobber` on every push to `main`.
   - As a result, GitHub never creates separate `v1.0.0`, `v1.0.1` entries — each new build overwrites the `.exe` inside the single `latest` release (and GitHub keeps the release's original `publishedAt` date `2026-12-18` = `"yesterday"` in the sidebar even though the binary inside was updated on `2026-12-19` from commit `7e39c4b`).

3. **Identifying where older versions of `ArchBoard` actually live right now** (Obs 1.3 + Obs 1.4 + Obs 1.5):
   - **Older compiled `.exe` binaries (last 30 days)**: Because lines 87–92 upload `ArchBoard-Windows-EXE` as a separate Actions Artifact on every workflow run with `retention-days: 30`, all 8 historical builds are still intact under **Actions → Build Windows EXE → [run] → Artifacts**.
   - **Immediately preceding `.exe` build**: Commits `81c0b1c` and `30c7f0b` had `[skip ci]` and only touched OAuth/GitHub Pages files, so the prior `.exe` build before `7e39c4b` is commit **`a9d9b25`** (Run ID `50276083969`, artifact valid until `2027-01-17`).
   - **Older source code (permanent, even after 30 days)**: Every commit lives permanently in Git history (`/commits/main`), browseable via `<>` (**Browse repository at this point**) or `git checkout <sha>`, from which the user can run `python main.py` or rebuild `.exe` locally.

4. **General GitHub vs. ArchBoard-specific retrieval & future option** (Obs 1.3 + Obs 1.5):
   - On most other GitHub repos, older versions are found right inside **Releases** (`/releases`) or **Tags** (`/tags`), or under **Packages → View and manage all versions** for libraries/containers.
   - For `ArchBoard`, if the user later wants permanent, clickable version history directly in **Releases** (without 30-day expiry or GitHub login requirement), `build-windows-exe.yml` already has `tags: ["v*"]` at line 6 — updating lines 99–108 to publish to `${{ github.ref_name }}` on `v*` tag pushes (while optionally keeping `latest` updated on `main`) would cleanly solve this permanently.

---

## 3. Recommended Vietnamese Explanation Structure

Below is a structured, ready-to-adapt Vietnamese outline for the final user response:

### Phần 1: Giải thích ngắn gọn Releases, Packages (và Actions Artifacts) theo đúng ảnh chụp của `ArchBoard`
1. **Releases là gì?**
   - Là nơi **phát hành các phiên bản hoàn chỉnh cho người dùng cuối tải về** (đính kèm file chạy như `.exe`, `.dmg`, ghi chú thay đổi/Release Notes và tự động đính kèm mã nguồn `.zip`/`.tar.gz` tại mốc Git tag đó).
   - **Đặc điểm**: Lưu **vĩnh viễn** (không tự hết hạn), mỗi file tối đa **2 GiB**, repo công khai thì **ai cũng tải trực tiếp được không cần đăng nhập GitHub**.
   - **Gắn với ảnh của bạn**: Mục `Releases 1 — ArchBoard Latest (Windows ...)` hiện chỉ có 1 bản vì workflow CI của `ArchBoard` đang cấu hình **ghi đè (overwrite)** lên cùng 1 tag duy nhất tên là `latest` mỗi khi push lên `main` (nên bạn vẫn thấy dòng `yesterday` là ngày tạo release ban đầu `18/12`, nhưng file `ArchBoard.exe` bên trong đã được cập nhật mới nhất theo commit `7e39c4b` ngày `19/12`).
2. **Packages (GitHub Packages) là gì?**
   - Là **kho lưu trữ gói thư viện / container dành cho lập trình viên** (hỗ trợ `npm`, `Docker/Container Registry ghcr.io`, `NuGet`, `Maven`, `Gradle`, `RubyGems`), dùng để cài tự động bằng lệnh như `npm install`, `docker pull`, `dotnet add package`.
   - **Gắn với ảnh của bạn**: `ArchBoard` là app desktop Windows đóng gói sẵn file `.exe` cho người dùng cuối, không phải thư viện hay Docker image → nên mục `Packages` hiện `No packages published` là **hoàn toàn bình thường**.
   - *(Ghi chú nhỏ tránh nhầm lẫn: Mục `Deployments 3 — github-pages` ở giữa là trang web tĩnh Homepage/Privacy Policy phục vụ Google OAuth, không phải bản cài `.exe`.)*
3. **Actions Artifacts (khái niệm thứ 3 cực quan trọng với `ArchBoard`)**
   - Là **file đầu ra tạm thời của từng lần chạy tự động GitHub Actions** (mỗi lần push code lên `main`, GitHub tự build ra một bản `ArchBoard.exe` và lưu riêng dưới dạng file nén `.zip` tên `ArchBoard-Windows-EXE`).
   - **Đặc điểm**: Có **thời hạn lưu trữ** (mặc định GitHub là 90 ngày; riêng `ArchBoard` đang cấu hình `retention-days: 30` → lưu **30 ngày** rồi tự xóa), và **bắt buộc phải đăng nhập tài khoản GitHub** mới bấm tải trên web được.
4. **Bảng so sánh nhanh 3 mục**:

| Tiêu chí | **Releases** | **Packages** | **Actions Artifacts** |
|---|---|---|---|
| Mục đích | Phát hành app/file chạy cho người dùng cuối | Kho thư viện / Docker image cho dev | Lưu tạm file build của từng lần chạy CI |
| Định dạng phổ biến | `.exe`, `.dmg`, `.zip` + mã nguồn | npm, Docker (`ghcr.io`), NuGet, Maven... | File `.zip` chứa kết quả build |
| Thời hạn lưu | **Vĩnh viễn** | Vĩnh viễn (trừ khi chủ repo xóa) | **Có hạn** (mặc định 90 ngày; ArchBoard đặt **30 ngày**) |
| Cần đăng nhập GitHub để tải (repo public)? | **Không** | Tùy registry (npm/NuGet cần token; container public thì không) | **Có** (bắt buộc đăng nhập GitHub) |
| Hiện tại trên `ArchBoard` | Chỉ có 1 bản rolling `latest` (bị ghi đè mỗi lần build) | Trống (`No packages published`) — bình thường | Đang lưu đủ **8 bản `.exe` cũ** (hết hạn ~17–18/01/2027) |

---

### Phần 2: Muốn tìm lại một phiên bản cũ trước bản mới nhất thì tìm ở đâu?

#### A. Trên GitHub nói chung (với đa số dự án khác)
1. **Mục Releases (`/releases`) & tab Tags (`/tags`)**: Cách phổ biến nhất — các dự án đánh version theo tag (`v1.0.0`, `v1.1.0`, `v1.2.0`...) sẽ liệt kê toàn bộ phiên bản cũ theo thứ tự thời gian; chỉ cần cuộn xuống chọn bản cũ và mở mục **Assets** để tải.
2. **Mục Packages** *(nếu là thư viện hoặc Docker image)*: Bấm vào tên package → chọn **View and manage all versions** (hoặc tab Versions) để xem/cài đúng số phiên bản cũ (ví dụ `docker pull ...:1.0.0`).
3. **Tab Actions → Artifacts**: Tải bản build cũ của từng commit trong thời hạn lưu trữ.
4. **Lịch sử Commits (`/commits/main`)**: Luôn lưu vĩnh viễn toàn bộ mã nguồn ở mọi mốc thời gian.

#### B. Cụ thể trên repo `t2narch-hub/ArchBoard` ngay lúc này
Vì mục `Releases` của `ArchBoard` hiện chỉ giữ 1 bản `latest` bị ghi đè, bạn có **2 cách** để lấy lại bản cũ:

##### Cách 1 (Nhanh nhất — Tải sẵn file `ArchBoard.exe` cũ, không cần cài Python/tự build): Qua **Actions → Artifacts**
- **Trên trình duyệt (Web UI)**:
  1. Đảm bảo bạn **đã đăng nhập tài khoản GitHub** (nếu chưa đăng nhập, link tải Artifact sẽ bị ẩn/không bấm được).
  2. Vào tab **Actions** trên repo: `https://github.com/t2narch-hub/ArchBoard/actions/workflows/build-windows-exe.yml` (hoặc bấm tab **Actions** → chọn workflow **Build Windows EXE** ở cột trái).
  3. Chọn lần chạy (workflow run) ứng với bản cũ bạn muốn (bản ngay trước bản mới nhất `7e39c4b` là commit **`a9d9b25`** — *"Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization"*).
     *(Lưu ý: 2 commit `81c0b1c` và `30c7f0b` có gắn `[skip ci]` vì chỉ sửa file web GitHub Pages/OAuth nên không tạo bản `.exe` mới.)*
  4. Cuộn xuống mục **Artifacts** ở cuối trang → bấm vào **`ArchBoard-Windows-EXE`** (~155 MB) để tải về file `.zip` → giải nén ra là có `ArchBoard.exe` của đúng phiên bản đó.
- **Danh sách các bản `.exe` cũ hiện còn tải được** *(lưu đến ~17–18/01/2027)*:
  - `7e39c4b` (Run `50459648710`) — **Bản mới nhất hiện tại** (Fix dark QSplitter handle, Light/Dark toggle...)
  - `a9d9b25` (Run `50276083969`) — **Bản ngay trước bản mới nhất** (Material 3 TabStrip, Settings, HomeTab cards & 60 FPS)
  - `2283e2d` (Run `50269280078`) — Default Drive saves to ArchBoard folder, Home delete board...
  - `33027c7` (Run `50266596840`) — Default Google Drive OAuth scope to `drive.file`
  - `d547c12` (Run `50264816834` / `50262022212`) — Material Design 3 UI, Smart Align, Ctrl+Drag...
  - `55d0f16` (Run `50246835114`) — Update ArchBoard logo
  - `0c65b56` (Run `50246016474`) — Bản đầu tiên ArchBoard v1.0
- **Bằng GitHub CLI (`gh`)** *(tự tải và tự giải nén ra `ArchBoard.exe` luôn)*:
  ```bash
  # Xem danh sách các lần build Windows EXE
  gh run list -R t2narch-hub/ArchBoard --workflow build-windows-exe.yml

  # Tải bản ngay trước bản mới nhất (commit a9d9b25, Run ID 50276083969)
  gh run download 50276083969 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./ArchBoard-a9d9b25
  ```

##### Cách 2 (Lấy lại mã nguồn cũ — dùng được vĩnh viễn kể cả sau 30 ngày khi Artifact đã hết hạn): Qua **Commits**
- **Trên trình duyệt**:
  1. Vào `https://github.com/t2narch-hub/ArchBoard/commits/main`.
  2. Tìm commit cũ cần lấy → bấm nút **`<>`** (*Browse the repository at this point in the history*) ở bên phải commit đó.
  3. Bấm nút xanh **Code** → **Download ZIP** để tải trọn mã nguồn tại đúng thời điểm đó (có thể chạy trực tiếp bằng `python main.py` hoặc đóng gói lại bằng PyInstaller).
- **Bằng Git trên máy**:
  ```bash
  git checkout a9d9b25   # chuyển sang đúng mốc commit cũ để xem/chạy/build lại
  # Khi xem xong quay về bản mới nhất:
  git checkout main
  ```

---

### Phần 3: Gợi ý tùy chọn cho tương lai (nếu muốn lưu các bản `.exe` cũ vĩnh viễn ngay trong Releases)
- Hiện tại file `.github/workflows/build-windows-exe.yml` của `ArchBoard` đã có sẵn trigger `tags: ["v*"]` (dòng 6), nhưng bước publish (dòng 99–108) đang gán cứng `$tag = "latest"` nên luôn ghi đè 1 bản duy nhất.
- Nếu sau này bạn muốn **giữ lại từng mốc phiên bản cố định (`v1.0.0`, `v1.0.1`, `v1.1.0`...) vĩnh viễn trong mục Releases** (không bao giờ hết hạn sau 30 ngày và ai cũng tải được không cần đăng nhập), có thể sửa nhẹ workflow để:
  - Push lên `main` → cập nhật bản `latest` như hiện tại.
  - Push tag `v*` (ví dụ `git tag v1.0.0 && git push origin v1.0.0`) → tự động tạo một Release cố định riêng cho `v1.0.0` (không bị các lần push sau ghi đè).
- *(Hỏi lại user nếu họ muốn mình chỉnh workflow này giúp sau.)*

---

## 4. Caveats

1. **`read_url_content` network restriction**: Direct HTTP fetch to `docs.github.com` failed in this sandbox (`dial tcp: lookup docs.github.com: no such host`). All official GitHub documentation claims were instead verified via `google_search` (`site:docs.github.com` and `site:cli.github.com`), which returned verbatim excerpts from the official docs.
2. **Artifact casing correction**: `ORIGINAL_REQUEST.md` informally wrote `ArchBoard-windows-exe`; verified exact casing in `.github/workflows/build-windows-exe.yml:90` and live GitHub API is **`ArchBoard-Windows-EXE`** (relevant for `gh run download -n`).
3. **Artifact retention window**: Although GitHub's default retention is 90 days, `ArchBoard` explicitly sets `retention-days: 30` in `.github/workflows/build-windows-exe.yml:92`. All 8 current artifacts expire on `2027-01-17` or `2027-01-18` (UTC).
4. **No repository modifications made**: Strictly read-only investigation; only files inside `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_concepts_retrieval/` were written.

---

## 5. Conclusion

- The user's screenshot is 100% explained by `ArchBoard`'s current CI setup: `Releases (1)` shows a single rolling `latest` release overwritten on every push to `main`, `Packages` is empty because GitHub Packages is for developer libraries/containers (not standalone `.exe` apps), and `Deployments (3)` is GitHub Pages for OAuth web docs.
- Right now, the fastest way to retrieve an older working `ArchBoard.exe` (specifically the build immediately before `7e39c4b`, which is commit **`a9d9b25`** / Run **`50276083969`**) is via **GitHub Actions → Build Windows EXE → Artifacts (`ArchBoard-Windows-EXE`)** (requires GitHub login, 30-day retention, downloadable via Web UI as `.zip` or via `gh run download`).
- For permanent source retrieval beyond 30 days, use **Commits (`/commits/main` → `<>` Browse files / `git checkout <sha>`)**.
- Optionally offer to enhance `.github/workflows/build-windows-exe.yml` so pushing `v*` tags creates permanent versioned GitHub Releases alongside `latest`.

---

## 6. Verification Method

To independently verify every finding in this report:
1. Inspect workflow configuration:
   - `view_file` `/home/antigravity/t2narch-hub/ArchBoard/.github/workflows/build-windows-exe.yml` (check lines 3–7, 87–92, 94–108).
2. Verify live releases, tags, workflow runs, and artifacts (read-only):
   ```bash
   gh release list -R t2narch-hub/ArchBoard --limit 10
   gh release view latest -R t2narch-hub/ArchBoard --json tagName,name,body,publishedAt,assets
   gh run list -R t2narch-hub/ArchBoard --workflow build-windows-exe.yml --limit 15 --json databaseId,displayTitle,headSha,conclusion,createdAt
   gh api repos/t2narch-hub/ArchBoard/actions/artifacts --jq '.artifacts[] | {name, expired, expires_at, run_id: .workflow_run.id, sha: .workflow_run.head_sha}'
   ```
3. Verify git commit history and `[skip ci]` commits:
   ```bash
   git -C /home/antigravity/t2narch-hub/ArchBoard log -n 10 --oneline
   ```
4. Invalidation conditions: If new pushes to `main` occur or artifacts pass their 30-day `expires_at` dates (`2027-01-17`/`2027-01-18`), the table of live Run IDs and the "immediately prior build" commit will shift accordingly.

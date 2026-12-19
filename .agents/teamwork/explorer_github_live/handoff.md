# Live GitHub State Investigation — `t2narch-hub/ArchBoard`

**Executive Summary:** `t2narch-hub/ArchBoard` currently has **1 rolling GitHub Release** (`latest`, serving `ArchBoard.exe` built from `7e39c4b`), **0 GitHub Packages** (confirmed via GraphQL API and screenshot), **1 Git tag** (`latest`, still pinned to initial commit `0c65b56`), and **8 live, non-expired `ArchBoard-Windows-EXE` Actions artifacts** (30-day retention, expiring `2027-01-17` to `2027-01-18` UTC). Because commits `81c0b1c` and `30c7f0b` used `[skip ci]` for GitHub Pages docs only, the **immediate previous `.exe` version before `7e39c4b` is commit `a9d9b25`** (Workflow Run `#7`, ID `50276083969`, Artifact ID `17218300374`), and every earlier app-code commit back to initial v1.0 (`0c65b56`) also has a downloadable `.exe` artifact available right now under GitHub Actions.

---

## 1. Observation

### 1.1 Screenshot Cross-Verification (`/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`)
Direct inspection via `view_file` confirms the image shows the right-hand sidebar of `https://github.com/t2narch-hub/ArchBoard`:
- **Header counters:** `Watch 0`, `Fork 0`, `Star 0`.
- **About:** `"Windows portable architectural Whiteboard & Pin-Up desktop app (PySide6 + PyMuPDF) with serverless Google Drive 2-way sync"`, `Readme`, `Activity`, `0 stars`, `0 watching`, `0 forks`.
- **Releases `1`:** tag icon + `ArchBoard Latest (Windows ...` with green `Latest` badge, subtitle `yesterday`.
- **Deployments `3`:** green check icon + `github-pages` `1 hour ago`.
- **Packages:** `No packages published` + link `Publish your first package`.
- **Contributors `2`:** `t2narch-hub` (`vincentsgn`), `web-flow` (`GitHub Web Flow`).

### 1.2 Repository Metadata & Branches
Command: `gh repo view t2narch-hub/ArchBoard --json nameWithOwner,visibility,isPrivate,defaultBranchRef,url,description,pushedAt`
- `nameWithOwner`: `t2narch-hub/ArchBoard`
- `visibility`: `PUBLIC` (`isPrivate`: `false`)
- `defaultBranchRef.name`: `main` (sole branch; confirmed via `gh api repos/t2narch-hub/ArchBoard/branches` → `["main"]`)
- `url`: `https://github.com/t2narch-hub/ArchBoard`
- `description`: `"Windows portable architectural Whiteboard & Pin-Up desktop app (PySide6 + PyMuPDF) with serverless Google Drive 2-way sync"`
- `pushedAt`: `2026-12-19T07:25:09Z`
- Total commits on `main`: `9` (confirmed via `gh api 'repos/t2narch-hub/ArchBoard/commits?per_page=100' --jq 'length'`).

### 1.3 GitHub Releases (`gh release list` & `gh api repos/t2narch-hub/ArchBoard/releases`)
Exactly **1 release** exists on GitHub:

| Field | Exact Value |
|---|---|
| `id` | `487519766` |
| `tag_name` | `latest` |
| `name` | `ArchBoard Latest (Windows .exe)` |
| `target_commitish` | `main` |
| `author.login` | `github-actions[bot]` |
| `draft` / `prerelease` / `immutable` | `false` / `false` / `false` |
| `created_at` | `2026-12-18T07:11:09Z` |
| `published_at` | `2026-12-18T07:14:11Z` *(why the GitHub sidebar displays `yesterday`)* |
| `updated_at` | `2026-12-19T07:28:16Z` |
| `html_url` | `https://github.com/t2narch-hub/ArchBoard/releases/tag/latest` |
| `body` | `Automated single-file Windows x64 build from commit \`7e39c4b\`. Download **ArchBoard.exe** directly and double-click to run (no Python or external dependencies required).` |

**Release Assets (1 asset):**

| Asset ID | Name | Content-Type | Size (bytes) | Created At | Updated At | Download Count | SHA-256 Digest | `browser_download_url` |
|---|---|---|---|---|---|---|---|---|
| `904906169` | `ArchBoard.exe` | `application/x-msdownload` | `155861580` (~148.64 MiB) | `2026-12-19T07:28:10Z` | `2026-12-19T07:28:15Z` | `1` | `sha256:9b4bc2637664c0bfedc06dfc29ae03225a1cf28e20f3aeccdbbcc2900c613392` | `https://github.com/t2narch-hub/ArchBoard/releases/download/latest/ArchBoard.exe` |

### 1.4 Remote Git Tags (`gh api repos/t2narch-hub/ArchBoard/tags`)
Exactly **1 Git tag** exists in the remote repository — **no semantic version tags (`v1.0`, `v1.1`, etc.) exist**:
- `name`: `latest`
- `commit.sha`: `0c65b5643eae1f4757a4f2cff6dcd31adff4d80d` (initial commit `0c65b56`, `2026-12-18T07:11:09Z`)
- `tarball_url`: `https://api.github.com/repos/t2narch-hub/ArchBoard/tarball/refs/tags/latest`
- `zipball_url`: `https://api.github.com/repos/t2narch-hub/ArchBoard/zipball/refs/tags/latest`

### 1.5 GitHub Packages Verification
- **REST API** (`users/t2narch-hub/packages?package_type=<t>` and `user/packages?package_type=<t>` for `container`, `npm`, `maven`, `rubygems`, `docker`, `nuget`):
  - Every query returned **`HTTP 403`**:
    ```json
    {"message":"Resource not accessible by integration","documentation_url":"https://docs.github.com/rest/packages/packages#list-packages-for-a-user","status":"403"}
    ```
  - Cause: The connected `Antigravity for GitHub` App installation token does not include the `read:packages` scope required by the REST Packages endpoints.
- **GraphQL API** (`gh api graphql -f query='{ repository(owner: "t2narch-hub", name: "ArchBoard") { packages(first: 10) { totalCount nodes { name packageType } } } }'`):
  - Returned **`HTTP 200`**:
    ```json
    {"data":{"repository":{"packages":{"totalCount":0,"nodes":[]}}}}
    ```
- **Screenshot corroboration:** Sidebar explicitly displays **Packages: `No packages published`**.

### 1.6 Active Workflows, Deployments & Permissions
- **Active workflows** (`gh workflow list -R t2narch-hub/ArchBoard --all`):
  1. `Build Windows EXE` (`id: 458914313`, `active`) — `.github/workflows/build-windows-exe.yml`
  2. `pages-build-deployment` (`id: 460106694`, `active`) — GitHub Pages dynamic workflow
- **Deployments** (`gh api repos/t2narch-hub/ArchBoard/deployments`): 3 `github-pages` deployments matching screenshot `Deployments (3)`:
  - `8683422375` (`7e39c4b`, `2026-12-19T07:25:37Z`)
  - `8683049214` (`81c0b1c`, `2026-12-19T06:53:24Z`)
  - `8682757351` (`30c7f0b`, `2026-12-19T06:27:16Z`)
- **Actions permissions** (`gh api repos/t2narch-hub/ArchBoard/actions/permissions` & `.../permissions/workflow`):
  - `{"enabled":true,"allowed_actions":"all","sha_pinning_required":false}`
  - `{"default_workflow_permissions":"read","can_approve_pull_request_reviews":false}`
- **Artifact retention** (verified both in `.github/workflows/build-windows-exe.yml:87-92` AND from live `expires_at - created_at` timestamps):
  - `ArchBoard-Windows-EXE`: **`30 days`** (`retention-days: 30` in `.github/workflows/build-windows-exe.yml:92`; observed `expires_at - created_at` = `29 days, 23:59:55`).
  - `github-pages`: **`1 day`** (observed `expires_at - created_at` = `23:59:59`).
- **Rolling release mechanism** (`.github/workflows/build-windows-exe.yml:94-108`):
  - Even though line 6 defines `tags: ["v*"]`, line 99 hardcodes `$tag = "latest"`, and lines 104-105 run `gh release upload $tag "ArchBoard.exe" --clobber` and `gh release edit $tag --notes $notes --target main`. Thus every successful build overwrites the single `latest` release's `ArchBoard.exe` asset in place.

### 1.7 Complete Live Mapping: All 9 Commits ↔ All 11 Workflow Runs ↔ All 11 Artifacts

#### A. Commits ↔ `Build Windows EXE` Runs ↔ Downloadable `.exe` Artifacts (`ArchBoard-Windows-EXE`)
*(All 8 `ArchBoard-Windows-EXE` artifacts are `expired: false`, `status: completed`, `conclusion: success`, branch `main`.)*

| # | Commit (Short / Full) | Commit Date (UTC) | Commit Message | Run # & Event | Run ID & Web URL | Artifact ID & Name | Size (bytes / MiB) | Created At → Expires At (UTC) | Expired? |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **`7e39c4b`** *(Latest — also in Release `latest`)*<br>`7e39c4be0eeee6462c63770f045208e46e497a5b` | `2026-12-19T07:25:08Z` | Fix dark QSplitter handle, add quick Light/Dark toggle, and clean up Drive Settings tab | `#8` (`push`) | `50459648710`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50459648710 | `17298447733`<br>`ArchBoard-Windows-EXE` | `155,113,292`<br>(147.93 MiB) | `2026-12-19T07:28:04Z` → `2027-01-18T07:27:59Z` | `false` |
| 2 | **`81c0b1c`**<br>`81c0b1c93a0e3a9205560d0f04066d3aa2ef31cc` | `2026-12-19T06:52:55Z` | Add Google Search Console verification file `[skip ci]` | *(None — `[skip ci]`, Pages only)* | *(No EXE build; Pages Run `50456723689`)* | *(None — app code identical to `a9d9b25`)* | — | — | — |
| 3 | **`30c7f0b`**<br>`30c7f0b0c79995547c2ae0919b87d2825a7ca0a5` | `2026-12-19T06:26:45Z` | Add GitHub Pages Homepage, Privacy Policy, and Terms for OAuth `[skip ci]` | *(None — `[skip ci]`, Pages only)* | *(No EXE build; Pages Run `50454335249`)* | *(None — app code identical to `a9d9b25`)* | — | — | — |
| 4 | **`a9d9b25`** *(Immediate previous `.exe` before `7e39c4b`)*<br>`a9d9b2544e417565579f3915cb8cbbf936617ae2` | `2026-12-18T10:27:20Z` | Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization | `#7` (`push`) | `50276083969`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50276083969 | `17218300374`<br>`ArchBoard-Windows-EXE` | `155,111,858`<br>(147.93 MiB) | `2026-12-18T10:30:29Z` → `2027-01-17T10:30:24Z` | `false` |
| 5 | **`2283e2d`**<br>`2283e2dceb58a7d7f6a6dc3c8beea437a743b380` | `2026-12-18T09:45:35Z` | fix: default Drive saves to ArchBoard folder, add Home delete board action, and polish Material tab close button | `#6` (`push`) | `50269280078`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50269280078 | `17215040084`<br>`ArchBoard-Windows-EXE` | `155,097,687`<br>(147.91 MiB) | `2026-12-18T09:48:47Z` → `2027-01-17T09:48:42Z` | `false` |
| 6 | **`33027c7`**<br>`33027c7a08830dc8b20dc8217d62f7c7f671eda2` | `2026-12-18T09:29:01Z` | fix: default Google Drive OAuth scope to drive.file for Advanced Protection Program compatibility | `#5` (`push`) | `50266596840`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50266596840 | `17213625555`<br>`ArchBoard-Windows-EXE` | `155,092,100`<br>(147.91 MiB) | `2026-12-18T09:32:22Z` → `2027-01-17T09:32:15Z` | `false` |
| 7a | **`d547c12`** *(manual rebuild)*<br>`d547c127d222d769dc392c9d97d77963e4726843` | `2026-12-18T09:00:49Z` | feat: Google Material Design 3 UI, English default, Smart Align guides, Ctrl+Drag duplicate, and double-click tab rename | `#4` (`workflow_dispatch`) | `50264816834`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50264816834 | `17211463116`<br>`ArchBoard-Windows-EXE` | `155,064,240`<br>(147.88 MiB) | `2026-12-18T09:21:45Z` → `2027-01-17T09:21:39Z` | `false` |
| 7b | **`d547c12`** *(initial push build)*<br>`d547c127d222d769dc392c9d97d77963e4726843` | `2026-12-18T09:00:49Z` | *(same commit as 7a)* | `#3` (`push`) | `50262022212`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50262022212 | `17210613228`<br>`ArchBoard-Windows-EXE` | `155,063,693`<br>(147.88 MiB) | `2026-12-18T09:04:19Z` → `2027-01-17T09:04:13Z` | `false` |
| 8 | **`55d0f16`**<br>`55d0f169770851cee235681f57b898ccf39ff00e` | `2026-12-18T07:17:02Z` | style: update ArchBoard logo to match PDFOverlay and CADFlow dark neon blueprint identity | `#2` (`push`) | `50246835114`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50246835114 | `17204199523`<br>`ArchBoard-Windows-EXE` | `155,034,331`<br>(147.85 MiB) | `2026-12-18T07:19:20Z` → `2027-01-17T07:19:16Z` | `false` |
| 9 | **`0c65b56`** *(initial v1.0)*<br>`0c65b5643eae1f4757a4f2cff6dcd31adff4d80d` | `2026-12-18T07:11:09Z` | feat: initial ArchBoard v1.0 — architectural whiteboard with 2-way Google Drive sync | `#1` (`push`) | `50246016474`<br>https://github.com/t2narch-hub/ArchBoard/actions/runs/50246016474 | `17204296850`<br>`ArchBoard-Windows-EXE` | `154,706,063`<br>(147.54 MiB) | `2026-12-18T07:13:59Z` → `2027-01-17T07:13:54Z` | `false` |

#### B. Exact `archive_download_url` & `gh run download` Commands for Every `.exe` Build
*(Note: The exact artifact name is **`ArchBoard-Windows-EXE`** — capital `W` and `EXE` — NOT `ArchBoard-windows-exe`.)*

| Commit | Run ID | Artifact API `archive_download_url` | Ready-to-Run `gh` CLI Command |
|---|---|---|---|
| `7e39c4b` (latest) | `50459648710` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17298447733/zip` | `gh run download 50459648710 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-7e39c4b` |
| **`a9d9b25`** *(prev `.exe`)* | `50276083969` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17218300374/zip` | `gh run download 50276083969 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-a9d9b25` |
| `2283e2d` | `50269280078` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17215040084/zip` | `gh run download 50269280078 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-2283e2d` |
| `33027c7` | `50266596840` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17213625555/zip` | `gh run download 50266596840 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-33027c7` |
| `d547c12` (Run #4) | `50264816834` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17211463116/zip` | `gh run download 50264816834 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-d547c12` |
| `d547c12` (Run #3) | `50262022212` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17210613228/zip` | `gh run download 50262022212 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-d547c12-push` |
| `55d0f16` | `50246835114` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17204199523/zip` | `gh run download 50246835114 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-55d0f16` |
| `0c65b56` (v1.0) | `50246016474` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17204296850/zip` | `gh run download 50246016474 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-0c65b56` |

#### C. Other Artifacts (`pages-build-deployment` — 3 non-EXE artifacts, 1-day retention)

| Run # & ID | Commit | Run URL | Artifact ID & Name | Size (bytes) | Created At → Expires At (UTC) | Expired? | `archive_download_url` |
|---|---|---|---|---|---|---|---|
| `#3` (`50459647698`) | `7e39c4b` | https://github.com/t2narch-hub/ArchBoard/actions/runs/50459647698 | `17298457292` (`github-pages`) | `113,386` | `2026-12-19T07:25:35Z` → `2026-12-20T07:25:34Z` | `false` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17298457292/zip` |
| `#2` (`50456723689`) | `81c0b1c` | https://github.com/t2narch-hub/ArchBoard/actions/runs/50456723689 | `17296358923` (`github-pages`) | `113,386` | `2026-12-19T06:53:22Z` → `2026-12-20T06:53:21Z` | `false` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17296358923/zip` |
| `#1` (`50454335249`) | `30c7f0b` | https://github.com/t2narch-hub/ArchBoard/actions/runs/50454335249 | `17295149541` (`github-pages`) | `113,334` | `2026-12-19T06:27:14Z` → `2026-12-20T06:27:13Z` | `false` | `https://api.github.com/repos/t2narch-hub/ArchBoard/actions/artifacts/17295149541/zip` |

---

## 2. Logic Chain

1. **Why Releases only shows 1 entry (`Releases 1`, `yesterday`) and cannot serve older `.exe` versions:**
   - Observation 1.3 + 1.6: `.github/workflows/build-windows-exe.yml:99-108` hardcodes `$tag = "latest"` and updates the same release (`id: 487519766`) with `gh release upload latest "ArchBoard.exe" --clobber` and `gh release edit latest --notes ... --target main`.
   - Therefore, each new build overwrites the sole `ArchBoard.exe` binary on the `latest` release; previous `.exe` binaries are not retained in GitHub Releases.
   - Because `gh release upload --clobber` and `gh release edit` update `updated_at` (`2026-12-19T07:28:16Z`) without changing `published_at` (`2026-12-18T07:14:11Z`), GitHub's sidebar still displays `yesterday` even though `ArchBoard.exe` was updated today from `7e39c4b`.
   - Side effect observed in 1.4: The Git tag `latest` was never force-moved and still points to initial commit `0c65b56`, meaning the `Source code (zip/tar.gz)` links on Release `latest` contain `0c65b56` rather than `7e39c4b`.

2. **Why Packages shows `No packages published`:**
   - Observation 1.1 + 1.5: GraphQL (`repository.packages.totalCount: 0`) and the live screenshot both confirm `t2narch-hub/ArchBoard` publishes zero GitHub Packages (no Docker/npm/NuGet/etc. registry packages). ArchBoard is distributed as a standalone Windows `.exe` via Releases and Actions Artifacts, not via a package registry.

3. **Where older `.exe` versions actually live right now — and why `a9d9b25` is the previous `.exe`:**
   - Observation 1.6 + 1.7: Every `Build Windows EXE` run uploads its own immutable `ArchBoard-Windows-EXE` artifact via `actions/upload-artifact@v4` with `retention-days: 30` (`.github/workflows/build-windows-exe.yml:87-92`).
   - Commits `81c0b1c` and `30c7f0b` included `[skip ci]` and only touched GitHub Pages files, so no `Build Windows EXE` run occurred for them (only `pages-build-deployment`).
   - Therefore, the immediate previous `.exe` build prior to `7e39c4b` (Run `#8`) is **`a9d9b25`** (Run `#7`, ID `50276083969`, Artifact `17218300374`), and **all 7 historical `.exe` builds** (covering every prior app-code commit: `a9d9b25`, `2283e2d`, `33027c7`, `d547c12`, `55d0f16`, `0c65b56`) are currently live (`expired: false`) and downloadable until **2027-01-17 UTC**.

4. **Long-term retrieval after 30 days:**
   - Observation 1.6 + 1.7: Once `expires_at` (`2027-01-17` / `2027-01-18` UTC) passes, GitHub automatically deletes the Actions artifacts. Because GitHub Releases only keeps the overwritten `latest` asset, older `.exe` binaries will no longer be directly downloadable after 30 days unless the repo switches to versioned releases (e.g., `v1.0.1`, `v1.0.2`), though the full source code remains permanently retrievable from Git commit history (`git checkout <sha>`) to rebuild locally.

---

## 3. Caveats

- **REST Packages API permission scope:** `gh api users/t2narch-hub/packages?package_type=...` and `user/packages?package_type=...` returned `HTTP 403` (`Resource not accessible by integration`) because the GitHub App installation token lacks `read:packages`. However, repository-level GraphQL `repository.packages.totalCount` succeeded (`0`) and matches the user's screenshot (`No packages published`). User-level packages attached to *other* repositories under `t2narch-hub` could not be enumerated via REST due to the 403.
- **Artifact download authentication:** Even though `t2narch-hub/ArchBoard` is `PUBLIC`, GitHub requires a signed-in GitHub account (in browser or via authenticated `gh` CLI) to download Actions artifacts; anonymous direct download only works on Release assets (`browser_download_url`).
- **Exact artifact casing:** Background context wrote `ArchBoard-windows-exe`, whereas the live workflow (`.github/workflows/build-windows-exe.yml:90`) and live GitHub API confirm the exact name is **`ArchBoard-Windows-EXE`**. Any `gh run download -n ...` command should use `ArchBoard-Windows-EXE`.
- **Read-only scope:** No downloads were executed and no repo/GitHub resources were modified.

---

## 4. Conclusion

1. **Live GitHub state of `t2narch-hub/ArchBoard` (verified `2026-12-19`):**
   - **GitHub Releases:** Only **1 rolling release** exists (`latest`, `https://github.com/t2narch-hub/ArchBoard/releases/tag/latest`), overwritten on every `Build Windows EXE` run. It currently serves `ArchBoard.exe` from commit `7e39c4b` (`155,861,580` bytes, updated `2026-12-19T07:28:15Z`), while `published_at` remains `2026-12-18T07:14:11Z` ("yesterday") and Git tag `latest` still points to `0c65b56`. No versioned releases or `v*` tags exist.
   - **GitHub Packages:** **0 packages** are published for this repository (verified via GraphQL + screenshot).
   - **GitHub Actions Artifacts (where older `.exe` versions live today):** **All 8 `Build Windows EXE` runs (including all 7 older `.exe` builds)** have live, non-expired `ArchBoard-Windows-EXE` artifacts valid for **30 days** (until `2027-01-17` / `2027-01-18` UTC).
2. **To get the exact previous `.exe` version before the latest (`7e39c4b`):**
   - Download **`ArchBoard-Windows-EXE`** from **Commit `a9d9b25` / Run `#7` (`50276083969`)** (since `81c0b1c` and `30c7f0b` were `[skip ci]` GitHub Pages-only commits):
     - Web UI (logged in to GitHub): https://github.com/t2narch-hub/ArchBoard/actions/runs/50276083969 → scroll to **Artifacts** → click **`ArchBoard-Windows-EXE`**.
     - CLI: `gh run download 50276083969 -R t2narch-hub/ArchBoard -n ArchBoard-Windows-EXE -D ./archboard-a9d9b25`
3. **To retrieve any older build or source version:**
   - Within 30 days: Use any of the exact Run URLs or `gh run download` commands in **Section 1.7**.
   - Permanently (source code): Use Git commit history (`https://github.com/t2narch-hub/ArchBoard/commits/main` or `git checkout <sha>`).
   - To preserve future versions permanently in **Releases**: Update `.github/workflows/build-windows-exe.yml` so pushing a `v*` tag creates a dedicated release for that tag instead of hardcoding `$tag = "latest"`.

---

## 5. Verification Method

Run these read-only commands from `/home/antigravity/t2narch-hub/ArchBoard` (or anywhere with `gh` authenticated) to independently reproduce every observation:

```bash
# 1. Repository metadata
gh repo view t2narch-hub/ArchBoard --json nameWithOwner,visibility,isPrivate,defaultBranchRef,url,description,pushedAt

# 2. Releases and Tags
gh release list -R t2narch-hub/ArchBoard
gh api repos/t2narch-hub/ArchBoard/releases --paginate
gh api repos/t2narch-hub/ArchBoard/tags --paginate

# 3. Packages (GraphQL succeeds; REST returns 403 on integration token)
gh api graphql -f query='{ repository(owner: "t2narch-hub", name: "ArchBoard") { packages(first: 10) { totalCount nodes { name packageType } } } }'
gh api 'users/t2narch-hub/packages?package_type=container'

# 4. Commits, Workflow Runs, and Artifacts
gh api 'repos/t2narch-hub/ArchBoard/commits?per_page=20' --jq '.[] | {short: .sha[0:7], date: .commit.committer.date, message: (.commit.message | split("\n")[0])}'
gh run list -R t2narch-hub/ArchBoard -L 30 --json databaseId,displayTitle,headSha,headBranch,status,conclusion,createdAt,updatedAt,url,workflowName,event,number
gh api 'repos/t2narch-hub/ArchBoard/actions/artifacts?per_page=100'
```

**Files to inspect:**
- `.github/workflows/build-windows-exe.yml` (lines 87–108 for `ArchBoard-Windows-EXE`, `retention-days: 30`, and `$tag = "latest"` overwrite logic)
- `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`

**Invalidation conditions:** Any new push to `main`, manual `workflow_dispatch`, new tag/release creation, package publication, or passing of `2027-01-17T07:13:54Z` (when the oldest `ArchBoard-Windows-EXE` artifact begins expiring) will change the live counts/availability.

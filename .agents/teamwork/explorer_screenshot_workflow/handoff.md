# Handoff Report — `explorer_screenshot_workflow`

> **Summary:** The attached screenshot shows the right-hand sidebar of `t2narch-hub/ArchBoard` on GitHub displaying `Releases (1)` (`ArchBoard Latest (Windows ...` with a green `Latest` badge, timestamp `yesterday`), `Deployments (3)` (`github-pages`, `1 hour ago`), and `Packages` (`No packages published`). In `.github/workflows/build-windows-exe.yml`, every non-skipped push to `main` overwrites the single rolling `latest` Release (`gh release upload latest "ArchBoard.exe" --clobber`), **does not publish any GitHub Packages**, and uploads a separate per-run Actions build artifact named `ArchBoard-Windows-EXE` retained for **30 days**—making GitHub Actions run artifacts (within 30 days) and Git commit history + rebuild/source run the primary ways to retrieve older versions.

---

## 1. Observation

### 1.1 Original User Request
File: `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/ORIGINAL_REQUEST.md` (lines 3–13)
- **User query (Vietnamese):** `"release, package trên github là như thế nào, Để tìm lại một bản version cũ trước bản mới nhất thì tìm ở đâu?"`
- **Verification discrepancy noticed in `ORIGINAL_REQUEST.md` (line 11):** Prior conversation context stated the build artifact is named `ArchBoard-windows-exe`, whereas the actual workflow (`.github/workflows/build-windows-exe.yml:90`) names it **`ArchBoard-Windows-EXE`** (mixed/uppercase).

### 1.2 Screenshot UI Inventory
File: `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`

The image is a vertical crop of the **right-hand sidebar** (and top-right action buttons) of the GitHub repository Code page for `t2narch-hub/ArchBoard`.

| Region | Visible UI Elements (exact text, icons, badges, counts, timestamps) |
|---|---|
| **Top Action Bar** | `Watch` button (eye icon, count `0`, dropdown arrow) · `Fork` button (git-fork icon, count `0`) · `Star` button (star outline icon, count `0`, split dropdown arrow) |
| **Cropped Left Edge (Main Repo Panel)** | Green dropdown button edge (part of `<> Code` button); right edge of file-table timestamp column showing `...ts` header and rows ending in `...ay` / `...go`; below table, right edge of README box header with hamburger/TOC icon (`≡`) |
| **About** | Bold heading `About` + gear/settings icon (`⚙`) on far right (repo admin/edit access). Description text: `"Windows portable architectural Whiteboard & Pin-Up desktop app (PySide6 + PyMuPDF) with serverless Google Drive 2-way sync"`. Metadata links/rows: book icon `Readme`, pulse icon `Activity`, star icon `0 stars`, eye icon `0 watching`, fork icon `0 forks` |
| **Releases** | Bold heading `Releases` + circular gray count badge **`1`**. Below it: green tilted price-tag icon, bold truncated title **`ArchBoard Latest (Windows ...`**, green-outlined pill badge **`Latest`**, and muted gray relative timestamp **`yesterday`** underneath |
| **Deployments** | Bold heading `Deployments` + circular gray count badge **`3`**. Below it: solid green circle with white checkmark (`✓`), bold label **`github-pages`**, and muted gray relative timestamp **`1 hour ago`** |
| **Packages** | Bold heading `Packages` (no count badge). Muted gray text **`No packages published`**, followed by blue underlined link **`Publish your first package`** |
| **Contributors** | Bold heading `Contributors` + circular gray count badge **`2`**. Two rows: (1) photo avatar + **`t2narch-hub`** `vincentsgn`; (2) GitHub Octocat avatar + **`web-flow`** `GitHub Web Flow` |

### 1.3 GitHub Actions Workflow & Packaging Inspection
Directory listing of `/home/antigravity/t2narch-hub/ArchBoard/.github`:
- Contains only `workflows/` containing a single file: `.github/workflows/build-windows-exe.yml` (109 lines).

Exact findings from `/home/antigravity/t2narch-hub/ArchBoard/.github/workflows/build-windows-exe.yml`:

| Aspect | Exact Evidence (Lines & Verbatim Config) |
|---|---|
| **Workflow Name** | Line 1: `name: Build Windows EXE` |
| **Triggers (`on:`)** | Lines 3–7:<br>`push:` -> `branches: ["main"]`, `tags: ["v*"]`<br>`workflow_dispatch:` (manual trigger supported) |
| **Permissions** | Lines 9–10: `permissions:` -> `contents: write` only (**no** `packages: write`) |
| **Runner / Job** | Lines 13–15: job `build-windows` (`Test & Build ArchBoard.exe (Windows x64)`), `runs-on: windows-latest` |
| **Setup & Tests** | Lines 18–36: `actions/checkout@v4`, `actions/setup-python@v5` (Python `3.12`, `cache: "pip"`), `pip install -r requirements.txt pytest`, `pytest -v` with `QT_QPA_PLATFORM: offscreen`, `PYTHONPATH: .` |
| **Build Step & Output** | Lines 38–85 (`shell: pwsh`): Optionally writes `${{ secrets.GOOGLE_CLIENT_SECRET_JSON }}` to temporary `client_secret.json` (`--add-data "client_secret.json;."`) and deletes it on line 85. Runs `python -m PyInstaller --noconfirm --clean --onefile --windowed --distpath "." --name "ArchBoard" --icon "assets\app_icon.ico" --add-data "assets;assets" @extraArgs [30 --exclude-module flags] main.py`. **Single output file:** `./ArchBoard.exe` (no installer, no version in filename, no `--version-file` metadata) |
| **Upload Artifact** | Lines 87–92:<br>`uses: actions/upload-artifact@v4`<br>`name: ArchBoard-Windows-EXE`<br>`path: ArchBoard.exe`<br>`retention-days: 30` |
| **Release Publish / Update** | Lines 94–108 (`shell: pwsh`, `GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}`): Uses **`gh` CLI** directly (not a third-party release action):<br>• Hardcodes `$tag = "latest"` (line 99) — even when triggered by `tags: ["v*"]`!<br>• `$shortSha = $env:GITHUB_SHA.Substring(0, 7)` (line 100)<br>• `$notes = "Automated single-file Windows x64 build from commit \`$shortSha\`. Download **ArchBoard.exe** directly and double-click to run (no Python or external dependencies required)."` (line 101)<br>• Runs `gh release view $tag 2>$null` (line 102):<br>  – If exists (`$LASTEXITCODE -eq 0`, lines 103–105): `gh release upload $tag "ArchBoard.exe" --clobber` (overwrites asset in-place) and `gh release edit $tag --notes $notes --target main`.<br>  – Else (lines 106–108): `gh release create $tag "ArchBoard.exe" --title "ArchBoard Latest (Windows .exe)" --notes $notes --target main`.<br>• Neither `--prerelease` nor `--latest` (`make_latest`) is explicitly specified (defaults to latest full release on creation). |

**Other packaging / version / release references across the repository:**
- `archboard/__init__.py:4`: `__version__ = "1.0.0"` (static constant; grep confirmed no other code or workflow references `__version__`).
- `build_exe.bat` (lines 1–75): Local Windows batch build script invoking the same PyInstaller `--onefile --windowed` build, outputting `dist\ArchBoard.exe` (line 73).
- `requirements.txt` (lines 1–9): Lists `PySide6>=6.7.0`, `PyMuPDF>=1.24.0`, `Pillow>=10.0.0`, Google API/Auth packages, and `pyinstaller>=6.0.0`.
- `README.md:10,22` and `docs/index.html:146`: Link directly to `https://github.com/t2narch-hub/ArchBoard/releases/tag/latest`.
- **GitHub Packages check**: `grep` across the entire repo found **zero** references to `packages: write`, `ghcr.io`, `docker`, `pypi`, `twine`, `pyproject.toml`, `setup.py`, or any package registry publishing config.

**Workflow git history (`git log --oneline --stat -- .github/`):**
- `0c65b56`: Created `.github/workflows/build-windows-exe.yml` (97 lines) with the rolling `latest` release logic from day 1.
- `d547c12`: Added 11 lines to optionally bundle `GOOGLE_CLIENT_SECRET_JSON` into PyInstaller build; release & artifact steps unchanged.

### 1.4 Local Git State & History
Commands run in `/home/antigravity/t2narch-hub/ArchBoard`:

1. `git status --short`:
   ```
   ?? .agents/
   ```
   (Working tree has no modified tracked files; only the untracked `.agents/` teamwork folder.)
2. `git branch -a`:
   ```
   * main
     remotes/origin/main
   ```
3. `git tag -l -n1` & `git show-ref`:
   - **No local tags** exist.
   - `git show-ref` returns only:
     - `7e39c4be0eeee6462c63770f045208e46e497a5b refs/heads/main`
     - `7e39c4be0eeee6462c63770f045208e46e497a5b refs/remotes/origin/main`
4. `git remote -v`:
   - `origin https://github.com/t2narch-hub/ArchBoard.git` (fetch & push)
5. `git log -n 20 --decorate --format="%h | %ai | %an | %D | %s"` (all 9 commits in repository history):
   ```
   7e39c4b | 2026-12-19 07:25:08 +0000 | vincentsgn | HEAD -> main, origin/main | Fix dark QSplitter handle, add quick Light/Dark toggle, and clean up Drive Settings tab
   81c0b1c | 2026-12-19 06:52:55 +0000 | vincentsgn |  | Add Google Search Console verification file [skip ci]
   30c7f0b | 2026-12-19 06:26:45 +0000 | vincentsgn |  | Add GitHub Pages Homepage, Privacy Policy, and Terms for OAuth [skip ci]
   a9d9b25 | 2026-12-18 10:27:20 +0000 | vincentsgn |  | Material 3 TabStrip, Settings, HomeTab cards & 60 FPS canvas optimization
   2283e2d | 2026-12-18 09:45:35 +0000 | vincentsgn |  | fix: default Drive saves to ArchBoard folder, add Home delete board action, and polish Material tab close button
   33027c7 | 2026-12-18 09:29:01 +0000 | vincentsgn |  | fix: default Google Drive OAuth scope to drive.file for Advanced Protection Program compatibility
   d547c12 | 2026-12-18 09:00:49 +0000 | vincentsgn |  | feat: Google Material Design 3 UI, English default, Smart Align guides, Ctrl+Drag duplicate, and double-click tab rename
   55d0f16 | 2026-12-18 07:17:02 +0000 | vincentsgn |  | style: update ArchBoard logo to match PDFOverlay and CADFlow dark neon blueprint identity
   0c65b56 | 2026-12-18 07:11:09 +0000 | Antigravity |  | feat: initial ArchBoard v1.0 — architectural whiteboard with 2-way Google Drive sync
   ```

---

## 2. Logic Chain

1. **Why the screenshot shows `Releases 1` (`ArchBoard Latest (Windows ...`, `yesterday`) despite 9 commits:**
   - Observation 1.3 shows `.github/workflows/build-windows-exe.yml:99–108` hardcodes `$tag = "latest"` and updates that single release in place via `gh release upload latest "ArchBoard.exe" --clobber` + `gh release edit latest --notes $notes --target main`.
   - Because it reuses and overwrites the single `latest` release rather than creating per-version releases (`v1.0.1`, `v1.0.2`, ...), the Releases page contains only **1** release entry (matching `Releases 1` in Observation 1.2) and retains its original creation/publication date (`yesterday`, from 2026-12-18 when the initial workflow ran).
   - Furthermore, even though `on.push.tags: ["v*"]` is listed on line 6, lines 99–108 ignore `github.ref_name` and still hardcode `$tag = "latest"`; pushing a `v*` tag today would still overwrite `latest` unless the workflow is updated.

2. **Why the screenshot shows `Packages — No packages published`:**
   - Observation 1.3 confirms the repository has no `packages: write` permission and no package registry publishing steps (no Docker/GHCR, PyPI, npm, NuGet, etc.). ArchBoard is distributed as a standalone Windows `.exe` binary via GitHub Releases and Actions Artifacts, not as a GitHub Package.

3. **Where older versions of `ArchBoard` can be found right now (without changing the repo):**
   - **Pre-built `.exe` (last 30 days):** Observation 1.3 (`build-windows-exe.yml:87–92`) shows every non-skipped workflow run uploads a separate Actions Artifact named `ArchBoard-Windows-EXE` (containing `ArchBoard.exe`) with `retention-days: 30`. Unlike the `latest` Release (which is clobbered), each historical GitHub Actions run (`Actions` tab → `Build Windows EXE` → pick the run for commit `a9d9b25`, `2283e2d`, `33027c7`, `d547c12`, `55d0f16`, or `0c65b56` → **Artifacts** section) preserves its own downloadable `ArchBoard-Windows-EXE` ZIP for 30 days. *(Note: commits `81c0b1c` and `30c7f0b` contain `[skip ci]` in their messages per Observation 1.4, so they only changed `docs/` and did not trigger EXE builds.)*
   - **Source code / older than 30 days:** Observation 1.4 shows full Git commit history (9 commits on `main`) is preserved on GitHub (`Commits` history) and locally. Any older version can always be retrieved from Git (`git checkout <commit-sha>`) and either run from source (`python main.py`) or rebuilt into a portable `.exe` on Windows via `build_exe.bat` (Observation 1.3).

4. **Why `Deployments 3` (`github-pages`, `1 hour ago`) appears in the screenshot:**
   - Observation 1.4 shows commits `30c7f0b` (06:26 UTC) and `81c0b1c` (06:52 UTC) added `docs/index.html`, `privacy.html`, `terms.html`, and Google Search Console verification file for GitHub Pages (`docs/`), matching the `1 hour ago` timestamp (~07:52–08:41 UTC).

---

## 3. Caveats

- **Live GitHub API not queried:** This investigation was scoped strictly to the attached screenshot, local repository files, and local Git metadata. Actual remote GitHub Actions run statuses/artifact availability and remote GitHub Releases/tags metadata (e.g., whether all 7 non-`[skip ci]` commits passed CI and currently have live `ArchBoard-Windows-EXE` artifacts on GitHub) were not queried via `gh` API in this sub-task.
- **Remote `latest` tag not in local `.git`:** `git tag -l` locally is empty because the `latest` tag created remotely by `gh release create` has not been fetched into the local clone; no `git fetch` was run to keep the repository strictly read-only.
- **Artifacts require GitHub sign-in to download:** By GitHub platform behavior, downloading GitHub Actions artifacts (`ArchBoard-Windows-EXE`) via the web UI requires being logged into a GitHub account (whereas public GitHub Release assets can be downloaded anonymously).

---

## 4. Conclusion

1. **Screenshot explanation:**
   - **Releases (`1`)**: Shows the single rolling release `ArchBoard Latest (Windows .exe)` (truncated as `ArchBoard Latest (Windows ...`), tagged `latest` with green `Latest` badge and `yesterday` publication date. Because `.github/workflows/build-windows-exe.yml:99–108` overwrites `ArchBoard.exe` on tag `latest` using `--clobber`, previous `.exe` builds are **not** kept on the Releases page.
   - **Packages (`No packages published`)**: ArchBoard does not use GitHub Packages (a registry for Docker containers, npm, Maven, NuGet, RubyGems, etc.) — it distributes a standalone Windows `.exe` via Releases/Actions instead.
   - **Deployments (`3`, `github-pages`)**: Reflects the static OAuth/homepage site deployed from `docs/`.
2. **Where to find an older version before the latest:**
   - **Fastest (pre-built `.exe`, within 30 days):** Go to **GitHub Actions → `Build Windows EXE`** → select the workflow run corresponding to the desired older commit (e.g., `a9d9b25`, `2283e2d`, `33027c7`, `d547c12`, `55d0f16`, `0c65b56`; note `81c0b1c` & `30c7f0b` had `[skip ci]` and only touched `docs/`) → download the **`ArchBoard-Windows-EXE`** artifact (retained 30 days per line 92).
   - **Permanent (any age, source or local rebuild):** Browse **Commits** on `main` (or `git checkout <sha>`) to retrieve the exact source code and run `python main.py` or rebuild `dist\ArchBoard.exe` using `build_exe.bat`.
3. **Future improvement note (if the user wants older versions kept on Releases):** Currently, even pushing a `v*` tag triggers `build-windows-exe.yml` (line 6) but still overwrites `$tag = "latest"` (line 99). Updating the release step to create a versioned release whenever `github.ref_type == 'tag'` (using `github.ref_name`) would preserve versioned `.exe` releases permanently under **Releases**.

---

## 5. Verification Method

All observations can be independently verified with the following read-only checks:

1. **Re-inspect screenshot:** Open `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png` to confirm every UI label, count (`Releases 1`, `Deployments 3`, `Contributors 2`), `Packages` (`No packages published`), and timestamp (`yesterday`, `1 hour ago`).
2. **Verify workflow configuration:** Inspect `/home/antigravity/t2narch-hub/ArchBoard/.github/workflows/build-windows-exe.yml` lines 1–109 (specifically lines 3–10, 49–85, 87–92, 94–108).
3. **Verify absence of GitHub Packages config & version constant:**
   ```bash
   cd /home/antigravity/t2narch-hub/ArchBoard
   grep -rnE '(__version__|packages: write|ghcr\.io|docker|pypi|pyproject|setup\.py)' --exclude-dir=.venv --exclude-dir=.git --exclude-dir=.agents .
   ```
   Expected: only `./archboard/__init__.py:4:__version__ = "1.0.0"`.
4. **Verify local git state and commit history:**
   ```bash
   cd /home/antigravity/t2narch-hub/ArchBoard
   git status --short && git branch -a && git tag -l && git log -n 20 --decorate --format="%h | %ai | %an | %D | %s"
   ```
   Expected: clean tracked files (`?? .agents/` only), single branch `main`, empty local tag list, 9 commits from `0c65b56` to `7e39c4b`.
5. **Invalidation conditions:** Conclusions about artifact retention or rolling release overwrite would be invalidated if `.github/workflows/build-windows-exe.yml` is edited on GitHub or if repository-level Actions artifact retention settings override the 30-day workflow value to a shorter period.

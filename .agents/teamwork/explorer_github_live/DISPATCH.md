## 2026-12-19T08:43:44Z

From: 07218d0d137839855e72824ae4242903

You are `explorer_github_live`, a read-only Explorer investigating the live GitHub state of `t2narch-hub/ArchBoard` to accurately answer a user question about GitHub Releases, Packages, and retrieving older versions.

**Identity & Paths:**
- Working directory: `/home/antigravity/t2narch-hub/ArchBoard`
- Your state folder: `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live`
- Original user request (MUST READ FIRST): `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/ORIGINAL_REQUEST.md`
- Attached screenshot (also inspect as second verification): `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`

**Scope & Constraints:**
- Strictly READ-ONLY on both the local repository and GitHub (no edits, no creating/deleting releases, tags, issues, or files). Write your outputs ONLY in your state folder.
- Use the connected `gh` CLI (read-only commands/API queries).

**Objectives:**
1. Read `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/ORIGINAL_REQUEST.md` first.
2. Inspect `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png` via `view_file` to cross-verify what is shown in the screenshot.
3. Query live GitHub state for `t2narch-hub/ArchBoard` via `gh`:
   - Repository metadata (`gh repo view t2narch-hub/ArchBoard --json nameWithOwner,visibility,isPrivate,defaultBranchRef,url`)
   - All GitHub Releases (`gh release list -R t2narch-hub/ArchBoard` and `gh api repos/t2narch-hub/ArchBoard/releases`) — record every release's tag_name, name, published_at, created_at, target_commitish, body, and all assets (name, size, updated_at, browser_download_url).
   - All remote Git tags (`gh api repos/t2narch-hub/ArchBoard/tags`) — verify whether any version tags exist besides `latest`.
   - GitHub Packages (`gh api users/t2narch-hub/packages?package_type=container` and check npm/maven/rubygems/docker/nuget, or check if `gh api` returns packages or permission scope notes — document exact result!).
   - GitHub Actions workflow runs (`gh run list -R t2narch-hub/ArchBoard -L 20 --json databaseId,displayTitle,headSha,headBranch,status,conclusion,createdAt,updatedAt,url,workflowName,event,number`) — map recent commits (`7e39c4b`, `81c0b1c`, `30c7f0b`, `a9d9b25`, `2283e2d`, `33027c7`, and any earlier ones) to exact workflow run IDs, timestamps, statuses, and URLs!
   - GitHub Actions Artifacts (`gh api repos/t2narch-hub/ArchBoard/actions/artifacts?per_page=30`) — for each artifact, record: artifact id, name, size_in_bytes, created_at, expires_at, expired (true/false), workflow_run.id, workflow_run.head_sha, and archive_download_url. Verify which older versions currently have live, non-expired downloadable `.exe` artifacts!
   - Check repository Actions artifact retention settings if accessible (`gh api repos/t2narch-hub/ArchBoard/actions/permissions` or deduce from `expires_at - created_at`).

**Output & Completion Criteria:**
- Write a complete, exact, evidence-backed report (with tables of commits ↔ workflow runs ↔ artifacts ↔ exact URLs and `gh run download` commands) to `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live/handoff.md`.
- Send a concise completion message back to your parent orchestrator with a summary and the path to your `handoff.md`.

# BRIEFING — 2026-12-19T08:45:30Z

## Mission
Investigate live GitHub state of `t2narch-hub/ArchBoard` (metadata, Releases, tags, Packages, Actions workflow runs, Artifacts, retention) to produce an exact evidence-backed report answering how Releases/Packages work and where to retrieve older versions.

## 🔒 My Identity
- Archetype: Explorer (read-only)
- Roles: Investigation, Synthesis
- Working directory: `/home/antigravity/t2narch-hub/ArchBoard`
- State folder: `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live`
- Original parent: `07218d0d137839855e72824ae4242903`
- Milestone: Live GitHub state investigation for ArchBoard

## 🔒 Key Constraints
- Read-only investigation — do NOT implement or modify local repo or GitHub state
- Write outputs ONLY in `.agents/teamwork/explorer_github_live/`
- Use connected `gh` CLI (read-only commands/API queries only)

## Current Parent
- Conversation ID: `07218d0d137839855e72824ae4242903`
- Updated: not yet

## Investigation State
- **Explored paths**:
  - `ORIGINAL_REQUEST.md`
  - `/home/antigravity/upload/8587a32b-988e-4164-8dea-a192e4f213ed/image.png`
  - `.github/workflows/build-windows-exe.yml`
  - Live GitHub APIs via `gh` (repo, releases, tags, branches, commits, packages REST + GraphQL, workflows, runs, artifacts, deployments, permissions)
- **Key findings**:
  - Public repo `t2narch-hub/ArchBoard`, 1 branch (`main`), 9 total commits (`0c65b56`..`7e39c4b`).
  - Exactly 1 Release (`latest`, ID `487519766`): `ArchBoard.exe` updated `2026-12-19T07:28:15Z` from commit `7e39c4b`, while `published_at` stays `2026-12-18T07:14:11Z` ("yesterday" in UI) and Git tag `latest` still points to initial commit `0c65b56`.
  - 0 GitHub Packages published (confirmed via GraphQL `totalCount: 0` + screenshot; REST `/packages` endpoints return HTTP 403 `Resource not accessible by integration`).
  - 11 total workflow runs (8 `Build Windows EXE` + 3 `pages-build-deployment`) and 11 live, non-expired artifacts (8 `ArchBoard-Windows-EXE` with 30-day retention + 3 `github-pages` with 1-day retention).
  - Commits `81c0b1c` and `30c7f0b` had `[skip ci]` (GitHub Pages docs only), so no `.exe` was built for them; the immediate previous `.exe` before `7e39c4b` is commit `a9d9b25` (Run #7, ID `50276083969`, Artifact `17218300374`).
  - Exact artifact name is `ArchBoard-Windows-EXE` (case-sensitive).
- **Unexplored areas**: None within scope.

## Key Decisions Made
- Cross-verified Packages via GraphQL `repository.packages` after REST `/users/.../packages` returned HTTP 403.
- Inspected `.github/workflows/build-windows-exe.yml` to verify `retention-days: 30` and rolling-release overwrite mechanics.

## Artifact Index
- `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live/DISPATCH.md` — Dispatch log
- `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live/BRIEFING.md` — Persistent working memory
- `/home/antigravity/t2narch-hub/ArchBoard/.agents/teamwork/explorer_github_live/handoff.md` — Final 5-component live GitHub investigation report

# STATE handoff: sr-drawing-pack (final, 2026-12-11) -- Claude Code
Archived-form handoff (the state-files gate blocks a top-level STATE-*.md on main). Trunk state: STATE.md. Why: docs/DECISIONS.md (ADR-083 to ADR-118).

## What is built
- SR Drawing add-in (`SRDrawing/`): one button on SR Tools, our own engine only (ADR-072). Engine on exact lines (ADR-083), BOM per N4 (ADR-088), first package (ADR-085), editor, Open from vault (ADR-112), Save to vault only via `scad_addin_save` (ADR-107).
- Engine release v0.1.0, tagged 2026-12-11 on 357c6f0, tarball sha256 36553fff97f901977ba866aa38cd65011d3029aeed411dc522584491a6008168. VERSION is 0.1.1-dev. IAP installs a pinned release, never a copy (ADR-103, ADR-115, docs/engine/RELEASE.md). JSON CLI: `SRDrawing/engine_cli.py`.
- ADR-118 speed-up and ADR-116 arc direction done; engine DXF off by default (ADR-077 amended, IAP PR 111).
- Workstation core ef09429 applied (PR 113): state gates, no-claude-md check, core version in STATE `Last_Cleanup`.

## In flight
- Nothing open. No feature branch work. Hand-over schema v2, RPC contracts, v0.1.0 tag are frozen: do not change.

## Not built (also in BACKLOG)
- New Rev control, rev-marker tool, notes per sheet, leader snapping (ADR-098/099/100).
- ADR-108 Phase 2: 3D explode window in the desktop editor (explode file format fixed, BACKLOG 2026-12-11). Phase 3 follows.
- Views-only DXF removal: waits on Dan (U6).
- Stamp vs redraw at release: does a PDF made at save get its final rev and approver by stamping, or by re-export? Open (Question V1).
- engine_cli `apply` and `redraw` not built. Section-view cut-line editor tool needs Dan's OK (ADR-117).
- Timings: re-time AOI, RTR V2, FH-200 on Dan's PC after ADR-116/118 (RENDER-LOG).

## Open questions
- V1 stamp vs redraw (above). U6 views-only DXF (Dan). Question_Counter is V1 (next free; U IDs used up; IAP side also uses V-series, so agree one range with the project coordinator).
- Branch deletes need Dan's yes: origin/claude/project-thread-bfgkq3 (coordinator unsure it is merged), origin/claude/project-thread-muusyd (PR 109 merged), origin/pr-104, claude/iap-drift-fixes (PR 111 merged, local). Local scratch worktrees `Projects\_scratch\srdp-*` and `sr-drawing-pack-wscore`. Gitleaks files from the template not added (C1). Integration branch feat/claude/drawing-pack is behind main; refresh is a fast-forward Dan or the coordinator pushes (agent push was blocked). Keep that branch.
- 75 old STATE-*.md in archives/ left as history.

## How to run
- Repo check (what CI runs): `python tools/check.py` from the repo root.
- Full pytest needs `HBCAD_ROOT` set to a handbuilt-cad clone (not set on the work PC, so full pytest was not run here).
- State lint: `python <workstation>/scripts/state/state_lint.py --repo .`; rules sync: `rules_sync.py --repo . --check`.
- Engine: `python SRDrawing/engine_cli.py` (see docs/engine/RELEASE.md). Add-in install: skills/fusion-addin-install.
- Work PC clone: `C:\Users\Administrator\Projects\active\sr-drawing-pack`. Merges: merge commit; integration branch never deleted.
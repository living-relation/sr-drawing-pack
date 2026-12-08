# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-7dzlc1
Last_Verified_SHA: e973914
Updated: 2026-12-08 -- Claude Code (SparkCAD project thread "Connect Save to vault to sparkCAD")

## Current Goal
- Objective: Save to vault's Part type list is sparkCAD's own list and sparkCAD sets it on the item (ADR-109,
  IAP migration 0214); the run writes the F3D archive and every save sends it (ADR-110, P10a); "Open from vault"
  in the editor checks a sparkCAD drawing out back into the editor (ADR-112, T4a, IAP migration 0215).
- Spec_Ref: docs/DECISIONS.md ADR-107, ADR-109, ADR-110, ADR-112; SPEC lifecycle steps 6 and 9

## Active Blocker
- Status: WAITING
- Detail: the IAP PRs with migrations 0214 and 0215 must be merged into dev by Daniel and applied on staging before
  the FH-200 end-to-end test.

## Next Single Step
- [NEXT] FH-200 on staging: save with a picked Part type, Open from vault, save back; screenshot sparkCAD; then
  archive this file and merge.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-112

# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-7dzlc1
Last_Verified_SHA: e973914
Updated: 2026-12-08 -- Claude Code (SparkCAD project thread "Connect Save to vault to sparkCAD")

## Current Goal
- Objective: Save to vault's Part type list is sparkCAD's own list (live, cached offline), the pick rides in the
  hand-over record and sparkCAD sets it on the item (ADR-109, IAP migration 0212); the run writes the F3D
  archive and every save sends it (ADR-110, P10a).
- Spec_Ref: docs/DECISIONS.md ADR-092, ADR-107, ADR-109; SPEC lifecycle step 6

## Active Blocker
- Status: WAITING
- Detail: the IAP PR with migration 0212 must be merged into dev by Daniel and applied on staging before the
  FH-200 end-to-end test.

## Next Single Step
- [NEXT] FH-200 save on staging with a picked Part type; screenshot sparkCAD's checklist; then archive and merge.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-110

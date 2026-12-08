# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-7dzlc1
Last_Verified_SHA: ef596d3
Updated: 2026-12-08 -- Claude Code (SparkCAD project thread "Connect Save to vault to sparkCAD")

## Current Goal
- Objective: Save to vault and part numbers talk to the IAP sparkCAD vault (ADR-107): platform login,
  scad_reserve_numbers, scad_addin_save (IAP migration 0211, IAP PR #211), file service, check-in.
- Spec_Ref: docs/DECISIONS.md ADR-102, ADR-103, ADR-107; SPEC lifecycle step 6

## Active Blocker
- Status: WAITING
- Detail: IAP PR #211 (migration 0211) must be merged into dev by Daniel and applied on staging before the
  end-to-end test.

## Next Single Step
- [NEXT] End-to-end Save to vault on staging with FH-200 through HttpVault, screenshots of the item in sparkCAD,
  then archive this file and merge.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-107

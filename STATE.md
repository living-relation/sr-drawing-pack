# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: d8fbb72
Updated: 2026-12-21 -- Claude Code: cleanup, status and backlog matched to what is merged

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault guesses the part type and browses for files (ADR-162).
- Not on main yet: the new editor screen (ADR-163, integration branch) and one template with HB, rev letters also skip Q (PR #198).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-163; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Fusion checks wait for Fusion and the drawing editor to be closed on the work PC. Part types: Daniel's answer to E8 is open.

## Next Single Step
- [NEXT] On the work PC, once Fusion is free: load the newest version, then run the Fusion-button test on staging (FH-200: SR Drawing,
  edit, Save to vault, submit, approve with Daniel's own login (ADR-151), check the Rev A stamp), with screenshots.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-163 (editor screen)
- Last_Cleanup: 2026-12-21 @ d8fbb72; workstation-core template_id da07757c9623
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: E9

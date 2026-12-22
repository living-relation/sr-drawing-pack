# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9afa4c8
Updated: 2026-12-22 -- Claude Code: clicking SR Drawing opens the drawing a design already has and keeps unsaved work (ADR-173); slow views are drawn in the background and there is a Detail view tool (ADR-176); holes and detail views read faster (ADR-175)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main (PR 210): sharp details (ADR-165), smaller centre marks (ADR-167), inch block for printed parts (ADR-168), one universal Part with a process note (ADR-166), SR Drawing renames the Fusion design and the engineer approves (ADR-169), a last version check as Fusion closes (ADR-159). Work branch: ADR-172, a click opens the design's existing drawing (ADR-173), holes and details read faster (ADR-175). Slow views are drawn in the background and there is a Detail view tool (ADR-176).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-176; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Fusion checks wait for Fusion and the drawing editor to be closed on the work PC. sparkCAD's half of ADR-166 (IAP migration 0231) is being built.

## Next Single Step
- [NEXT] On the work PC, once Fusion is free: load the newest version, then run the Fusion-button test on staging (FH-200: SR Drawing,
  edit, Save to vault, submit, approve with Daniel's own login (ADR-151), check the Rev A stamp), with screenshots.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-176 (background views, Detail tool), ADR-175 (speed), ADR-174 (imported parts once, Fusion stays awake), ADR-173 (existing drawing), ADR-172 (tapped holes, hidden parts), ADR-170 (a save opens sparkCAD), ADR-169 (rename in Fusion), ADR-168 (inch block for printed parts)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id da07757c9623
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y8

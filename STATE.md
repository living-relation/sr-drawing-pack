# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: f8e66b5
Updated: 2026-12-22 -- Claude Code: the editor arranges views (snap, line up, several at once, other sheets, ADR-177), has numbered notes per sheet with flags (ADR-180); the first save writes rev A and initials (ADR-179); outlines are heavy and first views spread out (ADR-181, 182); New rev asks sparkCAD (ADR-178)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main (PR 210): sharp details (ADR-165), smaller centre marks (ADR-167), inch block for printed parts (ADR-168), one universal Part with a process note (ADR-166), SR Drawing renames the Fusion design and the engineer approves (ADR-169), a last version check as Fusion closes (ADR-159). Work branch: ADR-172, a click opens the design's existing drawing (ADR-173), holes and details read faster (ADR-175). Slow views are drawn in the background and there is a Detail view tool (ADR-176).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-182; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Fusion checks wait for Fusion and the drawing editor to be closed on the work PC.

## Next Single Step
- [NEXT] On the work PC with the newest version: Rev B of the test fuel hanger (ASY-0007, hole already cut): SR Drawing opens the
  existing drawing, Update views, New rev, rev marker, Save to vault, submit, approve, check the Rev B stamp.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-182 (layout, balloons), ADR-181 (outline), ADR-180 (notes per sheet), ADR-179 (first save), ADR-178 (New rev asks sparkCAD), ADR-177 (arranging), ADR-176 (background views, Detail tool), ADR-175 (speed), ADR-174 (imported parts once, Fusion stays awake), ADR-173 (existing drawing), ADR-172 (tapped holes, hidden parts), ADR-170 (a save opens sparkCAD), ADR-169 (rename in Fusion), ADR-168 (inch block for printed parts)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id da07757c9623
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y8

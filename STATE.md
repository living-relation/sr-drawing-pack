# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: b759461
Updated: 2026-12-22 -- Claude Code: the editor arranges views (snap, line up, several at once, other sheets, ADR-177), has numbered notes per sheet with flags (ADR-180); the first save writes rev A and initials (ADR-179); outlines are heavy and first views spread out (ADR-181, 182); New rev asks sparkCAD (ADR-178); design review pass and a From vault list (ADR-185); Save to vault also saves the made parts inside an assembly's file (ADR-184); one selection, own text and tolerances on callouts, checks that see the sheet (ADR-190); a drawing-only change keeps its rev and releases as A.01, and a started rev can be removed (ADR-191)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main (PR 210): sharp details (ADR-165), smaller centre marks (ADR-167), inch block for printed parts (ADR-168), one universal Part with a process note (ADR-166), SR Drawing renames the Fusion design and the engineer approves (ADR-169), a last version check as Fusion closes (ADR-159). Work branch: ADR-172, a click opens the design's existing drawing (ADR-173), holes and details read faster (ADR-175). Slow views are drawn in the background and there is a Detail view tool (ADR-176). Balloons can be put on section and detail views (ADR-188).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-200; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] The owner tries the released editor in work Fusion (ADR-197 and ADR-198 checked there on 2026-12-22); then the BACKLOG items marked Next.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-200 (Save to vault sends a print of the model), ADR-199 (tools end cleanly, Undo shows the change), ADR-198 (near outline never pulled back), ADR-197 (Fusion asks to save after a number is written), ADR-196 (screw behind never hides an outline, lost part number), ADR-195 (window opens at once, one line for all names), ADR-194 (round boss foot edge, long material names, welded hint), ADR-193 (round sides whole on every graphics card), ADR-192 (double-click goes to free room), ADR-191 (drawing-only change keeps its rev), ADR-190 (one selection, own text, sheet checks), ADR-189 (detail speed), ADR-188 (balloons on sections and details), ADR-187 (one install guide, first-run messages), ADR-186 (views drawn within free memory), ADR-185 (design review, From vault list), ADR-184 (parts inside a file), ADR-183 (overall sizes follow the model), ADR-182 (layout, balloons), ADR-181 (outline), ADR-180 (notes per sheet), ADR-179 (first save), ADR-178 (New rev asks sparkCAD), ADR-177 (arranging), ADR-176 (background views, Detail tool), ADR-175 (speed), ADR-174 (imported parts once, Fusion stays awake), ADR-173 (existing drawing), ADR-172 (tapped holes, hidden parts)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 9679a8203ab2
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y8

# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: b759461
Updated: 2026-12-22 -- Claude Code: a complete first assembly sheet (ADR-201), a check-out before a save (ADR-202), a vault model locked in Fusion until it is checked out (ADR-203)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging.
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, engineer approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging, notes, first save, New rev, From vault list, made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191). Work branch: check out first, in Save to vault and in Fusion (ADR-202, 203).
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-203; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] The owner tries the released editor in work Fusion (ADR-197 and ADR-198 checked there on 2026-12-22); then the BACKLOG items marked Next.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-203 (Fusion stops edits and saves on a model that is not checked out), ADR-202 (Save to vault needs the part checked out first), ADR-201 (complete first assembly sheet: exploded view, hardware rows, materials)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 13546f8b1360
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y8

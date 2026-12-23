# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 9b9c85e
Updated: 2026-12-23 -- Claude Code: thread symbols (ADR-235), leader arrowheads and flat bar (ADR-239), title block text (ADR-241), Checks: missing sizes, numbers, small steps (ADR-234, 238, 240); threads and flat bar read in work Fusion (ADR-243). Before: engine v0.2.1 released, split keeps part numbers (ADR-214)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.0 on staging; v0.2.2 is the next pin (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); all to ADR-245.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-245; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] The thread test plate gets a second look in work Fusion, then v0.2.2 goes to main (the go-live thread). Then the owner tries the released editor in work Fusion (ADR-197 and ADR-198 checked there on 2026-12-22); then the BACKLOG items marked Next.

## Pointers
- Backlog: BACKLOG.md (the split makes one file per imported part, passed in work Fusion, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-244 (a view for holes from below), ADR-245 (thread symbols know the cut plane and the start side), ADR-242 (planner check before a release)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 9ea6abc3763f
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113)
- Question_Counter: Y8

# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
<<<<<<< HEAD
Last_Verified_SHA: f0c4cc6
Updated: 2026-12-25 -- Claude Code: release 1 is on main since 4:09 AM ET. On the integration branch for release 2: a process prints once picked, nothing is assumed (301); handbuilt-cad's view and hole rules (304); Undo of a Rebuild brings the exploded view back, balloons keep off parts (123, 131)
=======
Last_Verified_SHA: d963d02
Updated: 2026-12-25 -- Claude Code: release 1 (parts, BOM, sizes from the model) is on main since 4:09 AM ET. For release 2: a process prints once picked, nothing assumed (301); sheet metal and weld lines only from the model or engineer (313); handbuilt-cad's view and hole rules (304)
>>>>>>> origin/feat/claude/drawing-pack

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); every decision in the file up to ADR-317.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-317; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] Release 2 (vault and shop files): ADR-301, 304, 311, 313, 318 to 320, 322 to 324, in the same hour as the vault update they need, after one look in work Fusion. ADR-325 only once the vault can say which numbers it gave out.

## Pointers
- Backlog: BACKLOG.md (SR Fastener's hole reading passed in work Fusion, ADR-299, 300, 312; the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-313 (sheet metal and welds from the model), ADR-304 (a bent part's holes on the flat pattern only), ADR-301 (nothing assumed)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/flat-hole-words-1224 (held, BACKLOG); claude/project-thread-suylj3 (in use for release 2).
- Question_Counter: Y8

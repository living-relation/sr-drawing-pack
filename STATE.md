# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: d81b8e0
Updated: 2026-12-25 -- Claude Code: for release 2: no guesses (301), view only (303), HB (304, 305, 308, 309, 320, 323, 324, 326 to 329), shop files (311), welds (313), steps (314), shared numbers, BOM too (322), Rebuild, balloons (131, 205, 292, 298), one rev (318, 319), lighter big views (186)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); every decision in the file up to ADR-317 but ADR-311.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-317, ADR-325 (numbers of another vault; Checks name a copy), with ADR-311 (shop files made from the model in the same save, release 2; making them leaves a just saved design unmarked); SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] Release 2 (vault and shop files), in the same hour as the vault update it needs, after one look in work Fusion (what to see: BACKLOG; after a Rebuild, views stand apart and new parts have a balloon; a new assembly's first save goes through, ADR-298; a released rev is no draft, ADR-306).

## Pointers
- Backlog: BACKLOG.md (SR Fastener's hole reading passed in work Fusion, ADR-299, 300, 312; the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-338 (From vault opens the last checked-in version, for release 3), ADR-329 (flat pattern leaders and radii), ADR-328 (an angled-face view stays whole after a change)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/flat-hole-words-1224 (held, BACKLOG); claude/project-thread-suylj3 (in use for release 2).
- Question_Counter: Y8

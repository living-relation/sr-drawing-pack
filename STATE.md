# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 105f35e
Updated: 2026-12-25 -- Claude Code: on main: to ADR-285, 288 to 290, 293, 295, 297, 302, 306, 307. Integration branch: Rebuild (ADR-298), bought parts and big assemblies (291, 292), one number, two parts (310), one BOM rule, one row per sub-assembly (316, 317), no blank description (296), typed decimals per feature and a tolerance box on every size (295), several steps for one part (314), nothing about what goes into a hole (315). Coming: HB rules 21c, 21d, 80, 81

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); all to ADR-285, 288 to 290.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-317, with ADR-311 (shop files made from the model in the same save, release 2); SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] Release 1 (parts and BOM) from the integration branch after its own look in work Fusion: ADR-291, 292, 296, 310, the one BOM maker, the Rebuild button, fastener holes and the built updates (ADR-295, 314, 315; ADR-301, 313 in the release after). The ADR-295 look passed 2026-12-24.

## Pointers
- Backlog: BACKLOG.md (SR Fastener's hole reading passed in work Fusion, ADR-299, 300, 312; the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-315 (a hole is just a hole), ADR-314 (several steps for one part), ADR-317 (one place decides what a BOM row is)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/flat-hole-words-1224 (held, BACKLOG).
- Question_Counter: Y8

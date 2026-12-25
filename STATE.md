# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: fc65743
Updated: 2026-12-24 -- Claude Code: on main: all to ADR-285, ADR-288. On the integration branch: ADR-289, 290, BOM and approval date (ADR-293, 297, 306, 307), sizes with the decimals typed in Fusion (ADR-295), Rebuild (ADR-298), no sizes on 3D views (ADR-302), shop files made with the STEP (ADR-311). Coming: handbuilt-cad's rules 21c, 21d, 80, 81 (they replace the held ADR-286, ADR-287).

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); all to ADR-285, 288 to 290.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-311; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] One point again in work Fusion: a hole depth Fusion filled in by itself (ADR-295). Everything else passed there; then the release. HOLD: nothing with ADR-295 goes to main before it. After it: five built updates (ADR-295, 301, 313 to 315), one pull request each.

## Pointers
- Backlog: BACKLOG.md (the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-311 (shop files made from the model in the same save), ADR-307 (typed maker's number in the record), ADR-306 (DATE is the approval date)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/slant-views-1224 and living-relation/flat-hole-words-1224 (held, BACKLOG).
- Question_Counter: Y8

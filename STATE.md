# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: 2dba755
Updated: 2026-12-24 -- Claude Code: on main: all to ADR-285, and ADR-288 to 290 (THRU only on holes that go through, nothing on the title block goes to the vault, Update views tidies up). Held for handbuilt-cad's final rules 21c and 81, not on the integration branch: views straight into slanted holes (ADR-286), flat pattern hole words (ADR-287). SR Fastener reads the whole hole, notes the order of washers, closest PEM size (ADR-298 to 300). Open questions: none.

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); all to ADR-285, 288 to 290.
- Spec_Ref: docs/DECISIONS.md ADR-083 to ADR-290; SparkCAD system map (Build plan, Phase 1)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] v0.2.2 is on main. The owner tries the released editor in work Fusion (ADR-197 and ADR-198 checked there on 2026-12-22); then the BACKLOG items marked Next.

## Pointers
- Backlog: BACKLOG.md (the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-300 (closest PEM size), ADR-290 (Update views leaves no second callout), ADR-289 (overlaps stop Save to vault; initials only)
- Last_Cleanup: 2026-12-21 @ df5795b; workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/slant-views-1224 and living-relation/flat-hole-words-1224 (held, BACKLOG). Left over: merged branch living-relation/project-thread-eiw1nu (PR 354, all of it is in the integration branch); its delete was blocked, harmless.
- Question_Counter: Y8

# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: main (integration branch feat/claude/drawing-pack, ADR-113)
Last_Verified_SHA: af937a2
Updated: 2026-12-26 -- Claude Code: vault rules (334); a copy is a new part (337); every save confirms its data (339); exploded balloons (343, 345), moved views fit (298, 332); duplicates (342); typed number of another file, a description stays in its own file (344); parts list reads down (346)

## Current Goal
- Objective: SparkCAD Phase 1 "drawings look right": SR Drawing makes the first package (ADR-085) on exact lines (ADR-083),
  BOM per ADR-088, proven on the ADR-080 set. One engine, add-in and editor here (ADR-104); the IAP vault is the only vault
  (ADR-102, ADR-107) and runs a pinned engine release (ADR-103), v0.2.2 on staging since 2026-12-23 (a server refuses v0.2.1, ADR-242).
- On main: sheet metal, part Dimensions and weldment drawings from the HB template (ADR-158, 160, 161), SR Tools updates itself
  when Fusion closes (ADR-159), Save to vault browses for files (ADR-162), the new editor screen (ADR-163), one template with HB (ADR-164).
- Also on main: sharp details, one universal Part, approval (ADR-165 to 169); a click opens the existing drawing (ADR-173);
  arranging to made parts inside a file (ADR-177 to 185); own text, drawing-only revs (ADR-190, 191); a full first assembly sheet, check-out first (ADR-201 to 203); logo lock, balloons, numbers, tolerances (ADR-204 to 208); every decision in the file up to ADR-317 but ADR-311.
- Spec_Ref: docs/DECISIONS.md (short list and the entries in full; full texts of the list: docs/DECISIONS-ARCHIVE.md, one entry at a time); newest: ADR-344 (a typed number that another file has)

## Active Blocker
- Status: NONE
- Detail: Released on staging with real saves from Fusion: fuel hanger ASY-0007 (Rev B), its flange PRT-0036 and strut PRT-0037, sheet metal PRT-0040, weldment ASY-0008 (A.01), printed part PRT-0047 (A.02).

## Next Single Step
- [NEXT] Release 3: with sparkCAD's half of the vault rules on the test server (step 0321), look in work Fusion at who sees which version (ADR-338, five points in BACKLOG) and at a new process on a released cut part (ADR-335). The rest passed on af937a2.
- [NEXT] With vault step 0324 there: try the stop for an unchanged copy (ADR-342). It does not hold release 3.

## Pointers
- Backlog: BACKLOG.md (SR Fastener's hole reading passed in work Fusion, ADR-299, 300, 312; the split makes one file per imported part, passed in work Fusion, and saves the design after it, ADR-214)
- Branch_States: generated
- Latest_ADR: ADR-346 (the parts list reads down on every sheet), ADR-345 (balloons make room), ADR-344 (a typed number that another file has)
- Last_Cleanup: 2026-12-26 @ 0074822 (AGENTS, rules, SPEC, BACKLOG, DECISIONS); workstation-core template_id 7b63200b7814
- Kept_Branches: feat/claude/drawing-pack (integration branch, ADR-113); living-relation/flat-hole-words-1224 (held, BACKLOG); claude/project-thread-suylj3 (in use).
- Question_Counter: Y8

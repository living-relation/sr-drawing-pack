# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: living-relation/project-thread-cx4skq
Last_Verified_SHA: 1d309c1
Updated: 2026-12-22 -- Claude Code: an old number in a part's name is told to sparkCAD when the part takes its vault number (ADR-217); stand-in tests only

## Current Goal
- Objective: sparkCAD finds a part by the number it had before (IAP "OLDNUMBERS"); SR Drawing reports that old number by itself.
- Spec_Ref: docs/DECISIONS.md ADR-217, ADR-174; docs/SPEC.md step 2

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After the IAP old-numbers change is on staging, try it from Fusion with a made-up part (BACKLOG, ADR-217).

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-217 (old numbers go to sparkCAD)

# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-vtliso
Last_Verified_SHA: none
Updated: 2026-12-12 -- Claude Code (exploded views thread)

## Current Goal
- Objective: ADR-108 Phase 3 (Daniel W1a): exploded views on the drawing sheet from sparkCAD's planner, smart
  explode lines (Simple / All / Off), hand-drawn explode lines kept over a redraw; asmplan deleted.
- Spec_Ref: docs/DECISIONS.md ADR-121 (builds ADR-108, ADR-111); SPEC "Exploded views on sheets"

## Active Blocker
- Status: OPEN
- Detail: W4 (Daniel): how the private IAP planner script reaches an engineer's PC (repo is public). Until then the
  editor reads SRDP_EXPLODE_PLANNER or <engine cache>/explode-planner.js; build with tools/explode_bundle/build.sh.

## Next Single Step
- [NEXT] Open the PR into feat/claude/drawing-pack with the FH-200, AOI, RTR V2 renders; then build what W4 picks.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md (2026-12-12 ADR-121 lines)
- Latest_ADR: ADR-121

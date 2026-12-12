# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-vtliso
Last_Verified_SHA: none
Updated: 2026-12-12 -- Claude Code (exploded views thread)

## Current Goal
- Objective: ADR-108 Phase 3 (Daniel W1a): exploded views on the drawing sheet from sparkCAD's planner, smart
  explode lines (Simple / All / Off), hand-drawn explode lines kept over a redraw; asmplan deleted.
- Spec_Ref: docs/DECISIONS.md ADR-123 (builds ADR-108, ADR-111); SPEC "Exploded views on sheets"

## Active Blocker
- Status: NONE
- Detail: W4a (Daniel 2026-12-12: planner not private): built copy committed in drawing_editor/static, rebuilt with
  tools/explode_bundle/build.sh; IAP deploy check compares its sha256s with sparkCAD's planner files.

## Next Single Step
- [NEXT] Daniel merges PR #120 into feat/claude/drawing-pack (merge commit); IAP deploy-check commit on feat/claude/sparkcad.

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md (2026-12-12 ADR-123 lines)
- Latest_ADR: ADR-123

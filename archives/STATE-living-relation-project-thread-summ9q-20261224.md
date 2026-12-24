# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: living-relation/project-thread-summ9q
Last_Verified_SHA: 4426eb4
Updated: 2026-12-24 -- Claude Code: SR Fastener reads the whole hole, step 1 of 4

## Current Goal
- Objective: SR Fastener picks the right size and seat wherever the engineer picks on a hole. One small PR per step,
  tested before the next: 1 the hole pick; 2 the washer note, and sizes read from a picked screw head; 3 the closest PEM size; 4 the nut on stacked parts, only if work Fusion shows a fault.
- Rules: stacking results stay as they are (tests/addins/srfastener/test_stacks_unchanged.py); screw length stays manual; a hand-picked size is never overwritten; SR Fastener only.
- Spec_Ref: docs/DECISIONS.md

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Finish step 1 and its tests, then its PR into feat/claude/drawing-pack.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-286

# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: fix/sheet-python-srexport
Last_Verified_SHA: 3eb8abf
Updated: 2026-11-30 -- SR Drawing live-test fixes (STE-32)

## Current Goal
- Objective: SR Drawing's sheet build and editor start use a real Python (SRDRAWING_PYTHON, Fusion's Python folder, PATH), never Fusion360.exe; SR Export found in the sibling clone or Fusion's AddIns folder so bom.json is written; DRAFT note shown once.
- Spec_Ref: ADR-072

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] Retest on DansPC: one click opens the editor; bom.json written.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-072
- Question_Counter: F5

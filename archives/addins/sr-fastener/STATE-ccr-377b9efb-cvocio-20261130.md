# STATE (max 30 lines, overwrite only)
Repo: sr-fastener
Branch: ccr-377b9efb-cvocio
Last_Verified_SHA: none (live desktop smoke not run yet)
Updated: 2026-11-30 -- Claude Code

## Current Goal
- Objective: place() on 4 holes of a linked component gives 4 screws, 4 joints, one screw per hole, no notes.
- Spec_Ref: bug report 2026-11-25 (RTR v2 build, Fusion 2706.1.17)

## Root cause
- design.allComponents also lists components inside linked (referenced) designs. _find_component() returned an
  SR screw owned by the linked file when it held the same part number, and addExistingComponent() cannot add
  that here (cloud Fusion 2026-11-30: "add operation failed"). Washers and nuts had no match there, so they worked.
- Cloud Fusion checks (TypeScript port of join): plain body, sub-component and linked plate with no prior screw all
  gave 4/4. Linked plate holding a same-PN screw: add fails. Own-components-only lookup: 4/4, 4 holes.
- Not yet proven on desktop 2706.1.17 (whether it throws there or misplaces as reported).

## Fix
- _find_component() skips components whose parentDesign is not this design (_owned_by).
- place_stack() notes any part that ends off its hole (check_targets), so a shared hole is never silent.
- Tests: tests/test_place_reuse.py. Live: dev/fusion_smoke.py bolt_circle() (plain, sub-component, linked).

## Active Blocker
- Status: OPEN
- Detail: live desktop run needs the owner's PC under the fusion-desktop lock: main(linked_folder_id=<scratch folder id>).

## Next Single Step
- [NEXT] Owner runs the desktop smoke: main(linked_folder_id=<Dan/Personal folder id>); if it passes, rev7 sr_place.py can call place() directly.

## Pointers
- Backlog: BACKLOG.md

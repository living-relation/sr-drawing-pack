# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: main
Last_Verified_SHA: 3bc0a49
Updated: 2026-11-30 -- Claude (claude.ai chat, SR Drawing Pack project), streams S1-S4 merged; cleanup

## Current Goal
- Objective: Design lifecycle (SPEC steps 1-9) build: S1 add-in (#51), S2 engine (#53), S3 editor (#52), integration (#55) and vault V1 (EasyPDM #5) are merged. Next: Daniel clicks the 3 add-in dialogs live, answers the open questions, then vault V2 package upload.
- Spec_Ref: docs/SPEC.md#design-lifecycle-steps-1-9-proposal-2026-11-30-daniel-approves-before-build

## Active Blocker
- Status: BLOCKED
- Detail: waiting on Daniel: F1 draft file naming, F2 sheet 2+ SCALE box, F3 wireframe vs ADR-033, E7 editor window, E8 DXF content, E9 AP214 STEP (full text: BACKLOG 2026-11-30 "open questions"). Vault D9, D10 in the EasyPDM fork.

## Next Single Step
- [NEXT] Record Daniel's answers to F1-F3 and E7-E9 as ADRs, then strengthen the golden test (tests/test_xq_golden.py) so stray lines and fake circles fail it.

## Pointers
- Branch_States: generated (state_manager.py branches)
- Backlog: BACKLOG.md
- Latest_ADR: ADR-075
- Last_Cleanup: 2026-11-30 @ 3bc0a49
- Question_Counter: G5

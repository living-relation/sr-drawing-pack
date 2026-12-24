# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: living-relation/project-thread-90ewmy (base feat/claude/drawing-pack, on top of living-relation/project-thread-ycj8q2)
Last_Verified_SHA: 9069a4a
Updated: 2026-12-24 -- Claude Code: PR 375 is open; the vault's call is built (IAP branch agent/view-from-vault, step 0297) and handed to the joined IAP pull request.

## Current Goal
- Objective: Open from vault opens the drawing, the Fusion model, or both; view only unless it is checked out first (ADR-303).
- Spec_Ref: docs/DECISIONS.md ADR-303, docs/SPEC.md step 9

## Active Blocker
- Status: BLOCKED
- Detail: goes in after the Rebuild pull request (377, already merged into this branch) and the release freeze; the work Fusion try needs step 0297 on the test server and the Fusion lock.

## Next Single Step
- [NEXT] Try it in work Fusion with a new design: an older version opened by script, a save right after a save (does Fusion's newest-version number lag?), the close prompt, Save As. Then merge.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-303 (view only)
- Question_Counter: Y8

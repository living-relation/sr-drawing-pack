# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: living-relation/project-thread-90ewmy (base feat/claude/drawing-pack, on top of living-relation/project-thread-ycj8q2)
Last_Verified_SHA: 4a66b23
Updated: 2026-12-24 -- Claude Code: PR 375 is open; the vault's call is built (IAP branch agent/view-from-vault, step 0297) and handed to the joined IAP pull request.

## Current Goal
- Objective: Open from vault opens the drawing, the Fusion model, or both; view only unless it is checked out first (ADR-303).
- Spec_Ref: docs/DECISIONS.md ADR-303, docs/SPEC.md step 9

## Active Blocker
- Status: BLOCKED
- Detail: waits for go-live to say release 1 (with Rebuild, 377) is out; this one is in release 2. The Fusion look needs sparkCAD step 0297 on the test server.

## Next Single Step
- [NEXT] When release 1 is out, bring in the integration branch; give "Prepare sparkCAD go-live" the 8 points in BACKLOG (ADR-303) for its shared Fusion look; merge after it.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-303 (view only)
- Question_Counter: Y8

# STATE (max 30 lines, overwrite only)
Repo: sr-drawing-pack
Branch: claude/project-thread-rdv8jw (PR into feat/claude/drawing-pack, ADR-113)
Updated: 2026-12-12 -- Claude Code (X1a thread), ADR-128

## Current Goal
- Objective: only sparkCAD Engineers edit in the drawing editor (Daniel X1a). Sign in once (Fusion hands its sign-in
  to the editor), memory only, ends when the app closes or sign_in_hours (vault.json, default 12) pass.
- Spec_Ref: docs/DECISIONS.md ADR-128; docs/SPEC.md step 4

## Active Blocker
- Status: NONE
- Detail: live Read-only check on staging waits on Daniel's OK to recreate the staging Read-only test login (deleted
  in the V2b cleanup). Engineer, wrong password, Fusion hand-over and the 12 h limit passed live on staging.

## Next Single Step
- [NEXT] After Daniel's OK: recreate the staging Read-only test login, rerun the live check, add the view-only shots.

## Pointers
- Latest_ADR: ADR-128
- Question_Counter: V1

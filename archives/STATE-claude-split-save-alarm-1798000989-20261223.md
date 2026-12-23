# STATE (max 30 lines, overwrite only)
Repo: sr-tools (was sr-drawing-pack)
Branch: claude/split-save-alarm-1798000989
Last_Verified_SHA: 30171ac
Updated: 2026-12-23 -- Claude Code: two faults of the one-question split found in work Fusion and fixed (ADR-214)

## Current Goal
- Objective: the split of inside parts works at a real SR Drawing start: no false save warning, and each new file keeps its part's number and description.
- Spec_Ref: docs/DECISIONS.md ADR-214, ADR-219, ADR-232

## Active Blocker
- Status: NONE
- Detail: none

## Next Single Step
- [NEXT] After this PR is in the integration branch, "Prepare sparkCAD go-live" merges its batch to main; the release check goes on from there.

## Pointers
- Backlog: BACKLOG.md
- Branch_States: generated
- Latest_ADR: ADR-214 (split of inside parts)

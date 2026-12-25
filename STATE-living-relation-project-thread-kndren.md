# STATE (max 30 lines, overwrite only)
Repo: sr-tools
Branch: living-relation/project-thread-kndren
Last_Verified_SHA: 7ddf305
Updated: 2026-12-24 -- Claude Code: level with the integration branch after PR 380; holds the Rebuild branch (PR 377, 2a50546) because it builds on it

## Current Goal
- Objective: a drawing's own parts list has one row and one balloon for every sub-assembly that is its own file; older drawings change over in a window after a Rebuild
- Spec_Ref: docs/DECISIONS.md ADR-317; docs/SPEC.md BOM

## Active Blocker
- Status: BLOCKED
- Detail: PR 377 (Rebuild) has to be in the integration branch first; no pull request for this branch before that

## Next Single Step
- [NEXT] When PR 377 is merged: merge the integration branch into this one, run every test suite, archive this file, open the pull request

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: ADR-317

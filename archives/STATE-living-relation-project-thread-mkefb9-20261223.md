# STATE (max 30 lines, overwrite only)
Repo: sr-tools
Branch: living-relation/project-thread-mkefb9
Last_Verified_SHA: 897d4b0
Updated: 2026-12-23 -- Claude Code: the split makes one file per imported part (ADR-214)

## Current Goal
- Objective: Fusion files saved to the vault are built the vault's way: required settings (ADR-211), save checks (ADR-213), one-question split (ADR-214)
- Spec_Ref: docs/DECISIONS.md ADR-211, ADR-213, ADR-214; docs/SPEC.md rows 1a, 1c

## Active Blocker
- Status: NONE
- Detail: the split passed in work Fusion by script (19 files, under 4 minutes); one file per imported part has tests only

## Next Single Step
- [NEXT] Run the k10_fold trial in work Fusion (one file per imported part)
- [NEXT] Try the split's question box at a real SR Drawing click in work Fusion once the next release is installed there

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: ADR-214

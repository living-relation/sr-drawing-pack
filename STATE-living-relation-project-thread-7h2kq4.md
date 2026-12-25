# STATE (max 30 lines, overwrite only)
Repo: sr-tools
Branch: living-relation/project-thread-7h2kq4
Last_Verified_SHA: 98cb857
Updated: 2026-12-25 -- Claude Code

## Current Goal
- Objective: agents read short, current rules: a short list of decisions, not the whole file (Daniel, 2026-12-24: "Do it"; ADR-321), then the same clean-up of AGENTS.md, rules, SPEC and BACKLOG ("If the rules are getting too long it's probably time to run a cleanup")
- Spec_Ref: docs/DECISIONS.md

## Active Blocker
- Status: BLOCKED
- Detail: the split runs only after SR Tools release 2 is out; the coordinator says when

## Next Single Step
- [NEXT] After release 2: merge the trunk in, sort the new entries in tools/decisions/sort.json (`decisions.py` lists them), run `decisions.py move`, add ADR-321. Just before: all PCs and the cloud have the plugin with D-2026-12-24-split-decision-log (cloud: yes on 12-25; PCs not checked)
- [NEXT] Same PR: AGENTS.md role table (`decisions.py check` prints the archive row), read-first list and line 42, the two drawing rules files and their Cursor copies say "short list in full, archive only the entry you change"; add the rules listed in BACKLOG 2026-12-25; clean SPEC and BACKLOG

## Pointers
- Branch_States: none
- Backlog: BACKLOG.md
- Latest_ADR: none

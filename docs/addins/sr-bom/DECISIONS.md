# DECISIONS (sr-bom)

Why this repo works the way it does. Append only: never edit or delete an entry; a new entry supersedes an old one.
Read every session (session-start) and before changing behavior. How-to rules live in `AGENTS.md` and `.claude/rules/`.

## Entry format

```
## ADR-NNN: <title> (YYYY-MM-DD)
- Status: proposed | accepted | superseded by ADR-NNN
- Context: <why this came up>
- Decision: <what we do>
- Rejected: <options not taken, and why>
- Supersedes: <ADR-NNN or none>
- Reopen if: <what would make us revisit it>
```

## Entries

## ADR-001: BOM comes only from the model; no build.json or thumbnails (2026-12-01)
- Status: accepted
- Context: Daniel said build.json fill is not a desired function; the BOM always generates from the model. He also asked to remove thumbnails from the BOM dialog.
- Decision: The BOM table is generated from the Fusion model only. There is no build.json path, fill button, overwrite checkbox, or thumbnail UI. Users may still edit cells by hand; Apply + export writes Fusion-writable fields back. Old settings keys `build_json` and `thumbs` are ignored on load and are not written again.
- Rejected: Keeping an optional build.json fill as a shortcut; keeping dialog-only thumbnails.
- Supersedes: none
- Reopen if: Daniel asks to restore an external fill file or dialog thumbnails.

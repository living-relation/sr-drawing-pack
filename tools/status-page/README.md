# Project status page (source)

`index.html` is the code of the owner's live "Project status" page (a Claude artifact). It is kept here so the page
can be rebuilt if the artifact is deleted (owner's rule, 2026-12-22: nothing the project relies on lives only in an
artifact). Copied 2026-12-22 from the page's live version. The page is the copy; change this file first.

## Rebuild
1. Set the two placeholders at the top of the script in `index.html`:
   - `WORK_PC_DEVICE_ID`: the work PC's Desktop Commander device id (ids change; list the devices first).
   - `PR_WATCH_FOLDER`: the folder on the work PC that holds `status-json.sh` (the project's `pr-watch` scratch folder).
2. Publish the file as a private artifact with the `mcp` and `files` capabilities (connector "Remote Desktop
   Commander": `start_process`, `read_file`).

## Where the data comes from
- **GitHub part, live.** Each time the page opens it runs the read-only script `status-json.sh` on the work PC
  through the connector, then reads the `status.json` the script writes beside it (about 3 seconds). It lists open
  and merged PRs opened by the owner's accounts, and branch names, for the IAP repo and this repo. The page works out
  merge order, keep or delete per branch, and leftover merged branches. No timer: it reads on open, on "Read
  again", and when the tab comes back after 15 minutes. Only PRs that are ready to merge get a link.
- **Written part.** A page cannot read project threads, question cards or approval prompts, so Claude keeps the
  project file `status-board/status.json` and the page reads it on open. Whoever changes the facts rewrites the whole file:
  - `apps`: the "By app and phase" table. `updatedAt`, and `rows[]` with `app`, `phase`, `done`, `left` (plain text
    or a list of short lines), `threads[]` {title, url, note}, and `idle` (text shown when no thread is working).
  - `waiting.threads[]`: title, url, kind (`answer`, `do` or `review`), need (one plain line), questions [{id, text, count?}].
  - `waiting.mainChat.questions[]`: questions asked in the main chat.
  - `approvals.items[]`: {title, url, text} for a thread showing an approval prompt.
  - `phases.list[]`: n, title, sub, and done / now / next / later lists.
  - Set a section's `updatedAt` (UTC) only when that section was checked; the page flags it amber after 3 hours.

# Local Markdown Tracker Operations

Use local Markdown as Wayfinder's only tracker. It is single-writer: research subagents may read in parallel, but only the main Codex task writes map and ticket files.

## Layout

```text
.scratch/<effort>/
├── map.md
└── issues/
    ├── 01-<slug>.md
    └── 02-<slug>.md
```

`map.md` contains the Wayfinder map body. Each numbered issue file contains:

Do not copy an open-ticket index into `map.md`; the numbered issue files are that index.

```markdown
# <ticket title>

Type: research | prototype | grilling | task
Status: open | claimed | resolved
Claimed by: <Codex task name, blank when open>
Blocked by: <ticket numbers, or none>

## Question

<question>

## Answer

<empty until resolution>
```

## Operations

- **Frontier:** Scan `issues/` by number. Keep tickets with `Status: open`, no claimant, and only resolved blockers.
- **Claim:** Re-read the file, set `Status: claimed` and `Claimed by`, then save before other work.
- **Resolve:** Fill Answer, set `Status: resolved`, then append a linked gist to the map's Decisions so far.
- **Comments:** Append discussion under `## Comments` when history must survive task boundaries.
- **Conflict:** If another task changed status or claimant, stop. Resume with one writer instead of selecting another ticket concurrently.

---
name: exploration-trace
description: "Record an evidence-based, chronological trace of project exploration, including searches, files read, line ranges, reasons, findings, and file relationships. Use when the user explicitly invokes $exploration-trace or asks to see the search/read order, exploration log, file-level evidence, or Mermaid graph while answering a project or code question."
---

# Exploration Trace

Record observable project exploration while solving the user's task. Keep the trace factual, chronological, concise, and separate from private reasoning.

## Operating rules

- Start a logical ledger before searching. Include the user's question, scope, repository root, and requested output format.
- Append an entry immediately after each meaningful search or read result. Do not reconstruct the trace from memory at the end.
- Distinguish files found by search from files actually opened and read.
- Record only evidence observed in tool output or file contents. Never invent a read, line range, relationship, or finding.
- Use `rg` and `rg --files` for discovery. Use line-numbered or ranged reads when the exact read scope matters.
- Inspect applicable `AGENTS.md`, project instructions, and relevant solution records before relying on repository conventions. Record each read too.
- Preserve the user's language in the trace and final report.

## Trace entry types

- `SEARCH`: Record the exact query, search scope, and important candidate paths. A search hit is not a file read.
- `READ`: Record the path, exact line range or `whole file`, reason for reading, and concise findings.
- `FOLLOW`: Record why a discovered import, call, reference, or instruction led to the next file.
- `SKIP`: Record an important candidate that was not opened and why, when that omission affects confidence.
- `ERROR`: Record failed searches or reads and the fallback used.
- `CONCLUDE`: Link each material conclusion to the `READ` entries that support it.

Use this compact format during progress updates:

```text
[READ 02] src/order/OrderService.ts:20-95
Reason: confirm the order creation entry point
Finding: calls PaymentService.create()
Next: inspect payment failure handling
```

Do not dump raw shell output. Report meaningful logical actions and their evidence.

## Workflow

1. Define the exploration question, scope, and success condition.
2. Find repository instructions and likely entry points. Record each search and read.
3. Follow only evidence-backed references such as imports, calls, tests, configuration, or documentation links.
4. Update the ledger after each meaningful operation. If a read does not expose line numbers, record `line range unavailable` instead of guessing.
5. Validate conclusions against the recorded evidence. Mark unresolved uncertainty explicitly.
6. Present the conclusion first, then the chronological trace, evidence map, and Mermaid graph.

## Output modes

- Default: show concise progress entries and include the complete trace plus Mermaid graph in the final response.
- If the user asks to save or create a document, write `docs/exploration/<topic>-YYYY-MM-DD.md` in the current workspace. Avoid overwriting an existing report; choose a non-conflicting name and report its path.
- If the user asks for the read contents, include short relevant excerpts with paths and line ranges. Do not dump whole large files unless explicitly requested.
- If the user asks for a graph only, include the Mermaid graph and a short evidence legend.

Use quoted Mermaid labels and unique node IDs. Label edges with relationships such as `searched`, `found`, `references`, `calls`, or `needed to verify`.

```mermaid
flowchart TD
  Q["User question"] --> S1["SEARCH: OrderService"]
  S1 --> R1["READ: OrderService.ts:20-95"]
  R1 --> F1["FOLLOW: PaymentService call"]
  F1 --> R2["READ: PaymentService.ts:10-70"]
  R2 --> C["Conclusion"]
```

## Integrity and safety

- This skill records a logical evidence trace. It does not intercept every low-level tool call or expose private chain-of-thought.
- State when the trace is incomplete, a command failed, or a line range could not be verified.
- Never include credentials, tokens, private keys, or other secrets in a trace. Redact them and record only that sensitive content was omitted.
- Do not create a report file unless the user requests saving one. A trace report is an additional workspace mutation.
- Keep implementation changes and exploration-report changes separate in the final summary.

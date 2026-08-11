---
name: exploration-trace
description: "Record an evidence-based trace of project exploration, including searches, files read, line ranges, reasons, findings, and file relationships. Use when the user explicitly invokes $exploration-trace or asks to see the search/read order, exploration log, file-level evidence, or Mermaid graph while answering a project or code question. Default to light tracing; use deep, live, or save only when requested."
---

# Exploration Trace

Add a compact evidence trail to the user's existing task. Keep tracing observable, chronological, and within the original question's scope.

## Modes

Parse mode words from the invocation or request. Combine modes when needed.

- `light` (default): Record meaningful searches and reads, then show a concise final trace. Do not broaden the investigation, emit one progress message per command, run unrelated tests, or build a full repository inventory.
- `deep`: Audit the wider repository, related skills, tests, runtime, or dependencies only when the user asks for a full analysis, audit, inventory, or explicitly says `deep`.
- `live`: Show each meaningful trace entry in progress updates. Without `live`, keep the ledger internal until the final response.
- `save`: Create `docs/exploration/<topic>-YYYY-MM-DD.md` before exploration, append logical entries as work proceeds, then finalize it with the conclusion and graph. Report the path. This is a logical trace, not an automatic capture of every low-level tool call.

Examples:

```text
$exploration-trace 로그인 실패 원인을 찾아줘
$exploration-trace deep 로그인 모듈 전체를 분석해줘
$exploration-trace light live 주문 생성 흐름을 보여줘
$exploration-trace save 결제 취소 흐름을 조사하고 문서로 남겨줘
```

## Scope guard

- Preserve the original task scope. Tracing observes the investigation; it does not justify extra investigation.
- Stop when the success condition is answered and material conclusions have supporting evidence.
- Do not inspect every file returned by a broad search. Select candidates based on the question and evidence.
- Read repository instructions required by `AGENTS.md`. Read `docs/solutions/` only when the question touches a documented area or a reusable solution is relevant.
- Run tests, runtime checks, dependency audits, or full inventory only when the task requires verification or the user requests `deep`.
- Group related searches or consecutive reads into one logical entry when separate entries add no decision value.

## Evidence ledger

Maintain a logical ledger during exploration. Append an entry immediately after each meaningful result; do not reconstruct the sequence from memory at the end.

- `SEARCH`: Record the query, scope, and important candidate paths. A search hit is not a file read.
- `READ`: Record the path, exact line range or `whole file`, reason, and concise findings.
- `FOLLOW`: Record why an import, call, reference, test, or instruction led to the next file.
- `SKIP`: Record an important candidate that was not opened when that omission affects confidence.
- `ERROR`: Record a failed search or read and the fallback used when material.
- `CONCLUDE`: Link each material conclusion to the supporting `READ` entries.

Use actual observed ranges. If line numbers are unavailable, write `line range unavailable`; never guess.

```text
[READ 02] src/order/OrderService.ts:20-95
Reason: confirm the order creation entry point
Finding: calls PaymentService.create()
Next: inspect payment failure handling
```

Report meaningful logical actions, not raw shell output. In `light` mode, emit the ledger only in the final response. In `live` mode, emit concise entries after meaningful groups.

## Workflow

1. Identify the question, scope, success condition, and requested mode.
2. Resolve the repository root and applicable instructions. Record only reads performed.
3. Discover likely entry points with `rg` or `rg --files`.
4. Follow evidence-backed references only as far as needed to answer the question.
5. Append `SEARCH`, `READ`, `FOLLOW`, `SKIP`, or `ERROR` entries immediately after meaningful results.
6. Validate conclusions against the ledger. Mark inference, uncertainty, incomplete traces, and failed checks explicitly.
7. Present the conclusion first, then the trace and smallest useful evidence map.
8. Include a Mermaid graph only when the user requests a graph, `deep` is active, or the relationships are difficult to explain linearly.

## Output and saving

- Default final output: conclusion, compact chronological trace, evidence references, and explicit unknowns.
- `deep` output: full trace, evidence map, repository-wide findings, Mermaid graph, and validation status.
- `live` output: concise trace updates during work plus the normal final output.
- `save` output: write the report before exploration, append entries during work, and finalize the same file. Avoid overwriting an existing report; choose a non-conflicting name.
- If the user asks for file contents, show short relevant excerpts with paths and line ranges. Do not dump large files unless explicitly requested.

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
- Never claim a file was read when it was only found by search. Never invent a line range, relationship, or finding.
- State when the trace is incomplete, a command failed, or a check could not be run.
- Never include credentials, tokens, private keys, or other secrets. Redact them and record only that sensitive content was omitted.
- Do not create a report file unless `save` or an equivalent explicit request is active.
- Keep implementation changes and exploration-report changes separate in the final summary.

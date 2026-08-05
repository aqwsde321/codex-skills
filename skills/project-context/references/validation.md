# 검증

## 목차

- [성공 기준](#성공-기준)
- [구조와 안전](#구조와-안전)
- [Route 계약](#route-계약)
- [Metadata schema v3](#metadata-schema-v3)
- [Resolution 계약](#resolution-계약)
- [Agent와 worktree](#agent와-worktree)
- [Warning](#warning)
- [실패 처리](#실패-처리)
- [변경 검증](#변경-검증)

## 성공 기준

```bash
python3 -B <skill-dir>/scripts/project_context_update.py validate .
```

exit 0만 완료다. warning은 보고하지만 완료를 막지 않는다. metadata나 generated index를 수동 편집해 오류를 우회하지 않는다.

## 구조와 안전

- managed path와 parent가 symlink가 아님
- 홈과 `.metadata.json`이 regular file로 존재함
- `_plan.json`, 구 `_plan.md`, 구 `HISTORY.md`가 최종 상태에 없음
- route가 `docs/project-context/<area>/<route>.md` 깊이에만 존재함
- route 없는 area index가 없음
- 홈 → area index → route 최대 2단계
- single-page 홈은 `id: home`, `type: guide` route 계약을 만족함
- multi-page 홈에는 route 전용 frontmatter가 없음
- generated 홈·area index marker가 deterministic rendering과 일치함
- multi-page 홈의 visible `## 컨텍스트 인덱스`가 정확히 하나임
- repo 밖 link, host absolute path, private key, access key, secret-looking assignment가 없음

vendor·generated·credential·secret path는 candidate inventory 전에 제외돼야 한다. 제외 대상이 candidate로 들어왔거나 민감 파일을 읽어야만 검증되는 상태면 실패다.

## Route 계약

모든 route에서 확인한다.

- `id`, `type`, `title`, `description`, `read_when`, 비어 있지 않은 `user_terms`
- `id`가 전역에서 유일하고 `type`이 `guide|search`
- term이 JSON-compatible string array이며 배열 안에 정규화 중복이 없음
- 첫 `user_terms`의 단독 lookup이 자기 route를 유일하게 선택함
- `canonical_terms`와 `context_path`가 함께 선언됨
- 각 canonical term이 pinned glossary의 `**정확한 용어**:` 블록과 정확히 한 번 일치함
- guide는 정확한 `## 근거`, search는 정확한 `## 시작 위치`, `## 검색법`, `## 검증 위치`, `## 근거`를 가짐
- source scope section에 top-level repo-relative bullet link가 하나 이상 있음
- `## 근거`에 pinned `source_commit`에서 존재하는 top-level repo-relative bullet link가 하나 이상 있음
- scope가 pinned Git tree에서 실제 file 또는 directory로 확인됨
- 선언한 모든 `code_terms`가 route scope의 pinned `reviewed_commit` source에서 identifier 경계로 확인됨

guide scope는 `## 근거`, search scope는 `## 시작 위치`에서만 계산한다. 다른 section, inline link, sub-bullet은 scope를 넓히지 않는다.

## Metadata schema v3

다음을 현재 문서와 pinned tree에서 다시 계산해 일치시킨다.

- current generator와 `schema_version: 3`, current `inventory_version`
- canonical full `source_commit`, `reviewed_commit`, 올바른 ancestry
- 홈 frontmatter의 `source_commit`·mode와 metadata 일치
- `primary_doc`, `pages`, `indexes`
- 정규화된 `route_index`
- `route_dependencies`, `source_map`
- `doc_hashes`, `index_hashes`, `content_hash`
- `resolutions`

`source_commit`은 `reviewed_commit`과 current `HEAD` history 안에 있어야 한다. `reviewed_commit`은 current `HEAD`의 ancestor여야 한다. mutable ref나 short SHA는 허용하지 않는다.

route dependency fingerprint는 `route_id`, `type`, source blob, `code_terms`, glossary path와 exact canonical block을 다시 계산한다. route 문서만 그대로이고 이 중 하나가 바뀌어도 stale다.

## Resolution 계약

metadata resolution ID는 current `reviewed_commit` candidate와 정확히 같아야 한다. 누락, extra, 중복, fingerprint 불일치, `pending`은 오류다.

- `guide|search`: `target_path`가 같은 type의 existing route이고 `reason_code`, `reason`은 비어 있음
- coverage: target route scope가 candidate member 전체를 포함함
- Spring: target route scope가 candidate member 전체를 포함하고 candidate member에 실제 존재하는 route `code_term`이 하나 이상 있음. 같은 업무 흐름의 candidate는 이 조건으로 route 공유 가능
- route: 자기 route로 해소됨
- `excluded`: target은 비어 있고 허용된 reason code와 구체적 reason이 있음

현재 허용 excluded reason code는 `detector_false_positive`다. 새 candidate, fingerprint 변경, inventory version 변경이 이전 완료 상태를 자동 승계하면 오류다.

## Agent와 worktree

- canonical validator는 존재하는 각 top-level `AGENTS.md`·`CLAUDE.md`에 project-context marker가 정확히 하나씩이고 current runtime guidance와 일치하는지 확인함
- `--share-worktrees` helper는 shared link가 repo-relative regular non-symlink canonical `docs/project-context.md`를 가리키고 canonical과 consumer가 같은 Git common directory에 등록됐는지 확인함
- consumer lookup은 shared link를 다시 검증하고 repo-relative source·dependency를 consumer root에 re-root함. canonical source는 직접 읽지 않음

공유 link·등록·re-root 조건은 canonical validator의 repository-wide scan 대상이 아니다. share helper와 consumer lookup의 runtime gate다. 공유 guide는 `source_commit` ancestry와 consumer의 route scope clean 조건을 모두 통과할 때만 신뢰된다.

## Warning

- project-context 또는 top-level agent marker가 ignore 대상인 미추적 파일이라 clone·commit에 전달되지 않는 `local-only`
- write run에서 제외한 미커밋·untracked source
- `--share-worktrees` helper가 자동 탐색한 stale·invalid worktree

route 두께, route 간 link 수, semantic orphan은 검증하지 않는다. route 가치는 source scope, term 라우팅, guide 판단 정보 또는 search 재현성으로 평가한다.

## 실패 처리

finalize candidate 또는 최종 검증 실패 시 helper가 generated index, 홈 metadata, 기존 metadata, plan을 복구해야 한다. 문제를 고친 뒤 문서가 달라졌으면 `plan --write`부터 다시 실행한다.

managed path override는 지원하지 않는다. helper가 쓸 수 있는 범위는 `docs/project-context.md`, `docs/project-context/`, top-level marked agent section뿐이다. worktree 공유는 사용자가 명시한 경우에만 등록 consumer marker까지 확장한다.

## 변경 검증

- 날짜: 2026-08-04
- 관련 파일: `SKILL.md`, `references/*.md`, `scripts/project_context_*.py`, `scripts/validate_project_context.py`, `tests/test_project_context*.py`
- 명령:
  - `python3 -B -m unittest discover -s tests`
  - `python3 -B -m unittest discover -s tests -p 'test_project_context*.py'`
  - `uv run --script skills/skill-quality-review/scripts/validate_skill_tree.py skills/project-context --quick-validator "$CODEX_HOME/skills/.system/skill-creator/scripts/quick_validate.py" --json`
- 결과: 전체 257개, project-context 192개 통과. 공식 skill-creator·skill-tree validator도 통과했다.

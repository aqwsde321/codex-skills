# 갱신 절차

## 1. 저장소와 기준점 확인

repo root에서 실행한다.
helper는 `python3 -B`로 실행해 target repo 밖 skill tree에 bytecode cache를 쓰지 않는다.

```bash
git rev-parse --show-toplevel
PROJECT_CONTEXT_SOURCE_COMMIT="$(git rev-parse HEAD)"
git rev-parse --short "$PROJECT_CONTEXT_SOURCE_COMMIT"
git status --short --untracked-files=all
git log --max-count=20 --name-status --oneline "$PROJECT_CONTEXT_SOURCE_COMMIT"
```

`HEAD` tree는 마지막 커밋의 변경분만 뜻하지 않는다. 해당 시점까지 커밋된 전체 저장소 내용이다. update plan은 이전 `reviewed_commit` 이후 HEAD까지의 모든 커밋을 비교하므로 중간 커밋도 빠지지 않는다.

snapshot은 현재 worktree의 project-context 문서를 수정하기 전에 잡는다.

```bash
PROJECT_CONTEXT_BEFORE_HASH="$(python3 -B <skill-dir>/scripts/project_context_update.py snapshot .)"
python3 -B <skill-dir>/scripts/project_context_update.py plan .
```

plan의 `source_change_paths`와 영향 page는 committed 변경만 포함한다. 미커밋·untracked source는 계획에 반영하지 않고 `반영하지 않은 워크트리 소스`에 보고한다. dirty source는 중단 사유가 아니며 helper가 수정하지 않는다. 실행 중 `HEAD`가 바뀌면 새 기준점으로 snapshot과 plan부터 다시 시작한다.

`coverage_candidates`는 고정한 `HEAD` 전체 tree에서 만들고 기존 coverage는 metadata의 `reviewed_commit` tree에서 다시 계산한다. candidate ID가 같아도 membership fingerprint가 달라지면 재검토한다. 후보 수가 제한을 넘으면 가장 깊은 공통 directory 안의 sibling부터 병합해 무관한 상위 영역 혼합을 늦춘다. `source_change_paths`는 두 기준점 사이 diff이고 coverage는 전체 저장소 검토 목록이므로 서로 대체하지 않는다.

기존 홈의 `source_commit`이 현재 `HEAD` ancestry 밖이면 plan은 `reinitialize-diverged-context`를 요구한다. 다른 branch 또는 worktree의 문서를 자동 삭제하거나 현재 history와 병합하지 않는다.

managed project-context 문서나 `AGENTS.md`·`CLAUDE.md`가 Git ignore 대상이어도 중단하지 않는다. 이미 Git에 추적된 파일은 shared로 유지하고, ignore 대상인 미추적 파일만 로컬 전용으로 생성·갱신한다. `.gitignore`를 수정하지 않는다. 다른 clone이나 CI에 전달되지 않는 미추적 파일은 validator warning으로 완료 보고에 남긴다.

## 2. 계획 해석

- `create-docs`: 홈과 필요한 concept 생성
- `migrate-wiki-schema`: migration dry-run 확인 후 apply하고 snapshot·plan 재실행
- `update-affected-docs`: source link로 연결된 page만 갱신
- `review-unmapped-changes`: 문서화, backlog, ignore 중 하나로 해소
- `review-generated-doc-changes`: 현재 context 변경 의도 확인
- `review-document-structure`: mode, depth, 홈 크기, 빈 area 수정
- `review-recent-history`: 유효한 이전 기준점이 없어 최근 history 확인
- `reinitialize-diverged-context`: 다른 Git history의 기존 context를 보존한 채 명시적으로 재초기화
- `review-repository-coverage`: 전체 tree coverage candidate를 documented, backlog, ignored 중 하나로 해소
- `review-domain-completeness`: Spring domain candidate를 전용 concept, backlog, ignored 중 하나로 해소
- `review-local-only-context-drift`: metadata 밖 ignored/untracked context page를 보존 대상으로 검토하거나 제거
- `no-op`: 문서 본문 변경 없음

`recommended_action`은 주 경로다. `required_actions`는 모두 수행한다. `related_review_candidates`는 incoming/outgoing semantic 1-hop page다. 읽고 실제 영향이 있을 때만 수정한다.

`source_change_paths`가 비어 있어도 `HEAD`에는 이전 파일과 이력이 모두 있다. 이 필드는 전체 source inventory가 아니라 이전 검토 기준점 이후의 committed 변경 목록이다.

`project_profile.id`가 `spring`이면 `project_profile`의 module root, manifest, entrypoint, configuration file, capability, inspection target을 확인하고 [Spring 조사 지침](spring.md)을 적용한다. profile에 없는 다른 framework 규칙을 추론해 추가하지 않는다.

metadata 파일이 없는 init에서는 `write-plan` 이전부터 존재한 ignored/untracked 홈·concept·area index를 로컬 드리프트 검토 대상으로 삼는다. `{}` 또는 해석 불가능한 metadata 파일은 init으로 취급하지 않는다. plan은 작성 시점의 metadata 파일 유무와 기존 경로 fingerprint를 고정한다. 빈 plan 기준점 이후 이번 init이 생성한 문서는 자동으로 현재 run 생성물로 구분하며, 기존 경로를 resolution block에서 삭제하거나 plan 작성 뒤 metadata를 제거하면 실패한다. 기존 로컬 위키가 있다면 reviewed와 사유를 남기거나 실제 제거한다.

## 3. 기존 문서 마이그레이션

```bash
python3 -B <skill-dir>/scripts/project_context_update.py migrate .
python3 -B <skill-dir>/scripts/project_context_update.py migrate . --apply --mode update
```

기본 `migrate`는 read-only다. apply는 평면 page를 `<area>/overview.md`로 옮기고 상대 링크를 다시 계산하며, 알 수 없는 frontmatter와 본문을 보존한다. destination 충돌, 과도한 depth, symlink, 미래 schema는 거부한다. JSON의 `written_docs`는 migration 본문 write, `sync.changed_docs`는 generated index write 목록이다.

migration은 현재 worktree의 legacy project-context 문서를 입력으로 삼아 구조만 바꾸고 기존 `reviewed_commit`을 보존한다. 미커밋 source는 그대로 둔다. 이후 snapshot과 plan을 다시 실행해 아직 검토하지 않은 committed source 변경을 처리한다.

migration 전 plan에 `review-local-only-context-drift`가 있으면 먼저 `write-plan`을 실행하고, 각 기존 page·index를 `reviewed`와 reason으로 확인하거나 실제로 제거한 뒤 apply한다. migration은 이 plan의 명시적 검토를 새 경로로 옮기고 plan을 삭제한다. 기존 hash와 다른 로컬 문서를 migration 자체가 자동 승인하지 않는다. drift가 없으면 plan 없이 apply할 수 있다.

migration 결과의 `coverage_pending` 또는 `domain_pending`이 true면 구조 이동은 성공했지만 완료 상태가 아니다. helper가 기록한 pending candidate를 새 plan에서 해소하고 finalize한 뒤 validator를 실행한다.

## 4. 임시 계획과 조사

문서 변경이 필요하면 실행한다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py write-plan .
```

`_plan.md`에서 예정 문서, 소스 근거, 1-hop 후보, 남은 질문을 갱신한다. `매핑되지 않은 변경 처리` JSON의 `pending`을 다음 중 하나로 바꾼다.

- `documented`: 현재 page에 source link와 설명 추가
- `backlog`: 홈 `## 문서화 백로그`에 source link·사유 추가하고 JSON reason 작성
- `ignored`: 문서 범위 밖인 이유를 JSON reason에 작성

source link를 추가한 documented 항목은 finalize가 자동 확인한다. pending, 근거 없는 backlog, 이유 없는 ignore는 실패한다.

`저장소 커버리지 처리` JSON도 같은 세 상태를 쓴다. candidate member source link가 `## 근거`에 있으면 finalize가 plan의 `pending`을 `documented`로 확인할 수 있다. 모든 candidate ID와 fingerprint를 유지하고 근거 없는 backlog나 이유 없는 ignored를 남기지 않는다. 최초 생성과 membership 변경은 `_plan.md`가 필수다.

토큰 제한 때문에 병합된 `group-*` candidate는 필요한 항목만 펼친다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py coverage-members . \
  --source-commit "$PROJECT_CONTEXT_SOURCE_COMMIT" \
  --candidate-id '<group-id>' \
  --json
```

출력 member 전체를 확인하지 않고 sample 3개만으로 후보 전체를 검토했다고 판단하지 않는다.

Spring plan의 `Spring 도메인 완전성 처리` JSON도 모든 ID와 fingerprint를 유지한다. 전용 concept를 작성하면 `resolution`을 `concept`, `concept_path`를 해당 page로 바꾼다. 하나의 concept path를 여러 후보에 쓰지 않는다. backlog·ignored는 coverage와 같은 근거·사유 규칙을 따른다. 필요한 후보만 펼친다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py domain-members . \
  --source-commit "$PROJECT_CONTEXT_SOURCE_COMMIT" \
  --candidate-id '<spring-domain-id>' \
  --json
```

`로컬 컨텍스트 드리프트 처리`에는 metadata 밖이거나 이전 metadata hash가 없거나 달라진 ignored/untracked context page·area index마다 `reviewed`와 reason을 기록하거나 실제로 제거한다. update에서 새 concept를 추가하거나 local-only page·area index를 의도적으로 수정했다면 해당 경로를 reviewed로 표시한다. helper가 finalize 중 결정적으로 새로 생성한 index만 자동 승인하며, 기존 로컬 파일은 wiki에 자동 채택하지 않는다.

source 조사에는 고정한 Git tree를 사용한다.

```bash
git ls-tree -r --name-only "$PROJECT_CONTEXT_SOURCE_COMMIT"
git show "$PROJECT_CONTEXT_SOURCE_COMMIT":<path>
git grep -n -e <pattern> "$PROJECT_CONTEXT_SOURCE_COMMIT" -- <paths>
git log "$PROJECT_CONTEXT_SOURCE_COMMIT" -- <paths>
git blame "$PROJECT_CONTEXT_SOURCE_COMMIT" -- <path>
```

직접 파일 read나 CodeGraph가 current worktree를 읽는 경우 dirty source가 섞일 수 있다. 해당 결과는 고정한 commit의 `git show`·`git grep`으로 확인하기 전까지 문서 근거로 쓰지 않는다.

## 5. 문서 작성

affected page와 필요한 1-hop 후보 source만 조사한다. rename은 old/new path를 함께 확인한다. 홈의 `source_commit`만 `PROJECT_CONTEXT_SOURCE_COMMIT`과 맞춘다. concept에는 page별 `source_commit`을 넣지 않는다. source link는 고정한 Git tree에 실제로 존재해야 한다. index marker는 건드리지 않는다.

현재 worktree의 `docs/project-context*`는 dirty 여부와 무관하게 관리 대상으로 갱신한다. 정확한 기존 문장과 사용자 초안은 보존하고, committed source와 충돌하는 내용은 수정한다. generated 홈·area index와 metadata는 helper 결과로 교체한다. 미커밋 source 내용은 문서에 반영하지 않으며 원본도 변경하지 않는다.

## 6. 에이전트 안내

```bash
python3 -B <skill-dir>/scripts/project_context_agents.py .
```

기존 top-level `AGENTS.md`, `CLAUDE.md`만 갱신한다. 둘 다 없으면 Git ignore 여부와 무관하게 `AGENTS.md`를 만든다. marked 섹션만 관리하고 unmarked 지침과 nested 파일은 보존한다.

사용자가 Git worktree 간 문서 공유를 명시한 경우에만 canonical worktree에서 다음을 실행한다.

```bash
python3 -B <skill-dir>/scripts/project_context_agents.py \
  --share-worktrees \
  --canonical <canonical-worktree>
```

canonical은 primary worktree일 필요가 없지만 같은 저장소에 등록되어 있고 `docs/project-context.md`를 가져야 한다. helper는 `git worktree list --porcelain -z` 결과만 대상으로 삼아 consumer agent marker에 상대 링크를 기록한다. consumer의 unmarked 지침은 보존한다. 자동 탐색된 stale·invalid 경로와 안전하지 않은 agent 파일은 상태와 사유를 출력하고 건너뛰며 정리하지 않는다. 명시한 canonical 오류는 전체 명령 실패다.

공유 consumer의 문서는 canonical metadata `source_commit`이 consumer `HEAD`의 ancestor일 때만 읽기 기준선으로 사용한다. consumer에서는 `write-plan`, `sync-index`, `migrate --apply`, `record`, `finalize`를 실행하지 않는다. 갱신과 최종 validator는 canonical에서만 실행한다.

## 7. 최종 확정

```bash
test "$(git rev-parse HEAD)" = "$PROJECT_CONTEXT_SOURCE_COMMIT"
python3 -B <skill-dir>/scripts/project_context_update.py finalize . \
  --mode <init|update> \
  --if-changed \
  --before-hash "$PROJECT_CONTEXT_BEFORE_HASH" \
  --source-commit "$PROJECT_CONTEXT_SOURCE_COMMIT"
python3 -B <skill-dir>/scripts/validate_project_context.py .
```

finalize 순서:

1. managed path·symlink 경계 확인
2. pinned `HEAD`와 기존 context Git lineage 확인
3. local-only context drift resolution 확인
4. 전체 context tree에서 index preflight 후 동기화
5. committed plan의 unmapped·repository coverage·Spring domain resolution 확인
6. page/source/page·index hash metadata candidate 생성
7. 실제 문서 변경이면 compact `HISTORY.md` 항목 생성
8. source link가 고정한 source commit tree에 존재하는지 포함해 candidate 전체 검증
9. `_plan.md` 안전 삭제 후 metadata 원자 교체
10. on-disk 최종 검증

candidate 또는 최종 검증이 실패하면 기존 metadata 기준점을 보존한다. 이력 또는 metadata 교체 뒤 실패하면 `HISTORY.md`, metadata, plan을 복구한다.

true no-op은 `_plan.md`와 `HISTORY.md` 항목을 만들지 않는다. 그래도 agent 안내 확인과 finalize를 실행해 committed source 검토 기준점이 필요한 경우에만 전진시킨다. `반영하지 않은 워크트리 소스`는 그대로 남아 있어도 이 기준점에 포함되지 않는다.

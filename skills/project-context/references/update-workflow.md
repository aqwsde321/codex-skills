# 갱신 절차

## 목차

- [1. 기준점 고정](#1-기준점-고정)
- [2. 구조 선택과 조사](#2-구조-선택과-조사)
- [3. 문서 작성](#3-문서-작성)
- [4. JSON plan 고정](#4-json-plan-고정)
- [5. Agent marker와 worktree](#5-agent-marker와-worktree)
- [6. 확정과 검증](#6-확정과-검증)
- [Read-only lookup](#read-only-lookup)
- [제거](#제거)

repo root에서 실행한다. helper는 `python3 -B`로 호출한다.

먼저 `python3`가 3.11+인지 확인한다. 실패하면 3.11+인 다른 실행 파일을 골라 아래 모든 `python3` 자리에 같은 실행 파일을 쓴다.

```bash
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else "project-context requires Python 3.11+")'
```

## 1. 기준점 고정

```bash
PROJECT_CONTEXT_ROOT="$(git rev-parse --show-toplevel)"
cd "$PROJECT_CONTEXT_ROOT"
PROJECT_CONTEXT_HEAD="$(git rev-parse HEAD)"
git status --short --untracked-files=all
python3 -B <skill-dir>/scripts/project_context_update.py plan .
```

첫 `plan`은 read-only다. pinned `HEAD`의 project profile, route 오류, coverage·Spring·route candidate, 기존 resolution 승계 여부를 확인한다. `HEAD`가 바뀌면 처음부터 다시 실행한다.

미커밋·untracked source는 plan 근거에 넣지 않는다. dirty source는 중단 사유가 아니지만 최종 보고에 남긴다. managed project-context 문서가 ignore 대상이어도 작성할 수 있으며 `.gitignore`는 수정하지 않는다.

schema v1·v2, `_plan.md`, `HISTORY.md` migration은 없다. 기존 문서를 유지한 채 자동 승격하지 않는다. 사용자가 clean reset을 승인한 경우에만 구 managed artifact를 제거하고 v3를 새로 만든다.

## 2. 구조 선택과 조사

read-only plan과 [작성 지침](authoring.md)으로 single-page 또는 multi-page, guide 또는 search를 고른다. `project_profile.id`가 `spring`이면 [Spring 조사 지침](spring.md)을 적용한다.

candidate의 sample만으로 해소하지 않는다. 필요한 candidate 하나만 펼친다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py plan . \
  --expand '<candidate-id>'
```

source는 pinned tree에서 읽는다.

```bash
git ls-tree -r --name-only "$PROJECT_CONTEXT_HEAD"
git show "$PROJECT_CONTEXT_HEAD":<path>
git grep -n -e <pattern> "$PROJECT_CONTEXT_HEAD" -- <paths>
git log "$PROJECT_CONTEXT_HEAD" -- <paths>
```

credential·secret 후보는 열지 않는다. current worktree 기반 검색 결과는 같은 pinned commit의 `git show`·`git grep`으로 확인한다.

## 3. 문서 작성

홈과 필요한 route만 작성한다. route frontmatter, guide `## 근거`, search의 네 canonical H2, top-level source bullet을 [위키 모델](wiki-model.md)과 맞춘다.

multi-page의 area index 파일은 필요하면 최소 frontmatter와 index marker로 만들 수 있다. marker 내부 목록은 직접 쓰지 않는다. finalize가 생성·동기화한다.

홈의 `source_commit`은 문서가 설명하는 pinned commit이다. route마다 별도 commit을 쓰지 않는다. source link는 해당 Git tree에 존재해야 한다.

## 4. JSON plan 고정

문서 작성이 끝난 뒤 plan을 다시 계산해 저장한다.

```bash
test "$(git rev-parse HEAD)" = "$PROJECT_CONTEXT_HEAD"
python3 -B <skill-dir>/scripts/project_context_update.py plan . --write
```

`docs/project-context/_plan.json`에서 `resolutions`만 편집한다. `plan_id`, `head`, metadata/context hash, candidate ID·fingerprint는 immutable baseline이다. plan 작성 뒤 문서나 `HEAD`가 바뀌면 finalize를 시도하지 말고 `plan --write`부터 다시 한다.

resolution 필드·해소·승계 규칙은 [Coverage resolution](wiki-model.md#coverage-resolution)을 canonical source로 따른다. plan의 candidate `id`와 `fingerprint`는 그대로 유지한다.

## 5. Agent marker와 worktree

canonical worktree에서 marker를 갱신한다.

```bash
python3 -B <skill-dir>/scripts/project_context_agents.py .
```

기존 top-level `AGENTS.md`, `CLAUDE.md`의 marked section만 바꾼다. 둘 다 없으면 `AGENTS.md`를 만든다.

사용자가 worktree 공유를 명시했을 때만 canonical에서 실행한다. 다른 canonical을 지정하지 않았으면 현재 `PROJECT_CONTEXT_ROOT`를 사용한다.

```bash
python3 -B <skill-dir>/scripts/project_context_agents.py \
  --share-worktrees \
  --canonical "$PROJECT_CONTEXT_ROOT"
```

canonical은 primary worktree일 필요가 없다. 같은 Git common directory에 등록되고 `docs/project-context.md`가 있는 worktree여야 한다. helper는 consumer marker에 상대 링크만 기록한다. consumer source는 consumer root에서 읽고 canonical source 경로를 직접 열지 않는다.

consumer에서는 `plan --write`와 `finalize`를 실행하지 않는다. stale·invalid worktree는 경고만 보고 삭제·prune하지 않는다.

## 6. 확정과 검증

```bash
test "$(git rev-parse HEAD)" = "$PROJECT_CONTEXT_HEAD"
python3 -B <skill-dir>/scripts/project_context_update.py finalize .
python3 -B <skill-dir>/scripts/project_context_update.py validate .
```

finalize는 plan baseline과 current inventory를 재계산하고 다음을 원자적으로 처리한다.

1. resolution과 route dependency 검증
2. 홈 frontmatter와 area index 동기화
3. schema v3 metadata 후보 검증
4. `_plan.json` 삭제
5. metadata 교체
6. on-disk 최종 검증

실패하면 generated index, 홈 metadata, plan, 기존 metadata를 실행 전 상태로 복구한다. 오류를 수정하고 문서가 바뀌었다면 `plan --write`를 다시 실행한다.

검토 결과가 no-op이어도 같은 plan → resolution → finalize 절차로 guide 본문 유효성을 재확인한다. 성공하면 홈 `source_commit`과 metadata `reviewed_commit`을 pinned HEAD로 전진시킨다. tracked history 파일은 생성하지 않는다.

## Read-only lookup

```bash
python3 -B <skill-dir>/scripts/project_context_update.py lookup . \
  --query '주문 취소는 어디서 처리해?'
```

특정 area로 제한할 때만 `--area <area-directory-name>` 또는 `--area <area-index-path>`를 추가한다. 예: `--area orders`, `--area docs/project-context/orders/index.md`. 정확한 source path가 pinned tree에서 확인되면 결과 `mode`가 `path`, 그 외에는 metadata routing 결과가 나온다.

lookup은 read-only이며 invalid 상태도 JSON의 `matched: false`와 `reason`으로 보고하므로 exit code만으로 성공을 판정하지 않는다. 무결성 검사는 source를 모델 입력으로 읽는 단계가 아니라 helper 내부 검증이다.

## 제거

사용자가 제거를 명시한 경우 canonical worktree에서 먼저 preview한다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py remove .
```

`delete_paths`, `marker_paths`, `preserved_paths`, `requires_share_worktrees`, warning을 확인한다. 기본 실행은 파일을 바꾸지 않는다. 공유 consumer marker가 있으면 preview와 확정 모두 `--share-worktrees`를 붙인다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py remove . --share-worktrees
python3 -B <skill-dir>/scripts/project_context_update.py remove . --write --share-worktrees
```

공유하지 않으면 다음으로 확정한다.

```bash
python3 -B <skill-dir>/scripts/project_context_update.py remove . --write
```

helper는 `docs/project-context.md`, `docs/project-context/` 아래 Markdown, metadata, current·legacy plan/history만 삭제한다. 전용 경로 안의 Markdown은 작성 주체와 관계없이 preview 삭제 대상이다. 예상 밖 비-Markdown 파일은 보존·보고하고 source, `.gitignore`, marker 밖 agent 지침은 건드리지 않는다. marker 밖 내용이 없는 `AGENTS.md`·`CLAUDE.md`는 파일도 삭제한다.

helper는 모든 대상을 쓰기 전에 검사하고 marker 교체 직전과 각 삭제 직전에 파일 identity와 내용을 다시 확인한다. 감지한 변경은 덮어쓰지 않고 실패한다. 여러 파일에 대한 OS-level transaction은 아니므로 remove 실행 중 managed 문서나 top-level agent 파일을 다른 프로세스에서 편집하지 않는다. symlink·비정규 파일·잘못된 marker가 있으면 쓰기 전에 실패한다. 중간 실패 시 외부 변경을 덮어쓰지 않는 범위에서 이번 실행이 바꾼 파일을 복구한다.

consumer에서는 실행하지 않는다. `--share-worktrees`는 같은 Git common directory에서 정확히 이 canonical을 가리키는 marker만 함께 제거한다. stale 등록 worktree는 경고만 하고 prune하지 않는다. 완료 후 preview를 다시 실행해 `delete_paths`와 `marker_paths`가 비었는지 확인한다.

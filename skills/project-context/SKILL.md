---
name: project-context
description: Read existing or explicitly create, refresh, and validate source-grounded project context documentation for a code repository. Use when the user asks for repository project context, "프로젝트 컨텍스트 세팅", "프로젝트 컨텍스트 wiki 생성", "프로젝트 컨텍스트 문서 갱신", or invokes "$project-context". Do not trigger for ordinary implementation, debugging, or review merely because onboarding docs are missing.
---

# 프로젝트 컨텍스트

## 목적

저장소의 구조, 주요 흐름, 변경 위험, 검증 방법을 source-grounded 장기 위키로 유지한다. 진입점은 `docs/project-context.md`고 실제 문서 변경 이력은 `docs/project-context/HISTORY.md`에 자동 기록한다. `init`과 `update`에서는 실행 시작 시 고정한 `HEAD`의 committed source가 문서보다 우선한다. helper는 고정한 Git tree 전체에서 credential·generated artifact·top-level vendored dependency를 제외한 파일을 결정적인 coverage candidate로 나눠 큰 영역 누락을 막고, Spring 저장소에서는 Spring module 범위와 Java/Kotlin 최상위 선언을 사용한 별도 domain candidate로 업무 경계의 독립 문서화를 확인한다. candidate는 전 파일을 문서에 나열하거나 모두 읽었다고 주장하는 장치가 아니다.

이 스킬은 외부 문서화 서비스나 코드 인덱서를 설치·설정·호출하지 않는다. 저장소 지침에 지정된 코드 탐색 도구만 사용한다.

## 권한과 안전 경계

사용자가 프로젝트 컨텍스트 생성·세팅·갱신을 명시했거나, 더 좁은 read-only 요청 없이 `$project-context`를 직접 호출한 경우에만 write한다. 문서 부재·stale 또는 일반 구현·디버깅·리뷰 요청은 write 권한이 아니다.

허용 write:

- `docs/project-context.md`
- `docs/project-context/`
- top-level `AGENTS.md` 또는 `CLAUDE.md`의 project-context marker 섹션
- 사용자가 worktree 공유를 명시한 경우, 같은 Git common directory에 등록된 worktree의 top-level agent marker 섹션

금지:

- source code 수정
- target repo 밖 검색·쓰기. 단, 명시적인 worktree 공유가 허용한 등록 worktree agent marker는 예외
- `.env`, private key, token, credential 파일 읽기
- symlink를 통한 managed path 우회
- 사용자 소유 문서나 unmarked agent 지침 덮어쓰기

`.env.example`은 placeholder만 있을 때만 읽는다. 절대경로, private URL, secret을 생성 문서나 metadata에 기록하지 않는다.

현재 worktree의 `docs/project-context*`는 managed input/output이다. 정확한 사용자 초안은 보존하고, `HEAD` source와 충돌하는 내용은 고치며, generated index와 metadata는 helper가 다시 생성할 수 있다. 다른 미커밋 source 변경은 수정하거나 문서 근거로 사용하지 않는다.

managed 문서와 top-level agent 진입점은 Git ignore 대상이어도 생성·갱신한다. Git에 이미 추적된 파일은 shared로 유지하고, ignore 대상인 미추적 파일만 local-only다. `.gitignore`는 허용 write가 아니므로 수정하거나 수정 승인을 요구하지 않는다. validator의 `local-only` warning으로 미추적 파일이 clone·commit에 남지 않는다는 사실을 보고한다.

기존 홈 또는 metadata의 `source_commit`이 현재 `HEAD` ancestry 밖이면 다른 Git history의 문서로 간주하고 update를 중단한다. 재초기화 전 자동 병합·삭제·metadata 전진을 하지 않는다. persisted metadata 밖에 남거나 이전 hash가 없거나 달라진 ignored/untracked context page·area index도 자동 채택하지 않고 plan에서 보존 또는 제거 결정을 요구한다.

## 모드

- `chat`: write gate가 열리지 않았다. 문서와 metadata를 수정하지 않는다. 홈을 먼저 읽고 작업과 `read_when`이 맞는 area/concept만 연다. 정확한 최신 동작이 필요하거나 문서가 stale·모호·source와 충돌할 때만 관련 source를 좁게 확인한다.
- `init`: write gate가 열렸고 홈 문서가 없다. 위키를 생성하고 `finalize --mode init`으로 기록한다.
- `update`: write gate가 열렸고 홈 문서가 있다. 영향 page와 필요한 1-hop 후보만 검토하고 `finalize --mode update --if-changed`로 기록한다.

## Worktree 공유

여러 Git worktree가 한 컨텍스트를 사용할 때는 사용자가 선택한 등록 worktree를 canonical로 둔다. canonical은 유효한 Git top-level이고 `docs/project-context.md`를 가져야 한다. 공유는 사용자가 명시했을 때만 [갱신 절차](references/update-workflow.md)의 helper로 활성화한다. helper는 같은 Git common directory에 등록된 worktree만 찾고, consumer의 top-level agent marker에 canonical 문서의 상대 링크를 기록한다. 원본 또는 primary worktree일 필요는 없다.

공유 consumer에서는 project-context write 명령을 실행하지 않는다. 공유 문서는 metadata `source_commit`이 consumer `HEAD`의 ancestor일 때만 기준선으로 읽고 현재 source를 항상 우선한다. 존재하지 않거나 Git 저장소가 아닌 자동 탐색 worktree는 경고 후 건너뛰며 `git worktree prune`이나 디렉터리 삭제를 실행하지 않는다. 사용자가 지정한 canonical이 잘못됐거나 다른 저장소이면 실패한다.

## 참조 문서

`chat`에서 구조 해석이 필요하면 [wiki-model.md](references/wiki-model.md)만 읽는다.

`init` 또는 `update`에서는 작업 전에 아래 파일을 순서대로 전부 읽는다.

1. [wiki-model.md](references/wiki-model.md)
2. [authoring.md](references/authoring.md)
3. [update-workflow.md](references/update-workflow.md)
4. [validation.md](references/validation.md)

plan의 `project_profile.id`가 `spring`이면 계획 해석과 source 조사 전에 [spring.md](references/spring.md)를 전부 읽는다. 다른 framework profile은 추론하거나 대신 적용하지 않는다.

## 불변 규칙

- 위키 탐색 깊이는 `홈 → area index → concept` 최대 2단계다.
- 빈 area를 만들지 않는다. home-only schema v2도 유효하다.
- 모든 concept는 `type`, `title`, `description`, `read_when` frontmatter와 `## 근거` source link를 가진다.
- area index는 helper가 관리한다. generated marker 내부를 직접 편집하지 않는다.
- 관련 concept는 관계 의미가 드러나는 문장으로 연결한다. 링크 개수는 강제하지 않는다.
- 홈의 `source_commit`은 위키가 설명하는 source 기준점, metadata의 `reviewed_commit`은 변경 불필요까지 확인한 기준점이다.
- source link는 홈의 `source_commit`에 해당하는 Git tree에 존재해야 한다.
- source와 연결되지 않은 변경은 문서화, 홈 backlog, 이유 있는 ignore 중 하나로 해소한다.
- 모든 repository coverage candidate는 `## 근거` source가 있는 documented, 홈 backlog 근거가 있는 backlog, 구체적 이유가 있는 ignored 중 하나로 plan에서 해소한다.
- Spring domain candidate는 후보별 전용 concept, 홈 backlog 근거, 구체적 ignore 중 하나로 해소한다. 하나의 concept로 여러 후보를 완료 처리하지 않는다.
- page·area index hash, source map, generated index는 현재 파일과 일치해야 한다.
- `HISTORY.md`는 helper만 갱신하며 일반 탐색·index·content hash 대상이 아니다. 실제 문서 변경 run만 최신순 항목을 추가하고 no-op은 건드리지 않는다. metadata의 `history_hash`가 삭제·수동 변경을 차단한다.
- warning은 보고 대상이다. error 또는 non-zero exit는 완료 실패다.

## 실행 순서

`init`과 `update`의 정확한 명령과 실패 복구 절차는 [갱신 절차](references/update-workflow.md)만 따른다. 이 파일에 명령을 복제하지 않는다.

핵심 순서:

1. Git root와 committed `HEAD` 기준점 고정, worktree 상태 확인
2. 문서 snapshot과 변경·repository coverage plan 생성
3. Spring profile이면 Spring 조사 지침 확인
4. 필요하면 legacy migration dry-run 후 적용하고 다시 계획
5. 문서 변경 run만 `_plan.md` 생성
6. 영향 page와 필요한 1-hop 후보 조사·작성
7. agent 안내 갱신. 공유를 명시한 경우 등록 worktree 안내도 갱신
8. finalize로 index·resolution·변경 이력·metadata 원자 확정
9. 최종 validator 실행

미커밋 source는 계획·조사·문서 근거에서 제외하고 plan의 `반영하지 않은 워크트리 소스`로 보고한다. 이전 `reviewed_commit` 이후 고정한 `HEAD`까지의 모든 커밋은 증분 검토 범위다. 현재 project-context 문서는 dirty여도 관리 대상으로 갱신한다. true `no-op`은 문서와 `_plan.md`를 만들지 않지만 agent 안내 확인과 review 기준점 확정은 수행한다.

## 도우미 계약

- `plan`: source 변경→영향 page, 변경 page→semantic 1-hop 후보, unmapped 변경, deterministic repository coverage, Spring domain inventory, local-only context drift, 구조 오류를 출력
- `write-plan`: coverage·drift resolution을 포함한 managed `_plan.md` 생성
- `migrate`: 기본 read-only; `--apply`일 때만 schema v2로 이동하며 기존 local drift는 plan 검토를 요구
- `sync-index`: 전체 tree를 읽고 누락 area index와 stale marker만 갱신
- `coverage-members`: pinned `HEAD`의 특정 bounded candidate만 펼치는 read-only 조사 명령
- `domain-members`: pinned `HEAD`의 특정 Spring domain candidate만 펼치는 read-only 조사 명령
- `finalize`: Git lineage와 plan resolution 확인, 실제 문서 변경 이력 추가, candidate metadata 검증, plan 삭제, metadata 원자 교체, 최종 검증
- `record`: 저수준 호환 명령. 정상 스킬 run은 `finalize` 사용
- `validate_project_context.py`: 현재 on-disk 최종 상태 검증

helper의 managed path override는 허용하지 않는다. 실패를 우회해 metadata를 수동으로 전진시키지 않는다.

## 완료 조건

- 필요한 page만 source 근거에 맞게 생성·갱신됨
- generated 홈/area index가 current
- unmapped change가 모두 해소됨
- repository coverage candidate가 모두 해소됨
- Spring domain candidate가 모두 해소됨
- foreign-history context 또는 미검토 local-only context 혼합이 없음
- `_plan.md`가 없음
- 실제 문서 변경이면 generated `HISTORY.md` 항목이 추가되고 no-op이면 이력이 불변
- metadata schema, Git 기준점, source map, page·area index hash, 전체 content hash가 current
- top-level agent marker가 current
- 공유를 명시한 경우 canonical과 유효한 consumer agent marker가 current이고 skip warning이 보고됨
- 최종 validator exit 0

## 완료 보고

다음만 간결히 보고한다.

문서 개수는 finalize·validator 출력의 `home`, `concepts`, `area indexes`, `documents`를 그대로 사용한다. metadata의 `pages`는 홈과 concept의 합계이므로 `pages`를 concept 수로 보고하지 않는다.

- 홈과 갱신한 concept page
- 변경 이력 추가 여부
- 생성·갱신한 area index
- agent 안내 변경 여부
- shared 또는 local-only 지속성 상태
- unmapped 처리 요약
- 검증 결과와 warning

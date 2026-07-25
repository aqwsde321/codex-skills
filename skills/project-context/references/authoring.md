# 작성 지침

## 소스 조사

`init`과 `update`는 실행 시작 시 고정한 committed `HEAD`를 source 기준으로 사용한다. 파일 목록·내용·검색 결과도 해당 Git tree에서 읽는다. 미커밋·untracked source는 존재하지 않는 것으로 취급한다.

저장소 지침에 정의된 코드 탐색 도구가 current worktree를 읽는다면 결과를 그대로 근거로 쓰지 않는다. worktree가 clean하거나 필요한 내용을 고정한 commit의 `git show`·`git grep` 결과와 대조한 경우에만 사용한다. 후보가 좁혀지면 필요한 committed 파일만 읽는다.

우선 후보:

- `AGENTS.md`, `CLAUDE.md`, `README.md`
- package/build manifest와 lockfile
- app entrypoint, route/controller, schema/migration
- tests/evals, CI, Docker, operational script
- 기존 docs, runbook, ADR
- plan의 affected, 1-hop candidate, unmapped 파일

init에서는 plan의 repository coverage candidate를 모두 검토한다. 표시된 sample은 방향을 잡는 용도이며 candidate 전체를 검토했다는 증거가 아니다. 고정한 tree의 `git ls-tree`, candidate root, entrypoint, 주요 호출·상태·테스트를 확인하고 각 candidate를 `documented`, `backlog`, `ignored`로 해소한다. candidate가 64개를 넘으면 helper는 가장 깊은 공통 directory의 sibling부터 결정적으로 병합하며, 더 가까운 경계에서 줄일 수 없을 때만 상위 경계로 올라간다. `group-*`는 `coverage-members`로 해당 candidate만 펼쳐 member 범위를 확인한다. inventory에서 제외된 private-key, credential, secret directory·복합 secret filename은 직접 열지 않는다.

coverage bucket 이름을 그대로 concept 이름으로 복사하지 않는다. concept taxonomy는 파일 배치가 아니라 실제 소유권, workflow, domain 경계에서 도출한다.

plan의 `project_profile.id`가 `spring`이면 [Spring 조사 지침](spring.md)을 적용한다. profile은 committed build·source·configuration 경로에서 만든 조사 힌트이며 문서 taxonomy가 아니다.

Spring init에서는 plan의 domain candidate도 모두 검토한다. sample로 방향을 잡고 필요한 후보만 `domain-members`로 펼쳐 module root, Controller·entity·service·외부 연동 member를 확인한다. helper는 pinned source의 최상위 Java/Kotlin 선언명만 기계적으로 읽으며 본문을 plan에 넣지 않는다. 서로 다른 실제 업무 경계는 각각 전용 concept로 작성한다. 초기 12개 soft cap을 이유로 합치지 않는다. heuristic이 같은 업무를 잘못 나눴거나 기술 경계를 업무 도메인처럼 잡았다면 source 근거를 확인한 뒤 backlog 또는 구체적 ignore로 명시한다.

init에서는 고정한 `HEAD`까지의 최근 `git log`, 선별적 `git show`와 `git blame`으로 핵심 workflow의 이유를 확인한다. 커밋 메시지만 근거로 쓰지 않는다. 기존 문서와 source가 충돌하면 committed `HEAD` source를 우선하고 확인되지 않은 내용은 `확인 필요`로 표시한다.

큰 repo에서 병렬 read-only 조사가 유용하면 좁은 area 단위로 나눈다. 최종 문장과 source 근거는 메인 agent가 직접 검증한다.

## 작성 원칙

- 파일 inventory보다 시스템이 왜 그렇게 작동하는지 설명한다.
- 제품·비즈니스 규칙, 상태 전이, 소유권, 변경 위험, 검증 방법을 기록한다.
- 주요 주장 가까이에 repo-relative Markdown source link를 둔다.
- 같은 개념은 한 canonical page에 쓰고 다른 page에서는 관계 문장으로 링크한다.
- 홈에 concept 상세를 복제하지 않는다.
- 현재 worktree의 기존 project-context 문서에서 정확한 문장과 사용자 추가 내용은 보존하고 stale한 주장만 고친다.
- formatting-only, wording polish, table reorder를 update 이유로 삼지 않는다.
- source 변경이 작으면 보통 영향 page도 작게 유지한다.
- page가 얇아도 독립 개념이면 유지할 수 있다. 근거·판단 가치가 없을 때만 합친다.
- 의미 없는 reciprocal link나 링크 수 채우기용 문장을 만들지 않는다. 링크만 있거나 `label: [A], [B]` 형태인 navigation 목록은 semantic 관계로 인정되지 않는다. `Depends on: [A]`, `Calls: [B]`처럼 관계 동작을 명시한 canonical label은 예외다.
- noncanonical `label:`로 시작해 마지막 링크에서 끝나는 행은 링크 사이 단어와 언어에 무관하게 navigation으로 판정한다. 관계를 표현하려면 canonical label을 쓰거나, label 없는 일반 문장으로 쓰거나, 마지막 링크 뒤에 설명을 이어 쓴다.
- canonical relation label을 `**...**` 또는 `__...__`로 강조해도 semantic 판정은 같다.

## 개념 문서 내용

필요에 따라 다음을 담는다.

- 무엇이며 왜 존재하는가
- 주요 actor, 상태, 데이터 흐름
- 정상·실패·보상 흐름
- 변경 시 함께 확인할 경계
- 실행·테스트·운영 검증
- 관련 concept와 관계 의미
- 미확정 사항
- `## 근거`

개념 page의 heading은 내용에 맞게 정한다. 홈은 validator와 작성 계약이 어긋나지 않도록 canonical H2를 쓴다.

- 모든 홈: `## 프로젝트 요약`, `## 변경 판단`
- single-page 홈 추가: `## 검증 방법`, `## 주요 흐름`

읽는 사람이 변경 판단을 내리는 데 필요한 정보만 쓴다.

## 문서화 백로그

source 변화가 중요하지만 이번 run에서 concept로 확정하기 이르면 홈의 optional `## 문서화 백로그`에 남긴다.

```md
- 정산 재처리 — 근거: [worker](../src/settlement/worker.ts) — 사유: 운영 재시도 정책 확인 필요
```

backlog는 source link와 구체적 사유가 필요하다. 단순히 page budget을 채우기 위한 대기열로 쓰지 않는다. 이후 해당 source가 바뀌면 내용을 문서화하거나 backlog 사유를 다시 확인한다.

## 금지 내용

- host absolute path
- secret, credential, 실제 private endpoint
- 긴 commit hash history나 전체 파일 목록
- source로 확인할 수 없는 추측
- generated index marker 수동 편집
- generated `HISTORY.md` 수동 편집
- source map만 있는 빈 concept page

긴 commit 이력은 홈·concept에 넣지 않는다. helper가 관리하는 `HISTORY.md`의 compact 검토 기준은 예외다.

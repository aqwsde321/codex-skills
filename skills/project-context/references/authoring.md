# 작성 지침

## 조사 기준

`init`과 `update`는 실행 시작 시 고정한 committed `HEAD`를 조사한다. 파일 목록·검색·본문 근거도 같은 tree에서 확인한다. current worktree를 읽는 탐색 도구의 결과는 pinned `git show`·`git grep`과 대조하기 전까지 근거로 쓰지 않는다.

우선 확인:

- 저장소 지침, README, build/package manifest
- app entrypoint, route/controller, schema/migration
- tests/evals, CI, Docker, 운영 script
- 기존 docs, runbook, ADR, glossary
- plan candidate의 scope와 member

sample path는 방향만 잡는다. candidate를 해소하려면 `plan --expand`로 member를 확인하고 route scope가 전체 member를 포함하게 한다. inventory에서 제외된 credential·secret·generated·vendored tree는 읽지 않는다.

커밋 이력은 현재 source만으로 이유를 판단하기 어려운 핵심 흐름에만 좁게 사용한다. 커밋 메시지만 사실 근거로 쓰지 않는다.

## 프로젝트별 생성 방식

고정 taxonomy나 문서 수를 적용하지 않는다. 다음 신호에서 최소 구조를 고른다.

| 저장소 신호 | 생성 방식 |
|---|---|
| 작고 응집된 단일 도구·라이브러리 | 홈 하나를 `single-page` guide로 사용 |
| 독립 소유권·변경 경계가 여러 개 | `multi-page` 홈과 area별 route 생성 |
| 규칙·상태 전이·실패 처리가 안정적 | guide route로 설명 |
| 구현이 흩어져 있거나 진입점·검색 순서가 더 안정적 | search route로 시작 위치·검색법·검증 위치만 기록 |
| monorepo·멀티모듈 | 제품·소유권·배포 경계를 area 후보로 삼고 공통 코드는 실제 소비 흐름에 연결 |
| docs/config/operations 중심 영역 | 설명을 억지로 만들지 않고 search-only area 허용 |
| Spring profile | 일반 coverage와 별도로 Spring 후보를 검토하고 [spring.md](spring.md) 적용 |
| glossary 존재 | exact canonical term을 `context_path + canonical_terms`로 연결 |
| 한국어 질문, 영어 코드 | 한국어는 `user_terms`, 실제 식별자는 `code_terms`로 분리 |

directory bucket이나 framework layer를 route taxonomy로 복사하지 않는다. Controller·Service·Repository별 문서보다 실제 workflow, domain, integration, operation 경계를 우선한다.

## Guide와 search 선택

guide는 본문이 source 재조사 비용을 줄이고 변경 판단을 보존할 때 만든다. 다음을 필요한 만큼 쓴다.

- 무엇이며 왜 존재하는가
- actor, 상태, 데이터 흐름
- 정상·실패·보상 흐름
- 함께 확인할 경계
- 실행·테스트·운영 검증
- 미확정 사항
- 정확한 `## 근거`

search는 설명이 빨리 stale되거나 질문마다 탐색 경로가 달라도 공통 시작점이 있을 때 만든다. `## 시작 위치`, `## 검색법`, `## 검증 위치`, `## 근거`를 짧게 유지한다. 검색 문자열은 실제 코드명·annotation·설정 key처럼 재현 가능한 단서를 사용한다.

guide와 search는 품질 등급이 아니다. 설명할 안정된 지식이 없는데 guide를 채우거나, 이미 합의된 핵심 규칙을 search로 숨기지 않는다.

## Term 작성

- `user_terms`: 사용자가 실제로 물을 표현. 첫 항목은 자기 route를 유일하게 고르는 대표 질문어, 이후는 한국어 동의어·업무 표현
- `canonical_terms`: glossary의 exact 용어. 의미를 복제하지 않음
- `context_path`: canonical term이 정의된 파일 하나
- `code_terms`: route scope의 pinned source에 실제로 존재하는 식별자
- `read_when`: 비슷한 route 사이의 의도 차이

예시:

```yaml
user_terms: ["주문 취소", "주문 철회"]
canonical_terms: ["Cancellation"]
context_path: CONTEXT.md
code_terms: ["CancelOrderCommand", "cancelOrder"]
read_when: 취소 가능 조건이나 환불·재고 복원 동작을 조사할 때
```

일반 단어를 넓게 넣으면 동률이 늘어난다. 첫 `user_terms`는 단독 lookup으로 자기 route에 roundtrip되는지 확인하고, route를 실제로 구분하는 구체 표현만 쓴다. `order`, `purchase`, `cancellation`이 코드에 없다면 `code_terms`가 아니라 user 또는 canonical term이다.

glossary 의미·경계가 불분명해도 project-context 안에서 새 정의를 만들지 않는다. 기존 exact term을 연결할 수 없으면 canonical fields를 생략한다. 서로 다른 정의가 충돌하거나 새 경계를 합의해야 할 때만 `$domain-modeling`을 사용한다.

## 작성 원칙

- 홈은 무엇이 어디 있는지만 알려주고 상세 내용은 route로 연결한다.
- 파일 inventory보다 시스템 동작과 변경 판단을 기록한다.
- 같은 설명은 한 guide에만 두고 다른 route에서는 관계와 탐색 순서만 적는다.
- 정확한 사용자 문장은 보존하고 pinned source와 충돌하는 주장만 고친다.
- formatting-only 변경을 update 이유로 삼지 않는다.
- source 변경 범위가 작으면 영향 route도 작게 유지한다.
- guide scope는 주장에 필요한 exact file 또는 feature directory만 둔다. technical layer 상위 directory로 coverage를 싸게 만족시키지 않는다. 좁힐 수 없으면 search를 쓴다.
- area index generated marker를 직접 편집하지 않는다.
- source scope link는 top-level bullet로만 둔다.

관련 route는 꼭 필요할 때 본문 문장으로 연결한다. 자동 semantic graph, reciprocal link 수, 고립 route 경고를 만들지 않는다. 영향 범위는 metadata source map과 current source로 판단한다.

## 금지 내용

- host absolute path
- secret, credential, 실제 private endpoint
- 전체 파일 목록이나 긴 commit history
- source로 확인할 수 없는 추측
- glossary 정의 복제
- generated index·metadata 수동 편집
- source scope만 있고 판단 가치도 검색법도 없는 빈 route

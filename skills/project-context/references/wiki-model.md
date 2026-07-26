# 위키 모델

## 문서 트리

```text
docs/project-context.md
docs/project-context/
├── HISTORY.md
├── <area>/
│   ├── index.md
│   └── <concept>.md
└── .metadata.json
```

`HISTORY.md`는 helper가 실제 문서 변경 run을 최신순으로 누적하는 generated 이력이다. 일반 위키 탐색, area index, concept 수, metadata `pages`·`indexes`, `content_hash`에서 제외한다. `_plan.md`는 write run 중에만 존재하는 임시 파일이다. 홈, 모든 `index.md`, `HISTORY.md`, `_plan.md`를 제외한 Markdown 문서는 concept page다. concept를 세 단계 이상 중첩하거나 `docs/project-context/` 바로 아래에 평면 page를 두지 않는다.

area 이름은 architecture, workflow, domain 같은 고정 enum이 아니다. 저장소의 실제 소유권과 탐색 경계를 따른다. concept가 없는 area와 index는 만들지 않는다.

초기 생성은 concept 최대 12개를 soft cap으로 삼고 최소 개수는 강제하지 않는다. 이후 실제 개념이 생길 때 확장한다. 단, Spring domain inventory가 찾아낸 서로 다른 업무 경계를 독립 concept로 해소할 때는 이 cap을 적용하지 않는다. page 수 자체보다 중복, semantic orphan, 근거 없는 얇은 page를 경계한다.

## 저장소 커버리지

helper는 고정한 committed Git tree의 context-relevant 파일을 겹치지 않는 directory bucket으로 나눈다. test, operations, docs, config 같은 큰 root는 별도 후보로 유지하고 source tree는 namespace를 압축한 뒤 필요한 범위만 분할한다. 64개를 넘으면 가장 작은 후보를 결정적으로 묶되 저장소 전체를 한 후보로 축소하지 않는다. 각 항목은 root, scope, file count, membership fingerprint, 최대 3개 sample만 plan에 표시한다. private-key·credential 후보와 명백한 dependency/build artifact는 inventory에서 제외하고 읽지 않는다.

coverage candidate는 문서 taxonomy가 아니다. 여러 candidate를 하나의 workflow나 domain concept로 설명할 수 있고, 하나의 candidate가 여러 concept의 근거가 될 수도 있다. concept 최소 개수는 여전히 강제하지 않는다.

각 candidate는 다음 중 하나로 해소한다.

- `documented`: 홈 또는 concept의 `## 근거`가 candidate member source를 사용함
- `backlog`: 홈의 `## 문서화 백로그` 한 항목에 candidate member source와 사유가 있음
- `ignored`: 문서 범위 밖인 구체적 이유가 있음

`pending`, 누락, 중복, 현재 Git tree와 다른 fingerprint의 candidate는 finalize 실패다. 최초 생성과 membership 변경은 `_plan.md` 없는 자동 확정을 허용하지 않는다. 이 gate는 directory 단위 대영역 누락을 줄이지만 semantic domain을 기계적으로 증명하지는 않는다. sample만 보지 말고 candidate root의 entrypoint, 소유권, 호출 흐름을 조사한다.

## Spring 도메인 완전성

Spring profile에서는 coverage와 별도로 Spring module 안의 committed Java/Kotlin production source에서 domain candidate를 만든다. feature package와 최상위 Controller·Service·Repository·entity·Client·Gateway type family를 기준으로 기술 layer를 가로질러 묶고, batch·외부 연동·보안 경계는 업무 key별 후보로 유지한다. root가 아닌 module 후보 ID는 처음부터 module qualifier를 포함하므로 같은 이름의 sibling 추가가 기존 ID를 바꾸지 않는다. 같은 이름도 module이 다르면 별도 후보며, 비-Spring sibling module은 제외한다. 후보는 결정적 조사 목록이며 업무 의미를 기계적으로 증명하지 않는다.

각 후보는 다음 중 하나로 해소한다.

- `concept`: 다른 후보와 공유하지 않는 concept page가 후보 member source를 `## 근거`로 사용함
- `backlog`: 홈의 `## 문서화 백로그`가 후보 member source와 구체적 사유를 사용함
- `ignored`: 업무 경계가 아닌 이유를 구체적으로 기록함

`pending`, 누락, fingerprint 변경은 finalize 실패다. 기존 종합 page 하나가 여러 후보 source를 포함해도 후보별 독립 concept로 자동 인정하지 않는다. 실제로 하나의 도메인이라면 중복 concept를 만들지 말고 잘못 분리된 후보를 이유와 함께 `ignored` 처리한다.

## 홈

`docs/project-context.md`는 router다. 프로젝트 개요, 전역 변경 주의점, 선택적 `## 문서화 백로그`, 최소 source 근거를 둔다. concept가 있는 multi-page wiki에서만 helper가 generated `## 컨텍스트 인덱스`를 둔다. body는 4,000자 이하로 유지한다.

```yaml
---
generated_by: project-context
source_commit: <canonical full Git object id>
updated_at: <YYYY-MM-DDTHH:MM:SS.mmmZ>
mode: single-page|multi-page
---
```

concept가 없으면 `single-page`, 하나 이상이면 `multi-page`다. home-only도 schema v2로 기록한다.

## 영역 인덱스

area index의 설명 frontmatter와 marker 바깥 소개 문장은 사람이 관리할 수 있다. marker 내부 목록은 helper만 관리한다.

```yaml
---
title: 결제
description: 결제 영역의 프로젝트 컨텍스트
read_when: 결제 관련 코드를 조사하거나 변경할 때
generated_by: project-context-index
---
```

```md
<!-- project-context:index:start -->
<!-- project-context:index:end -->
```

`sync-index`는 새 concept의 area index를 생성하고, 홈에는 area index만, area index에는 바로 아래 concept만 연결한다. multi-page 홈에 marker가 없으면 helper가 삽입하지만 한쪽 marker만 있거나 중복되면 write 전에 실패한다. 빈 index는 자동 삭제하지 않고 error로 보고한다.

## 개념 문서

```yaml
---
type: workflow
title: 주문 취소 흐름
description: 취소 조건과 환불·재고 복원 과정
read_when: 주문 취소 API나 환불 상태를 변경할 때
tags: [orders, refund]
---
```

`type`은 저장소에 맞는 자유로운 짧은 값이다. `title` 80자, `description`과 `read_when`은 각각 160자 이하 plain text다. concept title은 area와 무관하게 대소문자를 구분하지 않고 유일해야 한다. `tags`는 선택이다.

본문 heading은 고정하지 않는다. 개념의 목적, 흐름과 규칙, 변경 위험, 검증 방법, 관련 개념을 필요한 만큼 쓴다. `## 근거`와 repo-relative source link는 필수다.

## 의미 링크

관계를 설명하는 문장 안에서 concept를 연결한다.

```md
[환불 흐름](../payments/refund.md)은 주문 취소 승인 뒤 시작되며,
결제사 응답에 따라 보상 처리 상태가 달라진다.
```

semantic graph는 concept 본문 링크만 사용한다. 홈·area index navigation, generated marker, `## 근거` source link는 제외한다. incoming과 outgoing 이웃을 모두 1-hop 검토 후보로 사용한다. 후보는 읽고 영향 여부를 판단할 대상이지 자동 수정 대상이 아니다.

## 메타데이터 스키마 v2

`.metadata.json`의 핵심 필드:

- `generator`, `generator_version`, `schema_version`
- `updated_at`, `run_mode`
- `source_commit`, `source_commit_short`, `reviewed_commit`
- `primary_doc`, `pages`, `indexes`
- `doc_sources`, `doc_hashes`, `index_hashes`, `content_hash`, `history_hash`
- `unmapped_resolutions`
- `coverage_version`, `coverage_resolutions`
- `domain_inventory_version`, `domain_resolutions`

`pages`는 홈과 concept, `indexes`는 area index다. `doc_sources`와 `doc_hashes` key는 `pages`와 정확히 같고 `index_hashes` key는 `indexes`와 정확히 같아야 한다. `source_commit`과 `reviewed_commit`은 mutable ref나 short SHA가 아닌 canonical full object ID다.

coverage와 Spring domain candidate resolution은 metadata의 `reviewed_commit` tree에 고정한다. 본문이 설명하는 기준점은 `source_commit`이며, no-op review로 본문을 바꾸지 않아도 검토 기준은 `reviewed_commit`까지 전진할 수 있다.

## 변경 이력

finalize는 문서 본문 또는 generated index가 실제로 달라진 `init`·`update`에만 `HISTORY.md` 항목을 추가한다. 항목에는 실행 시각, 이전·현재 검토 commit, 추가·수정·삭제된 문서, committed source 변경 경로를 기록한다. 경로는 항목별 최대 12개만 표시하고 나머지는 개수로 요약한다. metadata 보정과 no-op 검토에서는 생성하거나 수정하지 않는다. metadata의 `history_hash`가 generator version upgrade 전후에도 파일 존재와 내용을 묶으므로 삭제·수동 변경은 검증에서 실패한다. 이 파일은 helper 전용이므로 직접 작성하지 않는다.

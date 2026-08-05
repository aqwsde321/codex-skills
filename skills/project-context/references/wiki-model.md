# 위키 모델

## 목차

- [문서 트리](#문서-트리)
- [홈](#홈)
- [영역 인덱스](#영역-인덱스)
- [Route frontmatter](#route-frontmatter)
- [Guide route](#guide-route)
- [Search route](#search-route)
- [용어 라우팅](#용어-라우팅)
- [Lookup read set](#lookup-read-set)
- [Source와 dependency](#source와-dependency)
- [Coverage resolution](#coverage-resolution)
- [Metadata schema v3](#metadata-schema-v3)
- [Domain modeling 경계](#domain-modeling-경계)

## 문서 트리

```text
docs/project-context.md
docs/project-context/
├── <area>/
│   ├── index.md
│   └── <route>.md
├── .metadata.json
└── _plan.json          # write run 중에만 존재
```

홈은 최초 안내, area index는 영역 router, route는 상세 guide 또는 source 검색법이다. 세 단계 이상 중첩하거나 `docs/project-context/` 바로 아래에 route를 두지 않는다. route 없는 area는 만들지 않는다.

area 이름은 고정 enum이 아니다. 저장소의 실제 소유권과 변경 경계를 따른다. route 수 목표도 두지 않는다. 질문을 정확히 라우팅하는 최소 문서만 만든다.

## 홈

`docs/project-context.md`는 짧게 유지한다. 프로젝트 역할, 주요 area, 전역 변경 판단, 최소 source 근거만 둔다. 상세 흐름과 파일 목록을 복제하지 않는다.

```yaml
---
generated_by: project-context
source_commit: <canonical full Git object id>
updated_at: <YYYY-MM-DDTHH:MM:SS.mmmZ>
mode: single-page|multi-page
title: 프로젝트 안내
description: 저장소 역할과 주요 변경 지점
read_when: 프로젝트 구조와 질문별 시작점을 찾을 때
---
```

route가 없으면 홈이 유일한 guide route다. 이때 아래 route 필드를 함께 선언한다.

```yaml
id: home
type: guide
user_terms: ["프로젝트 구조", "시작 위치"]
canonical_terms: []
code_terms: []
```

route가 하나 이상이면 `multi-page`다. multi-page 홈에는 `id`, `type`, `context_path`, term 배열을 두지 않는다. generated `## 컨텍스트 인덱스`에는 area index만 연결한다.

## 영역 인덱스

area index의 설명 frontmatter와 marker 바깥 소개는 사람이 관리할 수 있다. marker 내부는 helper가 guide와 search를 같은 형식으로 생성한다.

```yaml
---
title: 주문
description: 주문 생성·변경·취소 영역
read_when: 주문 관련 질문의 상세 route를 고를 때
generated_by: project-context-index
---
```

```md
<!-- project-context:index:start -->
<!-- project-context:index:end -->
```

search route만 있는 area도 유효하다. 빈 area index는 허용하지 않는다.

## Route frontmatter

모든 route가 다음 필드를 가진다.

```yaml
---
id: orders.cancel
type: guide
title: 주문 취소
description: 취소 조건과 환불·재고 복원 흐름
read_when: 주문 취소 동작이나 실패 처리를 변경할 때
user_terms: ["주문 취소", "주문 철회"]
canonical_terms: ["Cancellation"]
context_path: CONTEXT.md
code_terms: ["CancelOrderCommand", "cancelOrder"]
---
```

- `id`: route 전역에서 유일하고 안정적인 짧은 ID
- `type`: `guide` 또는 `search`
- `title`: 80자 이하 plain text
- `description`, `read_when`: 각각 160자 이하 plain text
- `user_terms`: 한국어 질문을 포함한 사용자 표현. 비어 있으면 안 되며 첫 항목은 자기 route를 유일하게 선택하는 대표 질문어
- `canonical_terms`: glossary의 정확한 용어. 선택
- `context_path`: canonical term이 정의된 repo-relative 파일. `canonical_terms`와 함께만 사용
- `code_terms`: 실제 route source 범위에 존재하는 식별자. 선택

term 필드는 JSON-compatible YAML 배열만 허용한다. 각 배열은 최대 32개, route 전체는 최대 64개다. `user_terms`·`canonical_terms`는 항목당 160자, `code_terms`는 120자 이하다. 제어·bidi 문자는 허용하지 않으며 각 배열 안에서 정규화 후 중복이면 오류다.

`canonical_terms`는 `context_path` 안의 `**정확한 용어**:` 블록과 정확히 한 번 일치해야 한다. Markdown anchor 안정성에 의존하지 않는다. `code_terms`는 설명용 번역어가 아니라 pinned `reviewed_commit` source에 실제로 존재하는 식별자만 쓴다.

## Guide route

guide는 source를 다시 전부 읽지 않고도 변경 판단을 내릴 수 있는 안정된 설명이다. 본문 heading은 내용에 맞게 정하되 정확한 `## 근거`를 둔다.

`## 근거`의 top-level repo-relative bullet link가 route source scope다.

```md
## 근거

- [취소 서비스](../../../src/orders/CancelOrderService.ts)
- [취소 테스트](../../../test/orders/CancelOrderService.test.ts)
```

scope는 파일 또는 디렉터리일 수 있다. 주장에 필요한 exact file 또는 feature directory만 포함한다. 기술 layer 상위 directory가 다른 업무 candidate까지 삼키면 파일로 좁히고, 안정적으로 좁힐 수 없으면 search route를 쓴다. sub-bullet, 다른 section의 링크, 서술 중 inline link는 scope로 세지 않는다.

## Search route

search는 안정적인 설명보다 시작 경로와 탐색법이 유용한 영역에 쓴다. 다음 H2 네 개만 계약으로 고정한다.

```md
## 시작 위치

- [주문 모듈](../../../src/orders)

## 검색법

- `CancelOrderCommand`의 생성자와 handler를 찾는다.
- 상태값을 쓰는 repository와 event consumer를 따라간다.

## 검증 위치

- 취소 service test와 API integration test를 확인한다.

## 근거

- [주문 모듈](../../../src/orders) — route를 유지한 source 근거
```

search route도 `## 근거`에 pinned `source_commit`에서 확인할 top-level repo-relative link를 둔다. route source scope는 `## 시작 위치` 링크만 사용하며 `## 근거`로 확장하지 않는다.

`code_terms`는 search route에서도 선택이다. validator는 네 canonical H2의 존재, visible non-empty 본문, source link만 기계적으로 검증하며 검색 단서의 의미적 구체성은 authoring review가 판단한다.

## 용어 라우팅

`.metadata.json.route_index`는 route frontmatter의 정규화된 projection이다. lookup은 다음 우선순위로 점수를 계산한다.

1. 질문 전체와 term이 같음
2. 더 긴 term
3. `user_terms` > `canonical_terms` > `code_terms`
4. 서로 다른 일치 term 수

route ID 사전순은 동률 출력 안정성에만 사용한다. `read_when`은 동률 후보의 의도를 구분하며 점수에 넣지 않는다. 각 route의 첫 `user_terms`는 단독 lookup에서 그 route를 유일하게 선택해야 한다. 나머지 term의 동률은 허용한다. 유일 1위는 한 route, 최대 3개 동률은 모든 후보, 3개 초과는 3개 preview와 area/home fallback만 반환한다.

## Lookup read set

helper가 무결성 검사를 위해 내부적으로 읽은 metadata·inventory·source 본문은 모델 입력이 아니다. 모델은 lookup JSON에서 다음 입력만 고른다.

- `mode: path`: 확인된 source 하나. 영향 질문에서 가장 구체적인 scope의 guide가 하나일 때만 `related_guide`도 읽고 최고점 동률이면 생략
- `routing`의 유일 primary: `route_href` 하나
- `guide_body_trusted: true`: route로 답하고 필요한 세부가 없을 때만 `source_paths`의 현재 source를 추가 확인
- `type: search` 또는 `guide_body_trusted: false`: route 안내에 따라 `source_paths`의 현재 source를 조사
- 최대 3개 동률: JSON의 `read_when`으로 하나를 고른 뒤 해당 route에 위 규칙 적용. 모든 후보 본문을 미리 읽지 않음
- primary가 없거나 lookup 실패: 반환된 area/home fallback 하나만 읽고 현재 source를 조사. 안전한 fallback이 없으면 context 문서를 열지 않음

## Source와 dependency

모든 route는 source scope를 가져야 한다. route dependency fingerprint는 다음을 묶는다.

- `route_id`와 `type`
- scope 안 source blob ID
- 선언한 `code_terms`
- `context_path`
- exact canonical term block hash

guide 본문 유효성의 기준은 `source_commit`, route·term·inventory 검토 기준은 `reviewed_commit`이다. explicit finalize에서 본문이 그대로 유효하다고 resolution하면 문서 편집이 없어도 `source_commit`을 pinned HEAD로 전진시킨다.

lookup의 `guide_body_trusted`는 `source_commit`이 current `HEAD`의 ancestor이고 route dependency scope에 `source_commit..HEAD` committed diff, staged·unstaged tracked change, 관련 untracked change, unsafe path가 모두 없을 때만 true다. 이 판정은 consumer worktree root에서 다시 수행한다.

## Coverage resolution

pinned tree에서 세 종류 candidate를 만든다.

- `coverage:<id>`: 저장소 대영역 누락 방지
- `spring:<id>`: Spring 업무 경계 조사
- `route:<id>`: 각 route dependency의 최신성 확인

모든 resolution은 같은 구조를 쓴다.

```json
{
  "id": "<plan의 id 그대로>",
  "fingerprint": "<sha256>",
  "resolution": "guide",
  "target_path": "docs/project-context/orders/cancellation.md",
  "reason_code": "",
  "reason": ""
}
```

- `guide`, `search`: `target_path`가 같은 type의 기존 route여야 하며 그 route scope가 candidate member 전체를 포함해야 함. Spring candidate는 자기 member source에 실제 존재하는 route `code_terms`가 하나 이상 필요함
- `excluded`: `target_path`는 비우고 허용된 `reason_code`와 구체적 `reason`이 필요함
- `pending`: plan에만 존재하며 finalize 불가

현재 excluded reason code는 heuristic 오탐용 `detector_false_positive` 하나다. vendor·generated·secret은 inventory 전에 필터링하며 excluded로 남발하지 않는다. route candidate는 자기 route로 해소한다. 하나의 업무 흐름을 heuristic이 여러 Spring candidate로 나눈 경우 같은 route를 공유할 수 있지만 각 candidate가 자기 member에 존재하는 route `code_term`을 하나 이상 제공해야 한다.

새 candidate, fingerprint 변경, inventory version 변경은 자동 승격하지 않고 `pending`으로 돌아간다. 같은 inventory에서 사라진 candidate는 자동 제거한다.

## Metadata schema v3

`.metadata.json`의 핵심 필드:

- `generator`, `generator_version`, `schema_version`, `inventory_version`
- `updated_at`, `run_mode`
- `source_commit`, `reviewed_commit`
- `primary_doc`, `pages`, `indexes`
- `route_index`, `route_dependencies`, `source_map`
- `doc_hashes`, `index_hashes`, `content_hash`
- `resolutions`

route frontmatter와 canonical source section이 route metadata의 원본이다. 홈·area index의 generated marker와 metadata index/map/hash는 helper가 다시 만들 수 있는 projection이다. `_plan.json`은 finalize 뒤 없어야 한다. tracked `HISTORY.md`, migration state, semantic graph는 schema v3에 없다.

## Domain modeling 경계

project-context는 사용자 표현, 기존 canonical term, 실제 code term과 경로를 연결한다. glossary 정의를 route에 복제하지 않고 `context_path + canonical_terms`만 저장한다. 코드명이 glossary와 달라도 오류가 아니다.

용어 의미, identity, aggregate 또는 업무 경계가 충돌하거나 새 합의가 필요할 때만 `$domain-modeling`을 사용한다. 단순히 glossary가 없다는 이유로 자동 호출하지 않는다.

# Codex Skills

자주 쓰는 workflow만 유지하는 Codex skill 모음이다. Matt Pocock 기반 skill과 프로젝트 고유 skill을 함께 두고, 검증에는 pstack의 증거 확인 방식을 선택적으로 적용한다.

## Skills

| Skill | 한국어 호출어 | 용도 |
| --- | --- | --- |
| `design` | `설계`, `설계리뷰` | 요구사항·계획을 확정하고 필요한 플로우·API 참조만 읽는다. |
| `grill-me` + `grilling` | `아이디어 검토` | 계획의 미확정 결정을 한 질문씩 검증한다. |
| `domain-modeling` | `도메인모델링`, `도메인 용어집` | 확정된 프로젝트 고유 용어와 드문 아키텍처 결정을 기록한다. |
| `wayfinder` | `웨이파인더` | 한 task에 담기지 않는 프로젝트를 결정 지도와 티켓으로 탐색한다. |
| `diagnosing-bugs` | `진단` | 재현 가능한 red-capable feedback loop부터 버그 원인을 좁힌다. |
| `tdd` | `TDD` | 동작 하나씩 실패 확인·최소 구현·작은 리팩터링과 재검증을 반복한다. |
| `code-review` | `코드리뷰` | 지정 범위의 Standards·Spec을 리뷰하고 필요한 자동 검증과 한계를 보고한다. |
| `create-verification-skill` | `검증 스킬 생성` | 프로젝트별 실행·증거·정리 절차와 기능 map을 갖춘 `verify-<app>` 스킬을 만든다. |
| `change-explainer` | `변경이해` | 명시한 비교 범위의 변경을 실행 흐름과 코드 근거 순서로 가르친다. |
| `exploration-trace` | `$exploration-trace` | 프로젝트 탐색의 검색·읽기 순서와 파일 근거를 기록한다. |
| `teach` | `학습 워크스페이스` | mission과 학습 기록을 유지하며 출처 기반 HTML lesson과 micro-world를 만든다. |
| `handoff` | `대화 인계` | 현재 대화를 중복·비밀 없이 압축해 다음 에이전트용 임시 문서로 만든다. |
| `project-context` | `프로젝트 컨텍스트 세팅` | source-grounded 프로젝트 문서와 compact 변경 이력을 생성·갱신·검증한다. |
| `port-processes` | `$port-processes` | 로컬 TCP 포트와 프로세스를 조회하고 명시 요청 시 개발 서버를 종료한다. |
| `solution-capture` | `해결기록` | 확인된 해결 지식을 `docs/solutions/`에 기록한다. |
| `skill-quality-review` | `스킬검증` | 현재 활성 skill 전체를 감사하고 위험하거나 지정한 skill을 심층 검증한다. |

번호 호출어는 사용하지 않는다. 전체 별칭과 라우팅은 `instructions/skill-shortcuts.md`에 있다.

설계 `$design`, 구현 `$tdd`, 검증 `$code-review`는 각각 명시 호출한다. 단계 간 자동 전환은 하지 않는다. `feature-flow-review`와 `api-design-review`의 핵심 점검은 `design/references/`로 통합했다. 학습용 `change-explainer`·`teach`는 유지한다.

`$create-verification-skill`은 프로젝트의 반복 검증 절차가 필요할 때 별도로 호출한다. 생성된 `verify-<app>`은 직접 호출할 수 있고, `$code-review`에서도 변경 관련 절차를 참고한다. 리뷰가 검증 스킬 생성·갱신을 자동 시작하지 않는다.

## Upstream Scope

아래 5개 디렉터리의 최초 포팅 기준은 `mattpocock/skills@9603c1cc8118d08bc1b3bf34cf714f62178dea3b`다.

- `grill-me`
- `grilling`
- `diagnosing-bugs`
- `tdd`
- `code-review`

`wayfinder`, `domain-modeling`, `handoff`, `teach`는 `mattpocock/skills@260225724133c4a204489599f04642aa089259a0`를 기준으로 한다. Wayfinder의 map, decision ticket, fog, frontier, claim 구조는 유지하고 tracker는 local Markdown으로 제한한다. 미설치 research 의존성은 Codex sub-agent로 치환한다. `handoff`는 OS 임시 문서라는 원본 경계를 유지하고, `teach`는 source-grounded 장기 학습 workspace와 lesson·reference·learning-record 구조를 유지한다.

`teach`의 변경 기반 학습은 `$change-explainer`를 증거 계층으로 사용한다. `codex-gpt-review`는 실제로 다른 에이전트나 세션에 넘길 때만 `$handoff`를 사용한다.

원본 MIT 고지는 [`LICENSES/mattpocock-skills-MIT.txt`](LICENSES/mattpocock-skills-MIT.txt)에 있다.

2026-12-01 정리에서는 Matt `fe3b143d813e0d9f0b22531e4e4c5f239745d643`의 질문·명세 분리 방식을 참고해 `design`을 추가했다. `tdd`는 테스트 경계 선택·실패 증거·작은 리팩터링을 로컬 규칙으로 보강했다. `code-review`는 기존 두 축과 WIP 범위를 유지하며 실행 검증·리포트를 추가했다. 최신 원본 전체를 교체한 것은 아니다.

`code-review/references/verification.md`는 [pstack](https://github.com/cursor/plugins/tree/43fc4fd50d73f4f32cca95cf8563a4c7b24b80c9/pstack)의 영향 범위·성능 측정·실행 증거 검증 방식을 참고한다. MIT 고지는 [pstack-MIT.txt](LICENSES/pstack-MIT.txt)에 보존한다. 한국어 별칭은 instruction 파일에서 관리한다.

`create-verification-skill`은 같은 pstack 버전의 동명 스킬을 Codex용으로 포팅했다. 프로젝트 설치 위치는 `.agents/skills/`를 기본으로 하고, 기존 자동 검사 우선·직접 UI/시각 검증은 개별 요청 시에만 허용·제품 코드 자동 수정 금지·미실행 절차의 초안 표시를 적용했다. 기능 map은 필요한 범위만 만들며 미설치 유지보수 스킬에 의존하지 않는다.

`diagnosing-bugs`의 JPA·transaction 재현 규칙은 운영 장애 오진을 막기 위한 로컬 확장이다.

`code-review`는 필요한 자동 검증을 실행하고 결과를 보고한다. source·테스트 수정과 커밋은 별도 요청으로 수행한다. 직접 UI 조작·시각 검증은 해당 작업의 명시 요청이 있을 때만 수행한다.

`code-review`는 사용 가능한 repository connector나 CLI로 이슈를 조회한다. 조회 수단이나 spec이 없으면 사용자에게 spec 위치를 묻는다.

## Repository Layout

```text
codex-skills/
├── AGENTS.md
├── README.md
├── LICENSES/
│   ├── mattpocock-skills-MIT.txt
│   └── pstack-MIT.txt
├── docs/
│   └── solutions/
│       └── README.md
├── hooks/
│   └── turn_usage_summary.py
├── instructions/
│   ├── docs.md
│   ├── codegraph.md
│   ├── git.md
│   └── skill-shortcuts.md
└── skills/
    ├── change-explainer/
    ├── exploration-trace/
    ├── code-review/
    ├── create-verification-skill/
    │   └── references/
    ├── diagnosing-bugs/
    │   └── scripts/
    │       └── hitl-loop.template.sh
    ├── domain-modeling/
    ├── design/
    │   └── references/
    ├── grill-me/
    ├── grilling/
    ├── handoff/
    ├── project-context/
    │   └── scripts/
    ├── port-processes/
    │   └── scripts/
    ├── skill-quality-review/
    ├── solution-capture/
    ├── teach/
    ├── wayfinder/
    └── tdd/
        ├── mocking.md
        └── tests.md
```

각 skill에는 `SKILL.md`가 있고, UI 메타데이터가 필요하면 `agents/openai.yaml`도 둔다.

## Installation

기존 설치를 교체한다면 옛 디렉터리를 먼저 빈 백업 경로로 이동한다. 아래 예시는 `~/.codex/skills`용이다. `~/.agents/skills`에 설치했다면 그 경로에서도 통합된 `feature-flow-review`·`api-design-review`를 백업 이동한다. 단순 덮어쓰기는 폐기된 스킬을 제거하지 않는다.

```bash
retired=$(mktemp -d /tmp/codex-skills-retired.XXXXXX)
for name in plan-grill diagnose tdd zoom-out review-fix-test feature-flow-review api-design-review; do
  if [ -d ~/.codex/skills/"$name" ]; then
    mv ~/.codex/skills/"$name" "$retired"/
  fi
done
```

```bash
mkdir -p ~/.agents/skills ~/.codex/instructions
cp -R skills/* ~/.agents/skills/
cp instructions/codegraph.md ~/.codex/instructions/
cp instructions/git.md ~/.codex/instructions/
cp instructions/skill-shortcuts.md ~/.codex/instructions/
```

개인 skill은 `~/.agents/skills`에 설치한다. `~/.codex/skills/.system`은 Codex 관리 영역이므로 수정하지 않는다.

다음 Codex task부터 새 skill 목록이 반영된다.

`solution-capture`를 프로젝트에서 쓰려면 해당 프로젝트에 `docs/solutions/`를 두고, 가능하면 이 저장소의 `docs/solutions/README.md` 규칙을 적용한다.

## Usage

```text
$design "승인 기능의 상태·권한과 API 계약 설계"
$tdd "확정한 승인 동작 구현"
$code-review main
$create-verification-skill "이 프로젝트의 반복 검증 절차 생성"
$grill-me
$domain-modeling
$wayfinder
진단
$change-explainer main
$exploration-trace 로그인 흐름을 파일·줄 범위와 함께 분석
$teach "이 변경을 운영 전에 설명할 수 있게 학습"
$handoff "다음 세션에서 테스트 실패부터 계속"
프로젝트 컨텍스트 세팅
$port-processes
$solution-capture
$skill-quality-review
$skill-quality-review skills/tdd
$skill-quality-review skills/
```

`$exploration-trace`는 원래 질문의 실제 탐색을 기록하고, 응답에 시간순 추적과 Mermaid 그래프를 포함한다. 문서 저장은 별도로 요청한다.

`$code-review`에는 `main`, `HEAD~1`, tag 같은 fixed point를 준다. 없으면 skill이 질문한다.

`$teach`는 한 번의 설명이 아니라 여러 세션에 걸친 학습 workspace를 만든다. commit·branch·diff를 배우는 경우 `$change-explainer`가 먼저 비교 범위와 근거를 고정한다.

`$handoff`는 portable 임시 문서를 만들 뿐 Codex task 자체를 생성·이동·인계하지 않는다.

`$skill-quality-review`는 대상이 없으면 현재 Codex 세션의 활성 skill 전체를 감사한다. skill 하나를 주면 개별 심층검사, 디렉터리를 주면 해당 suite 감사를 수행한다.

### 프로젝트 검증 절차 생성·사용·갱신

대상 프로젝트에서 호출한다. LLM이 코드·기존 테스트·CI를 조사해 검증 절차를 작성하고, 허용된 기능 하나를 실제 실행해 확인한다. 처음에는 자주 변경하거나 실패 비용이 큰 기능부터 작게 만든다.

| 시점 | 호출 예시 | 결과 |
| --- | --- | --- |
| 최초 생성 | `$create-verification-skill 결제 기능의 검증 절차를 만들어줘` | 기본적으로 `.agents/skills/verify-<app>/`에 실행·증거·정리 절차와 기능 map 생성 |
| 검증 실행 | `$verify-payment 결제·취소 검증` | 생성된 스킬 이름으로 관련 절차 실행·결과 보고 |
| 변경 리뷰 | `$code-review main` | 리뷰와 함께 기존 map의 변경 관련 검사 활용 |
| 절차 갱신 | `$create-verification-skill 기존 verify-payment를 현재 코드에 맞게 갱신해줘` | 기존 절차와 코드를 비교해 수정하고 수정한 절차의 실행 결과·한계 보고 |

`verify-payment`는 생성될 이름의 예시다. 내부 구현만 바뀌고 검사 방법이 같으면 갱신할 필요가 없다. 기능·API 계약·인증·필수 데이터·실행 명령이 바뀌면 관련 절차를 갱신한다. `code-review`는 불일치를 보고하며 자동 갱신하지 않는다.

실행하지 못한 절차는 초안/미검증으로 남고, 한 기능의 성공은 전체 map의 검증을 뜻하지 않는다. 부족한 제품 테스트는 별도 구현이 필요하다. 기본은 자동 검사이며 직접 UI 조작·시각 검증은 해당 작업에서 명시 요청한 경우에만 수행한다.

## Turn Usage Hook

턴 종료 시 현재 turn 토큰, 현재 대화 context 비율, 계정 전체 5시간/7일 quota 잔여율을 보고 싶으면 전역 hook으로 설치한다. 전역 설정은 한 번만 하면 다른 프로젝트에서도 적용된다.

```bash
mkdir -p ~/.codex/hooks
cp hooks/turn_usage_summary.py ~/.codex/hooks/turn_usage_summary.py
```

`~/.codex/config.toml`에 Stop hook을 추가한다.

```toml
# Turn usage summary hook
[[hooks.Stop]]
[[hooks.Stop.hooks]]
type = "command"
command = "python3 /Users/<user>/.codex/hooks/turn_usage_summary.py"
timeout = 5
```

Codex가 hook을 untrusted로 표시하면 Hooks 설정에서 trust한다. 이미 `~/.codex/config.toml`에 hook을 쓰고 있다면 `~/.codex/hooks.json`에는 hook을 두지 않는다. 같은 layer에서 `hooks.json`과 `config.toml` hook을 동시에 쓰면 `loading hooks from both ...; prefer a single representation for this layer` 경고가 난다.

`acct left`의 5시간/7일 quota 값은 계정 전체 잔여율이라 다른 대화와 프로젝트 사용량이 반영된다. 대화별 사용량으로 해석하지 않는다.

출력 예:

```text
Turn: 7,000 tok; ctx 9.93%; acct left 5h 96%, 7d 99%
```

## Global Instructions

`~/.codex/AGENTS.md` 또는 프로젝트 `AGENTS.md`에서 instruction 파일을 참조한다.

```md
## Additional Instructions

- Git/커밋 메시지 규칙은 `~/.codex/instructions/git.md`를 따른다.
- 스킬 호출어와 실행 보조 규칙은 `~/.codex/instructions/skill-shortcuts.md`를 따른다.
- 저장소 루트에 `.codegraph/`가 있으면 코드 탐색 전에 `~/.codex/instructions/codegraph.md`를 읽는다.
```

## Development

- upstream 갱신은 pinned commit과 로컬 확장을 비교한 뒤 필요한 변경만 반영한다. 기준 SHA는 실제 반영 범위를 기록하며, 로컬 보강을 원본 전체로 덮어쓰지 않는다.
- upstream 기반 skill 내부에는 한국어 호출어를 추가하지 않는다.
- 로컬 skill은 `skills/<skill-name>/` 아래에 둔다.
- 단축어는 `instructions/skill-shortcuts.md`에서만 관리한다.
- 공유 전 YAML frontmatter, `agents/openai.yaml`, upstream 대비 Codex 포팅 diff를 검증한다.
- 새로 작성하거나 수정한 skill은 공유 전 `$skill-quality-review <skill>`로 개별 품질 게이트를 통과시킨다. 전체 설치 구성을 점검할 때는 대상 없이 호출한다.

# Skill Shortcuts

번호 호출어는 사용하지 않는다. 이 파일은 자연어 별칭과 라우팅만 정의하며, 실행 절차는 각 `SKILL.md`를 따른다. Explicit-only skill은 자연어 별칭만으로 주입이 보장되지 않으므로 `$skill-name`으로 호출한다.

| 자연어 호출어 | Skill |
| --- | --- |
| `설계`, `설계리뷰` | `$design` |
| `아이디어 검토` | `$grill-me` |
| `진단` | `$diagnosing-bugs` |
| `TDD` | `$tdd` |
| `코드리뷰` | `$code-review` |
| `검증 스킬 생성` | `$create-verification-skill` |
| `변경이해` | `$change-explainer` |
| `학습 워크스페이스` | `$teach` |
| `대화 인계` | `$handoff` |
| `기능플로우리뷰` | `$design`의 플로우 점검 |
| `API리뷰` | `$design`의 API 계약 점검 |
| `프로젝트 컨텍스트 세팅` | `$project-context` |
| `도메인모델링`, `도메인 용어집` | `$domain-modeling` |
| `웨이파인더` | `$wayfinder` |
| `해결기록` | `$solution-capture` |
| `스킬검증` | `$skill-quality-review` |

## Routing

- 설계는 `$design`, 구현은 `$tdd`, 검증은 `$code-review`로 각각 직접 호출한다. 어느 단계도 다음 단계나 수정으로 자동 전환하지 않는다.
- `$create-verification-skill`은 별도 명시 호출로 프로젝트별 `verify-<app>` 절차를 만들 때만 사용한다. `$code-review`는 이미 있는 절차의 변경 관련 검사만 활용하고 생성·갱신을 자동 시작하지 않는다. 생성된 검증 스킬도 직접 호출할 수 있다.
- 기능 흐름·API 설계 요청도 `$design`으로 처리하며 필요한 참조만 읽는다. `$grill-me`는 코드 설계 외의 아이디어·계획 인터뷰에도 별도로 사용할 수 있다.
- `$design`, `$tdd`, `$code-review`, `$grill-me`, `$domain-modeling`, `$solution-capture`, `$skill-quality-review`, `$teach`, `$handoff`는 explicit-only다. 자연어 별칭만 쓰지 말고 `$` 호출을 사용한다.
- `$change-explainer`도 explicit-only다. `변경이해` 요청은 fixed point, `HEAD` 대비 현재 변경, patch/diff 중 하나의 비교 범위와 함께 `$change-explainer`로 호출한다.
- `$teach`는 여러 세션에 걸친 학습 workspace가 필요할 때 사용한다. 변경 기반 학습이면 내부에서 `$change-explainer`로 근거를 고정하고, 한 번의 diff 설명만 필요하면 `$change-explainer`만 사용한다.
- `$handoff`는 대화 상태를 임시 Markdown으로 넘길 때 사용한다. Codex task 자체의 생성·이동·인계는 native task 기능을 사용하며 이 skill과 혼동하지 않는다.
- `$domain-modeling`은 확정된 프로젝트 고유 용어를 `CONTEXT.md`에 기록한다. 빈 용어집은 미리 만들지 않는다.
- `$wayfinder`는 한 task에 담기지 않는 불확실한 프로젝트를 결정 지도와 티켓으로 탐색할 때만 명시 호출한다.
- `$skill-quality-review`는 대상이 없으면 현재 세션의 활성 skill 전체, skill 하나를 주면 개별 심층검사, 디렉터리를 주면 해당 suite를 감사한다.
- `코드리뷰`는 fixed point부터 `HEAD`와 현재 작업트리까지 Standards와 Spec을 보고한다. fixed point가 없으면 묻는다.
- `$code-review`는 관련 자동 검증을 실행하고 Standards·Spec 및 검증 근거·한계를 보고한다. finding 수정·커밋은 별도 요청으로 수행한다. 브라우저 직접 조작·시각 검증은 해당 작업에서 명시 요청한 경우에만 수행한다.

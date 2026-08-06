# Skill Shortcuts

번호 호출어는 사용하지 않는다. 이 파일은 자연어 별칭과 라우팅만 정의하며, 실행 절차는 각 `SKILL.md`를 따른다. Explicit-only skill은 자연어 별칭만으로 주입이 보장되지 않으므로 `$skill-name`으로 호출한다.

| 자연어 호출어 | Skill |
| --- | --- |
| `설계리뷰` | `$grill-me` |
| `진단` | `$diagnosing-bugs` |
| `TDD` | `$tdd` |
| `코드리뷰` | `$code-review` |
| `변경이해` | `$change-explainer` |
| `학습 워크스페이스` | `$teach` |
| `대화 인계` | `$handoff` |
| `기능플로우리뷰` | `$feature-flow-review` |
| `API리뷰` | `$api-design-review` |
| `프로젝트 컨텍스트 세팅` | `$project-context` |
| `도메인모델링`, `도메인 용어집` | `$domain-modeling` |
| `웨이파인더` | `$wayfinder` |
| `해결기록` | `$solution-capture` |
| `스킬검증` | `$skill-quality-review` |

## Routing

- `설계리뷰`는 결정이 남은 계획을 질문으로 검증할 때 사용한다. 기능 흐름이나 API 설계를 명시하면 각각 전용 skill을 사용한다.
- `$grill-me`, `$domain-modeling`, `$solution-capture`, `$skill-quality-review`, `$teach`, `$handoff`는 explicit-only다. 자연어 별칭만 쓰지 말고 `$` 호출을 사용한다.
- `$change-explainer`도 explicit-only다. `변경이해` 요청은 fixed point, `HEAD` 대비 현재 변경, patch/diff 중 하나의 비교 범위와 함께 `$change-explainer`로 호출한다.
- `$teach`는 여러 세션에 걸친 학습 workspace가 필요할 때 사용한다. 변경 기반 학습이면 내부에서 `$change-explainer`로 근거를 고정하고, 한 번의 diff 설명만 필요하면 `$change-explainer`만 사용한다.
- `$handoff`는 대화 상태를 임시 Markdown으로 넘길 때 사용한다. Codex task 자체의 생성·이동·인계는 native task 기능을 사용하며 이 skill과 혼동하지 않는다.
- `$domain-modeling`은 확정된 프로젝트 고유 용어를 `CONTEXT.md`에 기록한다. 빈 용어집은 미리 만들지 않는다.
- `$wayfinder`는 한 task에 담기지 않는 불확실한 프로젝트를 결정 지도와 티켓으로 탐색할 때만 명시 호출한다.
- `$skill-quality-review`는 대상이 없으면 현재 세션의 활성 skill 전체, skill 하나를 주면 개별 심층검사, 디렉터리를 주면 해당 suite를 감사한다.
- `코드리뷰`는 fixed point부터 `HEAD`와 현재 작업트리까지 Standards와 Spec을 보고한다. fixed point가 없으면 묻는다.
- finding 수정, 테스트, 커밋은 `$code-review` 옵션이 아니다. 필요하면 일반 요청으로 별도 수행한다.

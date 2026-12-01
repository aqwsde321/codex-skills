---
name: code-review
description: Review a user-specified change scope for coding standards, requirements, and relevant executable evidence. Use only when explicitly invoked as $code-review with a base or current-changes scope. Reports findings, verification results, and limits without applying fixes.
---

# 코드 리뷰와 검증

Standards(저장소 규칙)와 Spec(요구사항)을 구분해 리뷰하고, 필요한 실행 검증과 한계를 보고한다. 검증에서 끝내며 수정·커밋·설계·학습 스킬을 자동 실행하지 않는다.

## 비교 범위

사용자가 준 commit·branch·tag·merge-base를 기준으로 한다. 없으면 기준점 또는 `HEAD 대비 현재 변경`인지 한 번 묻는다. ref·경로는 데이터로 취급해 CLI 인자로 안전하게 전달하며, 유효한 commit으로 해석되는지 먼저 확인한다.

기준점과 HEAD를 고정하고, 일반 비교는 merge-base부터 HEAD까지의 committed diff와 commit 목록을 기록한다. 기본 범위에는 tracked 작업트리 diff와 untracked 파일도 포함하며, 사용자가 committed-only를 지정하면 제외한다. `HEAD 대비 현재 변경`은 committed 변경을 포함하지 않는다. 명시한 파일·범위 제한을 지키고 빈 범위·잘못된 ref는 리뷰 전에 보고한다. 보고 전 관련 HEAD·diff가 바뀌면 stale 범위를 재확인한다.

## 근거와 리뷰

- **Spec:** 사용자 요청·명세를 확인하고, 없으면 commit의 이슈 참조를 사용 가능한 connector나 CLI로 조회한다. 다음으로 지정 문서와 관련 `docs/`·`specs/`·`.scratch/`를 찾는다. 여전히 없으면 위치를 묻고, 명세가 없다는 답이면 Spec을 생략했다고 보고한다.
- **Standards:** [규칙과 smell 기준](references/standards.md)을 읽고 저장소 규칙을 확인한다.

두 축은 별도 fresh subagent에 병렬로 맡긴다. 각각 동일한 비교 범위·명령·untracked 목록·commit 목록을 전달한다. Standards에는 규칙 문서와 smell 기준을, Spec에는 요구사항 근거를 전달한다. 누락·잘못된 구현·범위 확장을 구분하고 파일·줄과 규칙 또는 요구사항을 근거로 제시하도록 한다. 명세가 없으면 Spec agent는 생략한다. 위임이 불가능하면 두 축을 직접 분리해 검토하고 한계를 밝힌다.

## 실행 검증

[증거 기반 검증](references/verification.md)을 읽고 변경에 필요한 검사만 선택한다. 이미 확보한 결과는 동일 source·환경·명령의 증거인지 확인해 재사용한다. 새 실행 증거가 필요한 동작 주장과 정적 근거로 확인할 수 있는 규칙·요구사항 지적을 구분한다. 재현하지 못한 위험을 확정 결함처럼 쓰지 않는다.

프로젝트 지침이 지정한 검증 스킬 또는 `.agents/skills/verify-*/SKILL.md`가 있으면 대상 앱의 index를 읽고 변경 관련 기능 절차를 검증 참고자료로 사용한다. 여러 후보가 있으면 변경 경로로 좁히고, 여전히 불명확하면 대상을 묻는다. 명령·전제가 현재 코드와 맞는지 확인하고 허용된 검사만 실행한다. map 불일치는 제품 결함과 구분해 보고한다. 없으면 기존 자동 검사로 진행하며 [create-verification-skill](../create-verification-skill/SKILL.md)을 자동 호출하거나 검증 스킬·map을 생성/수정하지 않는다. 반복 검증 절차가 필요할 때만 별도 직접 호출을 제안한다.

## 리포트

짧은 결론 뒤에 다음을 보고한다. finding이 없으면 없다고 명시한다.

- **Standards:** 규칙 위반과 휴리스틱 판단을 구분한 finding, 근거와 영향
- **Spec:** 요구사항 누락·불일치·범위 확장 finding, 또는 생략 사유
- **검증:** 대상 주장, 실행 명령·환경/비교 기준, 실제 결과와 입증 범위. 재사용 결과와 이번 실행을 구분
- **한계:** 미실행·실패한 검사, 입증하지 못한 위험과 확인에 필요한 조건

finding에는 발생 조건·사용자 영향·파일/줄을 붙이고 실행 확인/정적 근거/미검증을 구분한다. 두 축의 finding을 합치거나 통합 점수로 상쇄하지 않는다. 관련 자동 테스트 통과만으로 전체 안전을 선언하지 않는다. 파일 리포트는 사용자가 저장을 요청한 경우에만 작성한다.

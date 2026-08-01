# Finalize

검토 루프가 끝난 뒤 결과를 정리하고 채팅명을 처리한다.

## 반환 계약

```yaml
status: SUCCESS | PARTIAL | NEEDS_USER_DECISION | FAILED
state: DONE | NEEDS_USER_DECISION | BLOCKED
review_chat_url: "..."
chat_origin: selected_open_tab | supplied_url | created_by_skill
conversation_summary: ""
chat_rename_status: RENAMED | UNAVAILABLE | FAILED | SKIPPED
selected_model: "..."
selected_reasoning_level: "..."
rounds_used: 0
accepted_findings: []
rejected_findings: []
remaining_risks: []
verification: []
recommended_chat_title: "YYYY-MM-DD | 작업내용 | 상태"
handoff_prompt: ""
```

## 결과 보고

다음을 간결하게 반환한다.

- 상태와 사용한 라운드 수
- 수용·거부·미해결 finding
- 실행한 테스트 또는 검증
- 남은 위험
- 사용자 판단이 필요한 항목
- `review_chat_url`
- 기존 대화를 사용했다면 `conversation_summary`
- 실제 선택된 모델과 추론 수준
- 추천 채팅명

## 채팅명

추천 형식:

```text
YYYY-MM-DD | 작업내용 | SUCCESS
YYYY-MM-DD | 작업내용 | PARTIAL
YYYY-MM-DD | 작업내용 | NEEDS_USER_DECISION
```

`allow_chat_rename: auto`이면 `chat_origin: created_by_skill`인 대화만 변경한다. `selected_open_tab`과 `supplied_url`은 사용자가 현재 요청에서 `allow_chat_rename: true`를 명시하지 않는 한 보존하고 `chat_rename_status: SKIPPED`를 기록한다. 변경이 허용되면 최종화 단계에서 한 번만 시도하며 같은 채팅의 다음 라운드에서는 다시 바꾸지 않는다.

변경 절차:

1. 현재 `review_chat_url`과 일치하는 사이드바 채팅 행을 찾는다.
2. 그 행을 hover 또는 마우스로 가리켜 행 내부의 실제 `…` 옵션 버튼을 표시한다. 페이지 상단 메뉴나 숨겨진 버튼을 추측해 사용하지 않는다.
3. 해당 행의 `…`을 클릭한다. 메뉴 없이 행만 활성화되면 현재 화면 상태를 다시 확인한 뒤 같은 행의 보이는 `…`을 다시 클릭한다. 이후 보이는 `이름 바꾸기` 메뉴 항목을 클릭한다.
4. 보이는 `채팅 제목` 입력 상자에 `recommended_chat_title`을 입력하고 Enter 또는 보이는 저장 동작을 실행한다.
5. 사이드바 행과 페이지 제목에 정확한 제목이 표시되는지 확인한다.

현재 DOM에 채팅 행이나 이름 변경 컨트롤이 보이지 않으면 다른 selector나 숨은 UI를 추측하지 않는다. `chat_rename_status: UNAVAILABLE`로 기록하고 `recommended_chat_title`을 반환한다. 입력·저장·사후 검증이 실패하면 `chat_rename_status: FAILED`로 기록하며 변경 성공으로 보고하지 않는다. 현재 Codex 채팅을 대상으로 이름 변경을 시도하지 않는다.

웹GPT 검토 채팅과 현재 Codex 작업의 이름은 별개다. 어떤 대상을 바꿀지 지정되지 않았으면 웹GPT 검토 채팅만 대상으로 한다.

## 새 검토 인계

독립 검토가 필요하지만 새 채팅을 만들 수 없으면 다음 정보를 포함한 `handoff_prompt`를 반환한다.

```text
작업 목표
확정된 요구사항
현재 artifact 또는 diff
이전 라운드의 수용·거부·미해결 finding
검증 결과
이번 검토자의 역할
완료 기준
```

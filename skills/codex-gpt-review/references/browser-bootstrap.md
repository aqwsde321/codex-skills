# Browser Bootstrap

검토 루프가 사용할 인증된 ChatGPT 검토 대화를 준비한다.

## 절차

1. `allow_browser_review`가 `true`인지 확인한다. 아니면 브라우저를 열지 말고 `FAILED`를 반환한다.
2. `SKILL.md`가 지정한 인앱 브라우저 스킬의 인증 세션은 재사용하되, 현재 Codex 원본 대화와 분리된 새 브라우저 탭을 사용한다.
3. `review_chat_url`이 있으면 새 탭에서 해당 대화로 이동하고, 없으면 새 탭에서 `https://chatgpt.com/`을 연다. 현재 Codex 대화 탭은 탐색하거나 검토 대상으로 사용하지 않는다.
4. 로그인 상태를 눈에 보이는 페이지 상태로 확인한다.
5. 로그인되어 있지 않으면 자격 증명을 입력하지 말고 다음을 반환한다.

```yaml
state: LOGIN_REQUIRED
next_action: "인앱 브라우저에서 ChatGPT에 로그인한 뒤 같은 작업을 재개하세요."
```

6. 사용자가 로그인한 뒤 페이지를 다시 확인한다.
7. 새 대화를 만들기 전에 `SKILL.md`의 모델·추론 설정 규칙을 적용한다.
8. `review_chat_url`이 없었던 최초 실행이면 `allow_new_chat: true`인지 확인한다. `false`이면 새 대화를 만들지 말고 `NEEDS_USER_DECISION`을 반환한다.
9. 허용된 경우 새 ChatGPT 대화를 만든다.
10. 새 대화의 URL과 실제 선택된 모델·추론 수준을 기록한다.
11. 이후 검토 라운드에서는 이 URL과 같은 탭·대화를 재사용한다.

## Bootstrap 반환

준비가 완료되면 최소한 다음을 반환한다.

```yaml
status: SUCCESS | FAILED | NEEDS_USER_DECISION
state: READY | LOGIN_REQUIRED | BLOCKED
review_chat_url: "..."
selected_model: "..."
selected_reasoning_level: "..."
handoff_prompt: ""
```

최초 검토 채팅을 만든 뒤에는 같은 목적의 라운드에서 새 탭이나 새 대화를 만들지 않는다. 새 대화는 독립 관점·전문 검토·컨텍스트 과대 조건에서만 만든다.

## 새 대화를 만드는 조건

최초 실행 또는 다음 조건에서만 새 대화를 만든다. 항상 `allow_new_chat: true`를 먼저 확인한다.

- 독립적인 관점의 재검토가 명시됨
- 보안·성능처럼 전문 검토가 필요함
- 기존 대화 컨텍스트가 검토에 방해될 정도로 커짐

같은 목적의 수정 검증이면 새 대화를 만들지 않는다.

## 실패 처리

- CAPTCHA, 추가 인증, 권한 요청이 보이면 사용자 확인 없이는 진행하지 않는다.
- 로그인 후에도 ChatGPT 대화를 만들 수 없으면 `FAILED`와 handoff prompt를 반환한다.
- URL·탭이 사라지면 현재 브라우저 세션에서 탭을 다시 확인한다. 다른 브라우저로 몰래 전환하지 않는다.
- 모델·추론 수준을 확인할 수 없으면 추측하지 말고 `model_fallback` 또는 `NEEDS_USER_DECISION`으로 처리한다.

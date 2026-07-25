# JPA / Transaction 장애 진단

이 규칙은 일반적인 최소 check 지침보다 우선한다.

## 재현과 근거

- 운영 에러는 테스트나 최소 재현으로 원인을 먼저 확인한다.
- `LazyInitializationException`, stale entity, dirty checking 누락, bulk update/delete 문제는 통합테스트로 재현한다.
- Mockito 단위 테스트만으로 JPA lazy/transaction 문제를 검증했다고 판단하지 않는다.
- 재현 테스트를 만들기 어렵다면 로그, 스택트레이스, SQL, 트랜잭션 경계, 데이터 상태를 근거로 원인 가설과 검증 한계를 명시한다.

## 변경 제약

- 재현 없이 쿼리, `JOIN FETCH`, `@EntityGraph`, fetch type, transaction, lazy 설정을 추측으로 바꾸지 않는다.
- `@Modifying(clearAutomatically = true)`는 현재 트랜잭션의 영속성 컨텍스트 전체를 비운다. 호출 이후 기존 엔티티나 lazy proxy를 계속 쓰는지 확인한다.
- bulk update/delete 이후 알림, 이벤트, 외부 API 요청 input을 만들 때는 엔티티를 넘기지 않는다. 필요한 값을 미리 스냅샷으로 뽑거나 다시 조회한다.
- `@SpringBootTest + MockMvc + @Transactional` 테스트는 운영 요청과 달리 같은 영속성 컨텍스트가 남을 수 있다. 요청 전 필요한 id와 시간을 뽑고 `em.flush(); em.clear();`로 요청 경계를 만든다.
- 수정 커밋에는 가능한 한 재현 테스트와 회귀 테스트를 함께 포함한다.

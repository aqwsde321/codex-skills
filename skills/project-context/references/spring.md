# Spring 조사 지침

plan의 `project_profile.id`가 `spring`일 때만 적용한다. framework 설명서가 아니라 저장소별 실행·업무 경계 조사 순서다.

## 범위

pinned committed tree의 `module_roots`, `manifests`, `entrypoints`, `configuration_files`, `capabilities`, `inspection_targets`를 확인한다. profile은 탐색 후보이며 기능 활성화나 업무 의미의 증거가 아니다.

Spring domain inventory는 Spring module의 production Java/Kotlin source만 사용한다. entrypoint와 공통 namespace, feature package, Controller·Service·Repository·entity·Client·Gateway 최상위 선언을 업무 key별로 묶는다. test·generated·credential·비-Spring sibling module은 제외한다.

Gradle Spring module의 runtime project dependency는 재귀적으로 따라가 domain-library module을 포함한다. `compileOnly`, annotation processor, kapt, test dependency는 제외한다. custom `projectDir`, convention plugin 내부 dependency, Maven reactor 연결이 자동 profile에 없으면 일반 coverage candidate로 조사한다.

## 후보 해석

Spring candidate는 완성된 taxonomy가 아니다. `plan --expand '<spring:...>'`로 member를 확인한다.

- 독립 업무 경계면 전용 guide 또는 search route를 만든다.
- Controller·Service·Repository 같은 기술 layer를 route 이름으로 복사하지 않는다.
- package-by-layer에서도 같은 feature의 controller, entity, service가 한 흐름인지 확인한다.
- `api/vN`, `service/impl` 같은 기술 container를 업무 key로 쓰지 않는다.
- Client·Gateway·Connector·Adapter는 외부 연동 경계 후보로 확인한다.
- batch configuration·tasklet, security provider·converter·filter는 type 이름의 업무 key를 우선한다.
- JPA·Mongo entity는 실제 identity와 lifecycle이 다르면 별도 업무 후보로 유지한다.
- configuration·utility·mapper는 독립 업무 route를 만들지 말고 소비 흐름에 연결한다.
- 같은 이름도 module이 다르면 각각 검토한다.
- 하나의 업무 흐름을 heuristic이 여러 candidate로 나눴다면 같은 route로 합칠 수 있다. 각 candidate member에 실제 존재하는 식별자를 그 route의 `code_terms`에 하나 이상 둔다.

heuristic이 하나의 업무를 잘못 나누거나 기술 묶음을 업무처럼 잡으면 억지 route를 만들지 않는다. `resolution: excluded`, `reason_code: detector_false_positive`, 구체적 `reason`으로 해소한다. 실제 의미·identity·경계가 충돌해 새 합의가 필요하면 project-context에 정의를 만들지 말고 `$domain-modeling`을 별도로 사용한다.

각 Spring candidate의 guide/search route는 후보 member 전체를 source scope로 포함해야 한다. 같은 route를 공유해도 각 candidate가 자기 member source에 존재하는 route `code_term`으로 구분돼야 한다. 다른 업무 candidate를 함께 덮는 technical layer 상위 directory를 scope로 쓰지 않는다. page 수를 줄이기 위한 무관한 candidate 병합은 허용하지 않는다.

## 조사 순서

1. manifest에서 Spring Boot·Java/Kotlin 버전과 실제 starter, persistence, migration, operations dependency를 확인한다.
2. `@SpringBootApplication`, component scan, configuration import 경계를 확인한다.
3. `application*`, `bootstrap*`, `logback-spring.xml`의 key 구조와 profile·import를 확인한다. 값은 복사하지 않는다.
4. 설정 key를 `@ConfigurationProperties`, `@Value`, configuration bean 같은 실제 consumer와 연결한다.
5. profile에서 확인된 capability의 흐름만 조사한다.

Gradle version catalog는 pinned `gradle/libs.versions.toml`의 실제 alias로 해석한다. `apply false`와 test dependency는 활성 capability로 세지 않는다. runtime 값이 외부 환경이나 config server에서 공급되면 `확인 필요`로 남긴다.

## Capability별 확인점

- `web`, `reactive-web`: controller → validation → service → persistence·external client → exception response
- `security`: filter chain, authentication source, authorization, CORS/CSRF, method security, test boundary
- `data-jpa`, `mybatis`: transaction, entity/mapper ownership, bulk write, lazy state, migration/schema
- `batch`: job/step 또는 scheduler entrypoint, restart, 중복 실행, 실패 복구, 운영 실행법
- `scheduling`: trigger, lock/concurrency, timezone, retry, idempotency
- `messaging`: producer/consumer, acknowledgement, retry, dead-letter, 중복 처리
- `flyway`, `liquibase`: 적용 순서, runtime schema expectation, rollback·호환 경계
- `actuator`: health/readiness, metric·logging, 노출 경계

## Route 선택

상태·transaction·security·실패 규칙이 안정적이면 guide로 작성한다. 여러 annotation, bean, 설정, consumer를 매번 따라가야 하고 안정된 설명보다 탐색 절차가 유용하면 search로 작성한다.

홈에는 Spring 자체 설명보다 애플리케이션 역할, 주요 업무 area, 전역 변경 위험만 둔다. configuration 파일을 전부 나열하지 않고 동작 판단에 필요한 시작 위치와 consumer만 route scope에 넣는다. profile capability가 source에서 확인되지 않으면 사실로 주장하지 않는다.

# Spring 조사 지침

plan의 `project_profile.id`가 `spring`일 때만 읽는다. Spring 지식을 설명하는 문서가 아니라, 저장소별 설정과 실행 경계를 빠뜨리지 않기 위한 조사 순서다.

## 원칙

- profile의 `module_roots`, `manifests`, `entrypoints`, `configuration_files`, `capabilities`, `inspection_targets`를 고정한 committed tree에서 확인한다.
- Controller, Service, Repository 같은 기술 layer를 그대로 concept taxonomy로 만들지 않는다. 실제 domain, request workflow, batch lifecycle, integration boundary를 canonical concept로 삼는다.
- profile은 조사 후보이지 사실의 증거가 아니다. dependency와 경로만으로 기능이 활성화됐다고 단정하지 않고 설정·consumer·test를 함께 확인한다.
- 자동 profile inventory는 configuration 내용을 열지 않고 경로만 기록한다. 문서 조사에서는 key 구조와 source consumer만 확인하며 secret, credential, token, 실제 private endpoint 값을 출력하거나 문서에 복사하지 않는다.
- domain inventory는 profile의 Spring module 범위 안에서 고정한 tree의 production Java/Kotlin source만 사용한다. entrypoint와 sibling package의 공통 namespace, 기술 package 뒤의 업무 segment, 최상위 type 선언을 기준으로 layer를 가로질러 묶고, test·generated·credential·비-Spring sibling module은 읽지 않는다.
- Gradle Spring module과 ancestor `subprojects`·`allprojects` block의 runtime `project(":domain")`·`projects.domain` 의존성은 재귀적으로 따라가 순수 domain-library module도 범위에 넣는다. `compileOnly`·annotation processor·kapt·test dependency는 제외한다. settings의 custom `projectDir` 매핑, convention plugin 내부 의존성, Maven reactor library 연결은 자동 해석하지 않으므로, 그런 구조가 실제 domain을 소유하면 coverage 근거로 별도 concept/backlog를 남기고 이 규칙을 확장한다.

## 도메인 후보 검토

- `domain_candidates`는 업무 taxonomy 초안이다. directory coverage와 목적이 다르다.
- `sample_paths`만으로 완료 판단하지 않는다. 필요한 후보는 `domain-members`로 펼쳐 진입점, 상태 모델, 주요 service와 repository 소유권을 확인한다.
- 실제로 독립된 업무 경계면 후보별 concept를 만든다. 하나의 종합 문서로 여러 후보를 완료 처리하지 않는다.
- package-by-layer 저장소에서도 같은 feature 이름의 Controller·entity·service가 한 후보로 합쳐졌는지 확인한다.
- `api/vN`, `service/impl` 같은 기술 container가 후보 key가 되지 않았는지 확인한다. batch·security도 하나로 강제 합치지 않고 실제 업무 key를 유지한다.
- `Client`, `Gateway`, `Connector`, `Adapter` 최상위 선언은 package 업무 key보다 우선하는 외부 연동 후보로 확인한다.
- batch configuration·tasklet, security provider·converter·filter는 기술 container보다 type 이름의 업무 key를 우선한다.
- boundary-first와 feature-first package, entrypoint 없는 library에서도 full source package의 batch·security category를 유지한다.
- batch capability는 해당 module manifest 범위에서만 flat configuration fallback에 사용한다.
- `jpa`·`mongo`는 full source package 기준 persistence 기술 container로 처리한다. 후보 key·scope는 profile-relative package를 사용한다. entity suffix, suffixless persistence type, `@Entity`·`@Document` 선언은 type별 후보로 유지하고 일반 `domain` package type은 기존 업무 family로 묶는다.
- persistence configuration·utility·mapper는 독립 후보 생성을 막고 동일 module의 exact-key business entity가 있으면 supporting member로 연결한다. batch·security boundary suffix와 batch capability fallback은 helper 분류보다 우선한다.
- entrypoint 파일에서는 실제 `@SpringBootApplication` 선언만 제외하며 같은 파일의 다른 최상위 선언은 서로 다른 후보가 될 수 있다.
- root가 아닌 Spring module 후보 ID는 처음부터 module qualifier를 포함한다. 같은 domain 이름의 sibling module이 나중에 추가되어도 기존 후보 ID가 바뀌지 않으며, module별 후보를 각각 검토한다.
- 경로 기반 heuristic이 하나의 업무를 잘못 분리하거나 기술 묶음을 후보로 만든 경우 억지 concept를 만들지 않는다. source 근거로 판단한 구체적 이유를 backlog 또는 ignored resolution에 남긴다.

## 조사 순서

1. manifest에서 Spring Boot·Java/Kotlin 버전, 실제 starter와 persistence·migration·operations dependency를 확인한다. Gradle version catalog는 pinned `gradle/libs.versions.toml`의 실제 plugin/library alias로 해석하되 `apply false`와 test dependency는 capability로 세지 않는다.
2. `@SpringBootApplication` entrypoint와 component scan·configuration import 경계를 확인한다.
3. `application*.yml`, `application*.yaml`, `application*.properties`, `bootstrap*`, `logback-spring.xml`의 key 구조와 profile·import 존재 여부를 확인한다. scalar 값은 문서로 옮기지 않는다.
4. 설정 key를 `@ConfigurationProperties`, `@Value`, configuration bean 같은 실제 consumer와 연결한다. 외부 환경이나 config server가 값을 공급하면 runtime 값은 확인 불가로 남긴다.
5. capability에 맞는 흐름만 조사한다.

## capability별 확인점

- `web`, `reactive-web`: route/controller → validation → service → persistence·external client → exception response
- `security`: filter chain, authentication source, authorization rule, CORS/CSRF, method security, test boundary
- `data-jpa`, `mybatis`: transaction boundary, entity/mapper ownership, bulk write, lazy state, migration과 schema source
- `batch`: job/step 또는 scheduler entrypoint, transaction·restart·중복 실행·실패 복구, 운영 실행법
- `scheduling`: trigger, lock/concurrency, timezone, retry와 idempotency
- `messaging`: producer/consumer, acknowledgement, retry, dead-letter와 중복 처리
- `flyway`, `liquibase`: 적용 순서, runtime schema expectation, rollback·호환 경계
- `actuator`: health/readiness, metric·logging, 노출 경계

## 문서화

- 홈에는 Spring 자체 설명보다 애플리케이션 역할, 주요 domain, 전역 변경 위험을 쓴다.
- concept에는 정상·실패·transaction·security·configuration 경계를 실제 workflow에 필요한 만큼 포함한다.
- profile에 표시된 configuration file을 모두 나열하지 않는다. 동작 판단에 필요한 설정 source와 consumer만 `## 근거`에 연결한다.
- profile capability가 source에서 확인되지 않으면 문서의 사실로 주장하지 않는다. coverage candidate는 capability와 별개로 전체 member를 검토해 기존 resolution 규칙으로 해소하며, capability 미확정만으로 `ignored` 처리하지 않는다.

## 변경 검증

- 날짜: 2026-07-27
- 관련 파일: `scripts/project_context_domain.py`, `tests/test_project_context_domain.py`, `tests/test_project_context.py`
- 명령: `python3 -B -m unittest discover -s tests -p 'test_*.py'`
- 결과: 318개 통과. boundary-first·feature-first·entrypoint 없는 library와 직접 테스트 실행 회귀를 포함한다.

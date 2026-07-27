# 검증

## 성공 기준

```bash
python3 -B <skill-dir>/scripts/validate_project_context.py .
```

exit 0만 완료다. warning은 보고하지만 완료를 막지 않는다. error를 warning으로 낮추거나 metadata를 수동 편집해 우회하지 않는다.

## 오류 검사

- managed path와 parent가 symlink가 아님
- `_plan.md` 없음
- metadata `history_hash`와 `HISTORY.md` 존재·내용이 일치하고 generated marker·preamble·전체 entry 형식이 유효함
- 홈과 metadata 존재
- schema v2, current generator version
- 홈과 metadata의 canonical full `source_commit`, metadata `reviewed_commit`과 올바른 ancestry
- 홈 `source_commit`이 현재 `HEAD` history에 속함
- 홈 `updated_at`의 UTC millisecond 형식
- 홈 frontmatter source와 metadata source 일치
- 홈→area index→concept 최대 2단계
- 빈 area index와 평면/deep concept 없음
- concept `type`, `title`, `description`, `read_when` 완전
- concept title이 전체 wiki에서 대소문자 무시 기준으로 유일함
- area index `generated_by`, `title`, `description`, `read_when` 완전
- generated index marker와 metadata 기반 렌더링 일치
- 홈 mode와 실제 page 구조 일치
- 홈 body 4,000자 이하
- 홈·concept에 `## 근거`가 있고 각 source link는 홈 `source_commit` tree에 존재
- repo 밖 링크, absolute host path, broken internal link 없음
- private key, access key, secret-looking assignment 없음
- basename이 `.env`로 끝나는 credential 후보가 coverage·domain inventory에 없음
- top-level `vendor/`, `vendored/`, `third_party/`, `third-party/` dependency tree가 coverage·domain inventory에 없음
- metadata `pages`, `indexes`, `doc_sources`, `doc_hashes`, `index_hashes`, `content_hash`가 현재 tree와 일치
- unmapped resolution 구조와 reason 유효
- coverage version과 `reviewed_commit` tree의 candidate ID·membership fingerprint가 일치하고 모든 resolution이 근거와 함께 해소됨
- Spring domain inventory version과 `reviewed_commit` tree의 candidate ID·membership fingerprint가 일치하고 모든 후보가 전용 concept, backlog, ignored 중 하나로 해소됨
- top-level agent marker가 하나이며 current
- worktree 공유 시 canonical 문서가 regular file이고 consumer가 같은 Git common directory에 등록되어 있으며 agent marker가 상대 링크를 사용함

## 경고

- 근거와 판단 정보가 부족한 얇은 concept
- 다른 concept와 의미 관계가 없는 semantic orphan
- persistent commit hash 목록 의심
- 홈 권장 section 누락
- project-context 문서나 top-level agent 진입점이 Git ignore 대상이고 미추적 상태인 `local-only` warning

semantic orphan warning은 링크 수를 강제하지 않는다. 링크만 있거나 label 뒤에 링크만 나열한 navigation 목록은 관계로 세지 않는다. 독립 page가 의도적이면 warning을 완료 보고에 남긴다.

source link 검증은 current worktree 파일 존재 여부가 아니라 홈 `source_commit` tree를 기준으로 한다. worktree에서 삭제·수정된 tracked source는 해당 tree 내용으로 유효하고, 그 이후 commit이나 untracked source에만 있는 파일을 가리키는 링크는 broken link다. plan의 `반영하지 않은 워크트리 소스`는 오류가 아니며 metadata 기준점에 포함되지 않는다.

coverage 검증은 metadata의 `reviewed_commit` tree를 기준으로 candidate를 다시 만든다. `documented`는 candidate member source를 가리키는 홈·concept의 `## 근거`, `backlog`는 홈 backlog 한 항목의 candidate member source와 사유, `ignored`는 구체적 reason이 필요하다. 누락·중복·extra candidate, fingerprint 불일치, `pending`은 오류다.

Spring domain 검증도 `reviewed_commit` tree에서 후보를 다시 만든다. `concept`는 실제 concept page와 후보 member `## 근거`가 필요하며 같은 page를 둘 이상의 후보가 공유할 수 없다. `backlog`는 홈 backlog의 후보 member 근거와 사유, `ignored`는 구체적 reason이 필요하다. 누락·extra·fingerprint 불일치·`pending`은 오류다.

## 최종 확정 실패 처리

candidate validation 실패 시 generated index, `HISTORY.md`, metadata, plan을 실행 전 상태로 복구한다. 문제를 수정하고 같은 snapshot 기준으로 finalize를 다시 실행한다.

최종 on-disk validation 실패 시 helper가 generated index, `HISTORY.md`, 이전 metadata, 삭제한 plan을 모두 실행 전 상태로 복구한다. 문제를 수정한 뒤 다시 finalize한다.

## 안전 경계 검증

helper는 고정 경로만 쓴다.

- `docs/project-context.md`
- `docs/project-context/`
- `docs/project-context/.metadata.json`
- `docs/project-context/HISTORY.md`
- `docs/project-context/_plan.md`
- top-level agent marker

CLI의 `--doc`, `--metadata`, `--plan-path` 같은 managed path override는 지원하지 않는다. repo root는 실제 Git top-level과 같아야 한다. destination collision, non-regular file, symlink tree는 write 전에 실패해야 한다.

Git ignore 대상 managed path는 write 실패가 아니다. helper는 `.gitignore`를 수정하지 않고 로컬 파일을 유지한다. validator는 Git에 이미 추적된 파일을 shared로 보고, ignore 대상인 미추적 파일에만 clone·commit에 포함되지 않는다는 `local-only` warning을 반환한다.

현재 worktree의 project-context 문서와 marked agent 안내는 managed write 대상이다. 사용자가 worktree 공유를 명시한 경우에만 같은 Git common directory에 등록된 worktree의 marked agent 안내도 대상이다. 자동 탐색된 invalid 경로는 건너뛰고 삭제하거나 prune하지 않는다. 그 밖의 미커밋 파일은 helper가 수정하지 않는다.

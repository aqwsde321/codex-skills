#!/usr/bin/env bash
set -euo pipefail

usage() {
  printf '사용법: %s [inspect [--details]|stop PID]\n' "$0" >&2
}

inspect() {
  local show_details="${1:-}"
  local pids pid fields command uid user endpoint port binding executable cwd judgment
  local port_pid_rows duplicates duplicate_port duplicate_pids
  port_pid_rows=''

  pids="$(lsof -nP -iTCP -sTCP:LISTEN -t 2>/dev/null | sort -u || true)"
  if [[ -z "$pids" ]]; then
    printf 'TCP LISTEN 프로세스 없음\n'
    return 0
  fi

  printf '로컬 TCP 리스닝 프로세스\n\n'
  printf '| 포트 | 바인드 | PID | 사용자 | 프로세스 | 경로(CWD) | 판단(추정) |\n'
  printf '|---:|---|---:|---|---|---|---|\n'
  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    fields="$(lsof -nP -a -p "$pid" -iTCP -sTCP:LISTEN -F pcun 2>/dev/null || true)"
    [[ -n "$fields" ]] || continue

    command="$(awk '/^c/{print substr($0, 2); exit}' <<< "$fields")"
    uid="$(awk '/^u/{print substr($0, 2); exit}' <<< "$fields")"
    user="$(id -un "$uid" 2>/dev/null || printf 'UID:%s' "$uid")"
    cwd="$(lsof -nP -a -p "$pid" -d cwd -Fn 2>/dev/null | awk '/^n/{print substr($0, 2); exit}')"
    [[ -n "$cwd" ]] || cwd='확인 불가'
    judgment="$(classify "$command")"

    while IFS= read -r endpoint; do
      [[ -n "$endpoint" ]] || continue
      port="${endpoint##*:}"
      binding="${endpoint%:$port}"
      port_pid_rows="${port_pid_rows}${port} ${pid}"$'\n'
      printf '| %s | %s | %s | %s | %s | %s | %s |\n' \
        "$port" "$binding" "$pid" "$user" "$command" "$cwd" "$judgment"
    done <<< "$(awk '/^n/{print substr($0, 2)}' <<< "$fields")"
  done <<< "$pids"

  duplicates="$(printf '%s' "$port_pid_rows" | awk '
    {
      key = $1 SUBSEP $2
      if (!(key in seen)) {
        seen[key] = 1
        pids[$1] = pids[$1] (pids[$1] ? ", " : "") $2
        count[$1]++
      }
    }
    END {
      for (port in count) {
        if (count[port] > 1) print port "|" pids[port]
      }
    }
  ' | sort -t '|' -n -k1,1)"
  if [[ -n "$duplicates" ]]; then
    printf '\n같은 포트의 복수 PID: 정리 전 PID 선택 필요\n'
    while IFS='|' read -r duplicate_port duplicate_pids; do
      printf -- '- 포트 %s: PID %s\n' "$duplicate_port" "$duplicate_pids"
    done <<< "$duplicates"
  fi

  [[ "$show_details" == "--details" ]] || return 0

  printf '\n프로세스 상세\n'
  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    fields="$(lsof -nP -a -p "$pid" -iTCP -sTCP:LISTEN -F pcun 2>/dev/null || true)"
    [[ -n "$fields" ]] || continue

    command="$(awk '/^c/{print substr($0, 2); exit}' <<< "$fields")"
    uid="$(awk '/^u/{print substr($0, 2); exit}' <<< "$fields")"
    user="$(id -un "$uid" 2>/dev/null || printf 'UID:%s' "$uid")"
    executable="$(lsof -nP -a -p "$pid" -d txt -Fn 2>/dev/null | awk '/^n/{print substr($0, 2); exit}')"
    cwd="$(lsof -nP -a -p "$pid" -d cwd -Fn 2>/dev/null | awk '/^n/{print substr($0, 2); exit}')"
    [[ -n "$executable" ]] || executable='확인 불가'
    [[ -n "$cwd" ]] || cwd='확인 불가'
    judgment="$(classify "$command")"

    printf '\n### PID %s · %s\n' "$pid" "$command"
    printf -- '- 사용자: %s\n' "$user"
    printf -- '- 실행 파일: `%s`\n' "$executable"
    printf -- '- 작업 디렉터리: `%s` (%s)\n' "$cwd" "$(location_for "$cwd")"
    printf -- '- 판단(추정): %s\n' "$judgment"
    while IFS= read -r endpoint; do
      [[ -n "$endpoint" ]] || continue
      port="${endpoint##*:}"
      binding="${endpoint%:$port}"
      printf -- '- bind: `%s` (%s)\n' "$endpoint" "$(exposure "$binding")"
    done <<< "$(awk '/^n/{print substr($0, 2)}' <<< "$fields")"
  done <<< "$pids"
}

exposure() {
  case "$1" in
    127.0.0.1|localhost|::1|\[::1\]) printf '로컬 전용' ;;
    \*|0.0.0.0|\[::\]) printf '모든 인터페이스 가능' ;;
    *) printf '바인드 확인 필요' ;;
  esac
}

location_for() {
  case "$1" in
    "$PWD"|"$PWD"/*) printf '현재 작업공간' ;;
    /Applications/*|/System/*|/opt/homebrew/*|/usr/*) printf '시스템·앱 경로' ;;
    /) printf '루트 경로' ;;
    *) printf '다른 작업공간' ;;
  esac
}

classify() {
  local command_lower

  command_lower="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"

  # ponytail: 이름 기반 분류는 휴리스틱; 오판이 문제 되면 실행 인자·프로젝트 설정 분석 추가.
  case "$command_lower" in
    com.docker*|docker*) printf 'Docker 기반 서비스: 일반 유지' ;;
    github*|*github*) printf 'GitHub 헬퍼: 일반 유지' ;;
    ngrok*) printf '터널 후보: 요청 시 정리' ;;
    node|nodejs|python|python3|ruby|java|go|deno|bun) printf '개발 서버 후보' ;;
    *) printf '정체 확인 필요' ;;
  esac
}

stop() {
  local pid="$1" owner_uid owner command listener_fields current_uid

  [[ "$pid" =~ ^[0-9]+$ && "$pid" -gt 1 ]] || {
    printf '유효한 PID가 필요함(PID 1 이하 거부)\n' >&2
    exit 2
  }
  kill -0 "$pid" 2>/dev/null || {
    printf 'PID %s가 실행 중이 아님\n' "$pid" >&2
    exit 1
  }

  listener_fields="$(lsof -nP -a -p "$pid" -iTCP -sTCP:LISTEN -F pcun 2>/dev/null || true)"
  [[ -n "$listener_fields" ]] || {
    printf 'PID %s는 현재 TCP LISTEN 프로세스가 아님\n' "$pid" >&2
    exit 1
  }

  owner_uid="$(awk '/^u/{print substr($0, 2); exit}' <<< "$listener_fields")"
  current_uid="$(id -u)"
  [[ "$owner_uid" == "$current_uid" ]] || {
    printf '다른 사용자 프로세스는 종료하지 않음: PID %s (UID %s)\n' "$pid" "$owner_uid" >&2
    exit 1
  }

  owner="$(id -un "$owner_uid" 2>/dev/null || printf 'UID:%s' "$owner_uid")"
  command="$(awk '/^c/{print substr($0, 2); exit}' <<< "$listener_fields")"
  printf '종료 대상: PID %s (%s, %s)\n' "$pid" "$command" "$owner"
  kill -TERM "$pid"
  printf 'SIGTERM 전송 완료: PID %s\n' "$pid"
}

case "${1:-inspect}" in
  inspect)
    if [[ "$#" -eq 1 ]]; then
      inspect
    elif [[ "$#" -eq 2 && "$2" == "--details" ]]; then
      inspect --details
    else
      usage
      exit 2
    fi
    ;;
  stop)
    [[ "$#" -eq 2 ]] || { usage; exit 2; }
    stop "$2"
    ;;
  *)
    usage
    exit 2
    ;;
esac

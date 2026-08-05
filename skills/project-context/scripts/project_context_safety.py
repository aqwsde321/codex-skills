from __future__ import annotations

import ipaddress
import os
import re
import socket
import stat
import subprocess
import tempfile
from collections.abc import Callable
from datetime import datetime
from html import unescape as html_unescape
from pathlib import Path
from urllib.parse import unquote, urlsplit


UTC_MILLISECOND_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$"
)
HOST_ABSOLUTE_PATH_RE = re.compile(
    r"(?<![\w:/.-])(?:/(?:Applications|Users|Library|Volumes)(?:/|\b)|"
    r"/(?:bin|boot|dev|etc|home|lib|lib64|media|mnt|opt|private|proc|root|run|"
    r"sbin|srv|sys|tmp|var|workspace|workspaces)(?:/|\b)|"
    r"/(?:Network|System)(?:/|\b)|"
    r"/usr/(?:bin|include|lib|libexec|local|sbin|share)(?:/|\b)|"
    r"[A-Za-z]:[\\/]|"
    r"\\\\[^\\\s]+\\[^\s)`>]*)[^\s)`>]*"
)
CONTEXTUAL_HOST_PATH_RE = re.compile(
    r"(?i)(?:\b(?:path|cwd|workspace|directory|dir|file)\s*[:=]\s*|"
    r"\b(?:cd|pushd|find|open)\s+|"
    r"(?:작업|현재|로컬|호스트|저장소|프로젝트|파일|절대|"
    r"리포지토리|레포지토리)\s*"
    r"(?:경로|디렉터리|디렉토리|폴더)\s*[:=]\s*)[`'\"]?/(?!/)"
    r"[^\s)`>]*"
)
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----")
AWS_ACCESS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
ASSIGNMENT_RE = re.compile(
    r"(?im)(?<![\w.-])(?P<key>[\"']?[^\W\d][\w.-]*[\"']?)"
    r"\s*[:=]\s*(?P<value>[^\r\n]+)"
)
KOREAN_SECRET_ASSIGNMENT_RE = re.compile(
    r"(?im)(?<![\w.-])[\"']?(?:API\s*키|개인\s*키|비밀\s*키|"
    r"시크릿\s*키|액세스\s*키|접근\s*키|서명\s*키|인증\s*토큰|"
    r"자격\s*증명|서비스\s*계정\s*키|클라이언트\s*시크릿)[\"']?"
    r"\s*[:=]\s*(?P<value>[^\r\n]+)"
)
CURL_USER_RE = re.compile(
    r"(?i)(?:^|[ \t])(?:-u|--user)(?:[ \t]+|=)"
    r"(?P<value>\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s]+)"
)
CLI_SECRET_FLAG_RE = re.compile(
    r"(?i)(?:^|[ \t])--(?:access-key|api-key|client-secret|password|"
    r"private-key|secret|signing-key|token)="
    r"(?P<value>\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s]+)"
)
CLI_COMMAND_SECRET_FLAG_RE = re.compile(
    r"(?m)^[ \t]*(?:\$[ \t]+)?[a-z0-9_./-]+[^\r\n]*?[ \t]"
    r"--(?:access-key|api-key|client-secret|password|private-key|secret|"
    r"signing-key|token)[ \t]+"
    r"(?P<value>\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s]+)"
)
KNOWN_TOKEN_RE = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-(?:proj-)?[A-Za-z0-9_-]{20,}|glpat-[A-Za-z0-9_-]{20,}|"
    r"xox[baprs]-[A-Za-z0-9-]{20,})\b"
)
UNSAFE_URI_SCHEME_RE = re.compile(
    r"(?i)\b(?:file:/{1,3}|(?:vscode|vscode-insiders|idea|subl|atom)://|"
    r"data:[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+(?:;[^,\s]+)?,)"
)
URL_RE = re.compile(
    r"(?:[A-Za-z][A-Za-z0-9+.-]*:){1,2}//[^\s)<>{\"'`]+",
    re.IGNORECASE,
)
SPECIAL_HTTP_URL_RE = re.compile(
    r"(?i)\bhttps?:[^\s)<>{\"'`]+"
)
JDBC_URL_RE = re.compile(
    r"(?i)\bjdbc:[^\s)<>{\"'`]+"
)
DOCUMENTATION_NETWORKS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("2001:db8::/32"),
)
CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")
NON_SECRET_VALUES = {
    "boolean",
    "credential",
    "jwt",
    "none",
    "null",
    "number",
    "object",
    "optional[str]",
    "password",
    "secret",
    "string",
    "token",
    "user",
    "username",
    "value",
}
KOREAN_SENSITIVE_ASSIGNMENT_KEYS = {
    "api키",
    "개인키",
    "비밀번호",
    "비밀키",
    "시크릿",
    "액세스키",
    "암호",
    "인증토큰",
    "자격증명",
    "접근키",
    "토큰",
    "패스워드",
}


def _looks_like_secret_value(value: str) -> bool:
    candidate = value.strip().rstrip(",;")
    if (
        len(candidate) >= 2
        and candidate[0] == candidate[-1]
        and candidate[0] in {'"', "'"}
    ):
        candidate = candidate[1:-1].strip()
    authorization = re.match(r"(?i)^(?:basic|bearer|digest)\s+(.+)$", candidate)
    if authorization:
        candidate = authorization.group(1).strip()
    lowered = candidate.casefold()
    if lowered in NON_SECRET_VALUES or lowered in {
        "example",
        "placeholder",
        "redacted",
        "todo",
        "xxx",
    }:
        return False
    shell_fallback = re.fullmatch(
        r"\$\{[A-Za-z_][A-Za-z0-9_]*(?::[-=])(.+)\}", candidate
    )
    if shell_fallback:
        return _looks_like_secret_value(shell_fallback.group(1))
    if re.fullmatch(
        r"\$\{[A-Za-z_][A-Za-z0-9_]*(?::?[?+]).+\}", candidate
    ):
        return False
    if re.fullmatch(
        r"<[^>]+>|\$[A-Za-z_][A-Za-z0-9_]*|\$\{[A-Za-z_][A-Za-z0-9_]*\}",
        candidate,
    ):
        return False
    if re.fullmatch(
        r"(?i)(?:env|process\.env)\.[A-Za-z_][A-Za-z0-9_]*|"
        r"os\.environ\[['\"][A-Za-z_][A-Za-z0-9_]*['\"]\]|"
        r"os\.(?:getenv|environ\.get)\(['\"][A-Za-z_][A-Za-z0-9_]*['\"]\)",
        candidate,
    ):
        return False
    return bool(candidate)


def _looks_like_curl_credentials(value: str) -> bool:
    candidate = value.strip()
    if (
        len(candidate) >= 2
        and candidate[0] == candidate[-1]
        and candidate[0] in {'"', "'"}
    ):
        candidate = candidate[1:-1]
    _, separator, password = candidate.partition(":")
    return bool(separator and _looks_like_secret_value(password))


def _sensitive_assignment_key(value: str) -> bool:
    key = value.strip("\"'")
    compact = re.sub(r"[\s_.-]+", "", key.casefold())
    if compact in KOREAN_SENSITIVE_ASSIGNMENT_KEYS:
        return True
    normalized = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", key)
    normalized = re.sub(r"[^A-Za-z0-9]+", "-", normalized).casefold().strip("-")
    tokens = {token for token in normalized.split("-") if token}
    collapsed = "".join(normalized.split("-"))
    if tokens & {
        "authorization",
        "credential",
        "credentials",
        "passwd",
        "password",
        "passwords",
        "secret",
        "secrets",
        "token",
        "tokens",
    }:
        return True
    return collapsed in {
        "accesskey",
        "apikey",
        "clientsecretkey",
        "jwtsecretkey",
        "privatekey",
        "secretkey",
        "secretkeybase",
        "serviceaccountkey",
        "signingkey",
    } or (
        "key" in tokens
        and bool(tokens & {"access", "api", "private", "service", "signing"})
    )


def is_private_url_target(value: str) -> bool:
    value = unquote(html_unescape(value)).strip().rstrip(".,;:!?")
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1]
    value = re.sub(r"[\t\r\n\f]", "", value)
    oracle = re.match(r"(?i)^jdbc:oracle:thin:@(?:/{0,2})(?P<host>[^/:]+)", value)
    if oracle:
        host = oracle.group("host")
        value = f"http://{host}"
    else:
        nested = re.match(r"^[^:]+:(?=[^:]+://)", value)
        if nested:
            value = value[nested.end() :]
    malformed_http = re.match(r"(?i)^(https?):(.*)$", value)
    if malformed_http:
        scheme, remainder = malformed_http.groups()
        normalized = remainder.replace("\\", "/")
        if not normalized.startswith("//") or normalized.startswith("///"):
            normalized = "//" + normalized.lstrip("/")
        value = f"{scheme}:{normalized}"
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
    except ValueError:
        return True
    if not host:
        return False
    try:
        lowered = host.encode("idna").decode("ascii").casefold().rstrip(".")
    except UnicodeError:
        return True
    if (
        lowered == "localhost"
        or lowered.endswith(
            (
                ".localhost",
                ".local",
                ".internal",
                ".home.arpa",
                ".localdomain",
                ".lan",
                ".corp",
                ".svc",
                ".consul",
            )
        )
        or parsed.username is not None
        or parsed.password is not None
    ):
        return True
    try:
        address = ipaddress.ip_address(lowered)
    except ValueError:
        component = r"(?:0x[0-9a-f]+|[0-9]+)"
        if not re.fullmatch(rf"{component}(?:\.{component}){{0,3}}", lowered, re.IGNORECASE):
            return "." not in lowered
        try:
            address = ipaddress.ip_address(socket.inet_ntoa(socket.inet_aton(lowered)))
        except OSError:
            return True
    if any(address in network for network in DOCUMENTATION_NETWORKS):
        return False
    return bool(
        address in CGNAT_NETWORK
        if isinstance(address, ipaddress.IPv4Address)
        else False
    ) or bool(
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_unspecified
        or address.is_reserved
        or address.is_multicast
    )


def unsafe_text_reasons(value: str) -> list[str]:
    value = unquote(html_unescape(value))
    reasons: list[str] = []
    if HOST_ABSOLUTE_PATH_RE.search(value) or CONTEXTUAL_HOST_PATH_RE.search(value):
        reasons.append("host-local absolute path")
    if (
        PRIVATE_KEY_RE.search(value)
        or AWS_ACCESS_KEY_RE.search(value)
        or KNOWN_TOKEN_RE.search(value)
    ):
        reasons.append("secret material")
    if any(
        _looks_like_secret_value(match.group("value"))
        for match in ASSIGNMENT_RE.finditer(value)
        if _sensitive_assignment_key(match.group("key"))
    ) or any(
        _looks_like_secret_value(match.group("value"))
        for match in KOREAN_SECRET_ASSIGNMENT_RE.finditer(value)
    ) or any(
        _looks_like_curl_credentials(match.group("value"))
        for match in CURL_USER_RE.finditer(value)
    ) or any(
        _looks_like_secret_value(match.group("value"))
        for match in CLI_SECRET_FLAG_RE.finditer(value)
    ) or any(
        _looks_like_secret_value(match.group("value"))
        for match in CLI_COMMAND_SECRET_FLAG_RE.finditer(value)
    ):
        reasons.append("secret-like assignment")
    if UNSAFE_URI_SCHEME_RE.search(value):
        reasons.append("unsafe URI scheme")
    urls = {
        *URL_RE.findall(value),
        *SPECIAL_HTTP_URL_RE.findall(value),
        *JDBC_URL_RE.findall(value),
    }
    if any(is_private_url_target(url) for url in urls):
        reasons.append("private URL")
    return reasons


def is_utc_millisecond_timestamp(value: object) -> bool:
    if (
        not isinstance(value, str)
        or UTC_MILLISECOND_TIMESTAMP_RE.fullmatch(value) is None
    ):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
    except ValueError:
        return False
    return True


def run_git_bytes(root: Path, args: list[str]) -> bytes:
    try:
        result = subprocess.run(
            ["git", "--no-pager", *args],
            cwd=root,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        raise ValueError(f"git command failed: {error}") from error
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip() or "unknown git error"
        raise ValueError(f"git {' '.join(args)} failed: {message}")
    return result.stdout


def require_git_repository(root: Path) -> None:
    top_level = os.fsdecode(
        run_git_bytes(root, ["rev-parse", "--show-toplevel"]).rstrip(b"\r\n")
    )
    if Path(top_level).resolve() != root.resolve():
        raise ValueError(f"repo root must be the Git top-level directory: {top_level}")
    run_git_bytes(root, ["rev-parse", "--verify", "HEAD^{commit}"])


def git_path_is_safe_at_commit(root: Path, ref: str, rel_path: str) -> bool:
    output = run_git_bytes(
        root,
        ["ls-tree", "-d", "-z", "--full-tree", ref, "--", rel_path],
    )
    if not output:
        output = run_git_bytes(
            root, ["ls-tree", "-z", "--full-tree", ref, "--", rel_path]
        )
    expected = os.fsencode(rel_path)
    for record in output.split(b"\0"):
        meta, separator, path = record.partition(b"\t")
        fields = meta.decode("ascii", errors="replace").split()
        if separator and path == expected and len(fields) == 3:
            return fields[0] != "120000" and fields[1] in {"blob", "tree"}
    return False


def git_ignored_paths(root: Path, paths: list[str]) -> list[str]:
    unique_paths = list(dict.fromkeys(paths))
    if not unique_paths:
        return []
    tracked = {
        os.fsdecode(path)
        for path in run_git_bytes(
            root,
            [
                "--literal-pathspecs",
                "ls-files",
                "-z",
                "--cached",
                "--",
                *unique_paths,
            ],
        ).split(b"\0")
        if path
    }
    untracked_paths = [path for path in unique_paths if path not in tracked]
    if not untracked_paths:
        return []
    try:
        result = subprocess.run(
            [
                "git",
                "--no-pager",
                "check-ignore",
                "--no-index",
                "-z",
                "--stdin",
            ],
            cwd=root,
            check=False,
            input=b"\0".join(os.fsencode(path) for path in untracked_paths) + b"\0",
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except OSError as error:
        raise ValueError(f"git check-ignore failed: {error}") from error
    if result.returncode == 1:
        return []
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip() or "unknown git error"
        raise ValueError(f"git check-ignore failed: {message}")
    return [
        os.fsdecode(path)
        for path in result.stdout.split(b"\0")
        if path
    ]


def resolve_commit_oid(root: Path, ref: str) -> str | None:
    try:
        output = run_git_bytes(
            root, ["rev-parse", "--verify", f"{ref.strip()}^{{commit}}"]
        )
    except ValueError:
        return None
    resolved = os.fsdecode(output.rstrip(b"\r\n"))
    return resolved or None


def canonical_commit_oid(root: Path, ref: str) -> str | None:
    candidate = ref.strip()
    resolved = resolve_commit_oid(root, candidate)
    if resolved is None or candidate.casefold() != resolved.casefold():
        return None
    return resolved


def require_expected_path(label: str, actual: str, expected: str) -> None:
    if Path(actual).as_posix() != expected:
        raise ValueError(f"{label} must be {expected}: {actual}")


def symlink_parent(root: Path, rel_path: str) -> str | None:
    current = root
    for part in Path(rel_path).parent.parts:
        current = current / part
        if current.is_symlink():
            return current.relative_to(root).as_posix()
    return None


def require_regular_file_or_missing(root: Path, rel_path: str, label: str) -> None:
    symlink = symlink_parent(root, rel_path)
    if symlink:
        raise ValueError(f"{label} parent must not be a symlink: {symlink}")
    path = root / rel_path
    if path.is_symlink():
        raise ValueError(f"{label} must not be a symlink: {rel_path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"{label} must be a regular file or absent: {rel_path}")


def context_tree_symlinks(root: Path, rel_dir: str) -> list[str]:
    directory = root / rel_dir
    if directory.is_symlink():
        return [rel_dir]
    if not directory.exists():
        return []
    if not directory.is_dir():
        raise ValueError(f"context document path must be a directory: {rel_dir}")
    return sorted(
        path.relative_to(root).as_posix()
        for path in directory.rglob("*")
        if path.is_symlink()
    )


def atomic_write_bytes(
    path: Path,
    content: bytes,
    *,
    before_replace: Callable[[], None] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.is_file() else 0o644
    descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if before_replace is not None:
            before_replace()
        os.replace(temporary_path, path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def atomic_write_text(path: Path, content: str) -> None:
    atomic_write_bytes(path, content.encode("utf-8"))

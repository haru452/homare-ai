"""Unity のログファイルから、最新のエラーを取り出す。"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

COMPILE_RE = re.compile(r"error CS\d+")
EXCEPTION_RE = re.compile(r"^(\w+\.)*\w*Exception:")
GENERIC_RE = re.compile(r"^(Error|Failed)\b")
# 「コンパイルエラーがあったのでビルド失敗」のような要約行。本当のエラーはこれより前にある
SUMMARY_RE = re.compile(r"compiler errors|compilation errors", re.IGNORECASE)
MAX_TRACE_LINES = 5
MAX_QUERY_LEN = 200

_LOCATION_PREFIX = re.compile(r"^\S+\(\d+,\d+\):\s*")
_AT_CLAUSE = re.compile(r"\(at [^)]*\)")
# Windowsのパスは空白を含むことがあるので、引用符か行末までまとめて消す
_PATHS = re.compile(r"""[A-Za-z]:[\\/][^'"\n]*|/(?:users|home)/[^'"\s]*|assets/\S+""", re.IGNORECASE)


@dataclass(frozen=True)
class UnityError:
    text: str  # 表示・LLM用の全文
    query: str  # 検索語


def default_log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    return Path(base) / "Unity" / "Editor" / "Editor.log"


REDIRECT_MARKER = "Logs moved to project-relative Editor.log file"


def resolve_log_path(path: Path) -> Path:
    """最近のUnityはログをプロジェクト内の Logs/Editor.log に書く。

    既定の Editor.log に「移しました」という案内があれば、その移動先を返す。
    """
    text = read_tail(path)
    if not text:
        return path
    lines = text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].startswith(REDIRECT_MARKER) and i + 1 < len(lines):
            target = Path(lines[i + 1].strip())
            return target if target.is_file() else path
    return path


def read_tail(path: Path, max_bytes: int = 200_000) -> str | None:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read()
    except OSError:
        return None
    return data.decode("utf-8", errors="replace")


def strip_paths(text: str) -> str:
    """個人のフォルダ名などが外部に送られないよう、ファイルパスを取り除く。"""
    return " ".join(_PATHS.sub("", text).split())


def make_query(error_line: str) -> str:
    line = error_line.splitlines()[0] if error_line else ""
    line = _LOCATION_PREFIX.sub("", line)
    line = _AT_CLAUSE.sub("", line)
    line = strip_paths(line)
    suffix = " Unity"
    return line[: MAX_QUERY_LEN - len(suffix)].rstrip() + suffix


def find_latest_error(log_text: str) -> UnityError | None:
    lines = log_text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i]
        if GENERIC_RE.match(line) and SUMMARY_RE.search(line):
            continue
        if COMPILE_RE.search(line) or GENERIC_RE.match(line):
            return UnityError(line, make_query(line))
        if EXCEPTION_RE.match(line):
            trace: list[str] = []
            for nxt in lines[i + 1 : i + 1 + MAX_TRACE_LINES]:
                if not nxt.strip():
                    break
                trace.append(nxt)
            return UnityError("\n".join([line, *trace]), make_query(line))
    return None

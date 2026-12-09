"""Unity のログファイルから、最新のエラーを取り出す。"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

COMPILE_RE = re.compile(r"error CS\d+")
EXCEPTION_RE = re.compile(r"^\w+(\.\w+)*Exception:")
GENERIC_RE = re.compile(r"^(Error|Failed)\b")
MAX_TRACE_LINES = 5
MAX_QUERY_LEN = 200

_LOCATION_PREFIX = re.compile(r"^\S+\(\d+,\d+\):\s*")
_AT_CLAUSE = re.compile(r"\(at [^)]*\)")
_PATHS = re.compile(r"[A-Za-z]:\\\S+|/Users/\S+|Assets/\S+")


@dataclass(frozen=True)
class UnityError:
    text: str  # 表示・LLM用の全文
    query: str  # 検索語


def default_log_path() -> Path:
    base = os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
    return Path(base) / "Unity" / "Editor" / "Editor.log"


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


def make_query(error_line: str) -> str:
    line = error_line.splitlines()[0] if error_line else ""
    line = _LOCATION_PREFIX.sub("", line)
    line = _AT_CLAUSE.sub("", line)
    line = _PATHS.sub("", line)
    line = " ".join(line.split())
    suffix = " Unity"
    return line[: MAX_QUERY_LEN - len(suffix)].rstrip() + suffix


def find_latest_error(log_text: str) -> UnityError | None:
    lines = log_text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i]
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

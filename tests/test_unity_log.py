from vtuber.unity_log import (
    UnityError,
    find_latest_error,
    make_query,
    read_tail,
    resolve_log_path,
    strip_paths,
)

COMPILE = "Assets/Scripts/Player.cs(12,5): error CS0103: The name 'speed' does not exist in the current context"
NRE = [
    "NullReferenceException: Object reference not set to an instance of an object",
    "Player.Update () (at Assets/Scripts/Player.cs:20)",
    "",
]


def test_finds_compile_error():
    e = find_latest_error("ok\n" + COMPILE + "\nmore\n")
    assert e.text == COMPILE
    assert e.query == "error CS0103: The name 'speed' does not exist in the current context Unity"


def test_finds_exception_with_stack_trace():
    e = find_latest_error("\n".join(["start", *NRE, "after"]))
    assert e.text == NRE[0] + "\n" + NRE[1]
    assert e.query == "NullReferenceException: Object reference not set to an instance of an object Unity"


def test_finds_namespaced_exception():
    e = find_latest_error("UnityEngine.MissingReferenceException: The object of type 'GameObject' has been destroyed\n")
    assert e.text.startswith("UnityEngine.MissingReferenceException")


def test_latest_error_wins():
    assert find_latest_error(COMPILE + "\n" + "\n".join(NRE)).text.startswith("NullReference")


def test_stack_trace_is_capped_at_five_lines():
    lines = ["ArgumentException: bad"] + [f"frame{i}" for i in range(10)]
    assert len(find_latest_error("\n".join(lines)).text.splitlines()) == 6


def test_no_error_returns_none():
    assert find_latest_error("Refresh completed\nLoaded scene\n") is None


def test_make_query_strips_paths():
    q = make_query(r"Failed to load C:\Users\taro\proj\Assets\a.png because file is locked")
    assert "taro" not in q
    assert "Failed to load" in q
    assert q.endswith(" Unity")


def test_make_query_strips_at_clause_and_truncates():
    q = make_query("Error x (at Assets/A.cs:3) " + "y" * 300)
    assert "(at" not in q
    assert len(q) <= 200


def test_read_tail_missing_file_returns_none(tmp_path):
    assert read_tail(tmp_path / "none.log") is None


def test_read_tail_reads_only_end_and_replaces_bad_bytes(tmp_path):
    p = tmp_path / "Editor.log"
    p.write_bytes(b"A" * 1000 + b"\xff\xfe" + "末尾".encode())
    text = read_tail(p, max_bytes=10)
    assert text.endswith("末尾")
    assert len(text) <= 10
    assert "A" * 20 not in text


def test_unity_error_is_value_object():
    assert UnityError("a", "b") == UnityError("a", "b")


def test_make_query_strips_paths_with_spaces_and_lowercase():
    q1 = make_query(r"Failed to load 'C:\Users\Taro Yamada\proj\a.png'")
    assert "Taro" not in q1 and "Yamada" not in q1
    q2 = make_query("Failed to load c:/users/taro/proj/a.png")
    assert "taro" not in q2


def test_strip_paths_removes_home_paths():
    assert "taro" not in strip_paths("see /home/taro/x and /Users/taro/y")


def test_finds_plain_exception():
    e = find_latest_error("Exception: boom\nThrower.Start () (at Assets/T.cs:5)\n")
    assert e is not None and e.text.startswith("Exception: boom")


def test_compile_error_beats_build_failure_summary():
    log = COMPILE + "\nError building Player because scripts had compiler errors\n"
    assert find_latest_error(log).text == COMPILE


MOVED = (
    "*********************************\n"
    "Logs moved to project-relative Editor.log file, and subsequent logs will only be written to this file. See:\n"
    "{target}\n"
)


def test_resolve_log_path_follows_project_relative_redirect(tmp_path):
    target = tmp_path / "proj" / "Logs" / "Editor.log"
    target.parent.mkdir(parents=True)
    target.write_text(COMPILE, encoding="utf-8")
    default = tmp_path / "Editor.log"
    default.write_text("header\n" + MOVED.format(target=target.as_posix()), encoding="utf-8")
    assert resolve_log_path(default) == target


def test_resolve_log_path_keeps_path_without_redirect(tmp_path):
    default = tmp_path / "Editor.log"
    default.write_text(COMPILE, encoding="utf-8")
    assert resolve_log_path(default) == default


def test_resolve_log_path_keeps_path_when_target_missing(tmp_path):
    default = tmp_path / "Editor.log"
    default.write_text(MOVED.format(target=(tmp_path / "gone.log").as_posix()), encoding="utf-8")
    assert resolve_log_path(default) == default

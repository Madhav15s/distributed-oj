import shutil

import pytest

import config
from sandbox import classify, judge_submission
from languages import LANGUAGES


SUM_CASES = [
    {"id": "case-1", "input": "2 5\n", "expected_output": "7\n"},
    {"id": "case-2", "input": "-3 3\n", "expected_output": "0\n"},
]


@pytest.fixture(autouse=True)
def subprocess_mode(monkeypatch):
    monkeypatch.setattr(config, "JUDGE_EXECUTOR", "subprocess")


def judge(language, source, cases=SUM_CASES, time_limit_ms=2000, memory_limit_mb=256):
    return judge_submission(language, source, cases, time_limit_ms, memory_limit_mb)


def test_python_accepted_reports_time_and_memory():
    result = judge("python", "a, b = map(int, input().split())\nprint(a + b)\n")
    assert result["verdict"] == "ACCEPTED"
    assert len(result["test_case_results"]) == 2
    assert result["memory_used_mb"] > 0
    assert result["runtime_ms"] < 2000


def test_python_wrong_answer_stops_at_first_failure():
    result = judge("python", "print(7)\n")
    assert result["verdict"] == "WRONG_ANSWER"
    assert [case["status"] for case in result["test_case_results"]] == ["ACCEPTED", "WRONG_ANSWER"]
    assert result["error_message"].startswith("Test 2")


def test_python_syntax_error_is_compile_error():
    result = judge("python", "print(\n")
    assert result["verdict"] == "CE"
    assert "SyntaxError" in result["error_message"]
    assert result["test_case_results"] == []


def test_python_runtime_error_is_not_compile_error():
    # The old judge reported CE whenever stderr contained "error:".
    result = judge("python", "import sys\nsys.stderr.write('error: boom\\n')\nsys.exit(1)\n")
    assert result["verdict"] == "RE"


def test_python_infinite_loop_is_tle():
    result = judge("python", "while True:\n    pass\n", time_limit_ms=500)
    assert result["verdict"] == "TLE"


def test_sleeping_program_is_tle():
    result = judge("python", "import time\ntime.sleep(60)\n", time_limit_ms=300)
    assert result["verdict"] == "TLE"


def test_python_memory_hog_is_mle():
    result = judge("python", "x = bytearray(512 * 1024 * 1024)\nprint(len(x))\n", memory_limit_mb=64)
    assert result["verdict"] == "MLE"


def test_program_environment_is_scrubbed(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://secret")
    result = judge("python", "import os\nprint(os.environ.get('DATABASE_URL', 'none'))\n", cases=[{"id": 1, "input": "", "expected_output": "none\n"}])
    assert result["verdict"] == "ACCEPTED"


def test_large_source_is_accepted():
    source = "#" + "x" * 99_000 + "\na, b = map(int, input().split())\nprint(a + b)\n"
    assert judge("python", source)["verdict"] == "ACCEPTED"


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not installed")
def test_cpp_compiles_once_and_runs():
    result = judge("cpp", "#include <iostream>\nint main(){long long a,b;std::cin>>a>>b;std::cout<<a+b<<'\\n';}\n")
    assert result["verdict"] == "ACCEPTED"


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ not installed")
def test_cpp_compile_error():
    result = judge("cpp", "int main() { return missing; }\n")
    assert result["verdict"] == "CE"
    assert "missing" in result["error_message"]


@pytest.mark.skipif(shutil.which("javac") is None, reason="JDK not installed")
def test_java_accepted_within_two_seconds():
    source = (
        "import java.util.*;\npublic class Main { public static void main(String[] x) {"
        " Scanner s = new Scanner(System.in); long a = s.nextLong(), b = s.nextLong(); System.out.println(a + b); } }\n"
    )
    assert judge("java", source)["verdict"] == "ACCEPTED"


def test_unknown_language_is_system_error():
    assert judge("brainfuck", "+")["verdict"] == "SYSTEM_ERROR"


def run(**overrides):
    base = {"exit_code": 0, "signal": None, "cpu_ms": 10, "max_rss_kb": 1024, "timed_out": False, "output_limit_exceeded": False, "stdout": "3\n", "stderr": ""}
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    ("overrides", "language", "expected"),
    [
        ({}, "cpp", "ACCEPTED"),
        ({"stdout": "4\n"}, "cpp", "WRONG_ANSWER"),
        ({"timed_out": True}, "cpp", "TLE"),
        ({"cpu_ms": 1001}, "cpp", "TLE"),
        ({"max_rss_kb": 300 * 1024}, "cpp", "MLE"),
        ({"exit_code": None, "signal": 9}, "cpp", "MLE"),
        ({"exit_code": 1, "stderr": "std::bad_alloc"}, "cpp", "MLE"),
        ({"exit_code": 1, "stderr": "Segmentation fault"}, "cpp", "RE"),
        ({"output_limit_exceeded": True}, "cpp", "RE"),
        ({"exit_code": 1, "stderr": "java.lang.OutOfMemoryError: Java heap space"}, "java", "MLE"),
        ({"max_rss_kb": 300 * 1024}, "java", "ACCEPTED"),  # JVM overhead is not the program's heap
    ],
)
def test_classify(overrides, language, expected):
    assert classify(run(**overrides), "3\n", 1000, 256, LANGUAGES[language]) == expected

import os

from sandbox import judge_submission


def test_python_submission_accepts_in_subprocess_mode(monkeypatch):
    monkeypatch.setattr("sandbox.JUDGE_EXECUTOR", "subprocess")
    result = judge_submission(
        "python",
        "a, b = map(int, input().split())\nprint(a + b)\n",
        [{"id": "case-1", "input": "2 5\n", "expected_output": "7\n"}],
        2000,
        256,
    )
    assert result["verdict"] == "ACCEPTED"


def test_python_submission_wrong_answer_in_subprocess_mode(monkeypatch):
    monkeypatch.setattr("sandbox.JUDGE_EXECUTOR", "subprocess")
    result = judge_submission(
        "python",
        "print(0)\n",
        [{"id": "case-1", "input": "2 5\n", "expected_output": "7\n"}],
        2000,
        256,
    )
    assert result["verdict"] == "WRONG_ANSWER"

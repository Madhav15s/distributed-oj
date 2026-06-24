import base64
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from config import JUDGE_EXECUTOR, SANDBOX_IMAGE
from evaluator import compare_output
from languages import LANGUAGES


FINAL_FAILURE_ORDER = ("CE", "TLE", "MLE", "RE", "WRONG_ANSWER")


def _run_process(
    command: str,
    input_data: str,
    timeout_seconds: float,
    cwd: Path,
    memory_limit_mb: int,
    source_code: str,
    filename: str,
) -> tuple[str, str, int, int]:
    started = time.perf_counter()
    if JUDGE_EXECUTOR == "subprocess":
        proc = subprocess.run(
            command,
            input=input_data,
            text=True,
            cwd=cwd,
            shell=True,
            capture_output=True,
            timeout=timeout_seconds,
        )
    else:
        source_b64 = base64.b64encode(source_code.encode("utf-8")).decode("ascii")
        sandbox_script = f"printf '%s' \"$SOURCE_B64\" | base64 -d > {filename} && {command}"
        docker_cmd = [
            "docker",
            "run",
            "-i",
            "--rm",
            "--network",
            "none",
            "--memory",
            f"{memory_limit_mb}m",
            "--cpus",
            "0.5",
            "--pids-limit",
            "128",
            "--security-opt",
            "no-new-privileges",
            "--cap-drop",
            "ALL",
            "--env",
            f"SOURCE_B64={source_b64}",
            "-w",
            "/workspace",
            SANDBOX_IMAGE,
            "sh",
            "-lc",
            sandbox_script,
        ]
        proc = subprocess.run(docker_cmd, input=input_data, text=True, capture_output=True, timeout=timeout_seconds)
    runtime_ms = int((time.perf_counter() - started) * 1000)
    return proc.stdout, proc.stderr, proc.returncode, runtime_ms


def _status_from_failure(stderr: str, returncode: int) -> str:
    if returncode == 0:
        return "ACCEPTED"
    if "g++" in stderr or "javac" in stderr or "error:" in stderr:
        return "CE"
    if returncode == 137:
        return "MLE"
    return "RE"


def judge_submission(language: str, source_code: str, test_cases: list[dict], time_limit_ms: int, memory_limit_mb: int) -> dict:
    if language not in LANGUAGES:
        return {"verdict": "SYSTEM_ERROR", "error_message": f"Unsupported language: {language}", "test_case_results": []}
    language_config = LANGUAGES[language]
    timeout_seconds = max(time_limit_ms / 1000, 0.1)
    tempdir = Path(tempfile.mkdtemp(prefix="oj-"))
    try:
        source_path = tempdir / language_config["filename"]
        source_path.write_text(source_code, encoding="utf-8")
        try:
            os.chmod(tempdir, 0o777)
        except OSError:
            pass
        results = []
        final_verdict = "ACCEPTED"
        max_runtime = 0
        for case in test_cases:
            try:
                if JUDGE_EXECUTOR == "subprocess" and language == "python":
                    command = f'"{sys.executable}" main.py'
                else:
                    command = language_config.get("subprocess_command", language_config["command"]) if JUDGE_EXECUTOR == "subprocess" else language_config["command"]
                stdout, stderr, returncode, runtime_ms = _run_process(
                    command,
                    case["input"],
                    timeout_seconds + 1,
                    tempdir,
                    memory_limit_mb,
                    source_code,
                    language_config["filename"],
                )
                if runtime_ms > time_limit_ms:
                    status = "TLE"
                elif returncode != 0:
                    status = _status_from_failure(stderr, returncode)
                elif not compare_output(stdout, case["expected_output"]):
                    status = "WRONG_ANSWER"
                else:
                    status = "ACCEPTED"
            except subprocess.TimeoutExpired as exc:
                stdout = exc.stdout or ""
                stderr = exc.stderr or "time limit exceeded"
                runtime_ms = time_limit_ms
                status = "TLE"
            max_runtime = max(max_runtime, runtime_ms)
            if status != "ACCEPTED" and final_verdict == "ACCEPTED":
                final_verdict = status
            results.append(
                {
                    "test_case_id": str(case["id"]),
                    "status": status,
                    "runtime_ms": runtime_ms,
                    "memory_used_mb": None,
                    "actual_output": stdout[:5000],
                    "stderr": stderr[:5000],
                }
            )
            if status in {"CE", "TLE", "MLE", "RE"}:
                break
        return {
            "verdict": final_verdict,
            "runtime_ms": max_runtime,
            "memory_used_mb": None,
            "error_message": next((case["stderr"] for case in results if case.get("stderr") and case["status"] != "ACCEPTED"), None),
            "test_case_results": results,
        }
    finally:
        if os.getenv("KEEP_SANDBOX_DIRS") != "1":
            shutil.rmtree(tempdir, ignore_errors=True)

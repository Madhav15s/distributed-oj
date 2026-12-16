"""Compile and run a submission against its test cases.

Each submission gets one isolated workspace (a throw-away Docker container, or
a temporary directory in subprocess mode). The source is compiled once, then
every test case is executed through ``runner.py``, which reports CPU time and
peak memory measured around the program itself.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import config
from evaluator import compare_output
from languages import LANGUAGES


# Extra headroom given to the Docker container on top of the problem's limit,
# for the runner process and compilers. The verdict uses measured RSS.
CONTAINER_MEMORY_HEADROOM_MB = 256
JAVA_OOM_MARKERS = ("java.lang.OutOfMemoryError",)
NATIVE_OOM_MARKERS = ("MemoryError", "std::bad_alloc", "Cannot allocate memory")


class SandboxError(RuntimeError):
    """Infrastructure failure (not the submission's fault)."""


class SubprocessWorkspace:
    def __init__(self, memory_limit_mb: int) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="oj-", dir=config.SANDBOX_WORKDIR_ROOT))
        os.chmod(self.dir, 0o700)

    def write_file(self, name: str, content: str) -> None:
        (self.dir / name).write_text(content, encoding="utf-8")

    def run(self, cmd: list[str], stdin: str, cpu_ms: int, wall_ms: int, memory_mb: int) -> dict:
        runner_cmd = [
            sys.executable,
            "-I",
            config.RUNNER_PATH,
            "--cwd",
            str(self.dir),
            "--cpu-ms",
            str(cpu_ms),
            "--wall-ms",
            str(wall_ms),
            "--memory-mb",
            str(memory_mb),
            "--landlock",
            config.SANDBOX_LANDLOCK,
            "--",
            *cmd,
        ]
        return _invoke_runner(runner_cmd, stdin, wall_ms)

    def close(self) -> None:
        if os.getenv("KEEP_SANDBOX_DIRS") != "1":
            shutil.rmtree(self.dir, ignore_errors=True)


class DockerWorkspace:
    workdir = "/workspace"

    def __init__(self, memory_limit_mb: int) -> None:
        self.name = f"oj-sbx-{uuid.uuid4().hex[:12]}"
        memory = max(memory_limit_mb, config.COMPILE_MEMORY_MB) + CONTAINER_MEMORY_HEADROOM_MB
        cmd = [
            "docker", "run", "-d", "--rm",
            "--name", self.name,
            "--network", "none",
            "--memory", f"{memory}m",
            "--memory-swap", f"{memory}m",
            "--cpus", str(config.SANDBOX_CPUS),
            "--pids-limit", "256",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--read-only",
            "--tmpfs", f"{self.workdir}:rw,exec,nosuid,size=128m,uid=10001,gid=10001,mode=0700",
            "--tmpfs", "/tmp:rw,nosuid,size=16m",
            "--user", "10001:10001",
            "-w", self.workdir,
            config.SANDBOX_IMAGE,
            "sleep", "3600",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise SandboxError(f"could not start sandbox container: {proc.stderr.strip()}")

    def write_file(self, name: str, content: str) -> None:
        # Sent over stdin, so there is no size limit (unlike env vars / argv).
        proc = subprocess.run(
            ["docker", "exec", "-i", self.name, "sh", "-c", f"cat > {self.workdir}/{name}"],
            input=content.encode("utf-8"),
            capture_output=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise SandboxError(f"could not write source: {proc.stderr.decode(errors='replace')}")

    def run(self, cmd: list[str], stdin: str, cpu_ms: int, wall_ms: int, memory_mb: int) -> dict:
        runner_cmd = [
            "docker", "exec", "-i", self.name,
            "python3", "-I", config.SANDBOX_RUNNER_PATH,
            "--cwd", self.workdir,
            "--cpu-ms", str(cpu_ms),
            "--wall-ms", str(wall_ms),
            "--memory-mb", str(memory_mb),
            "--landlock", "off",
            "--",
            *cmd,
        ]
        result = _invoke_runner(runner_cmd, stdin, wall_ms)
        result["isolation"] = "docker+" + result.get("isolation", "rlimits")
        return result

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True, timeout=60)


def _invoke_runner(cmd: list[str], stdin: str, wall_ms: int) -> dict:
    try:
        proc = subprocess.run(cmd, input=stdin.encode("utf-8"), capture_output=True, timeout=wall_ms / 1000 + 30)
    except subprocess.TimeoutExpired as exc:
        raise SandboxError("sandbox runner did not respond") from exc
    try:
        result = json.loads(proc.stdout.decode("utf-8").strip().splitlines()[-1])
    except (IndexError, ValueError) as exc:
        raise SandboxError(f"sandbox runner failed: {proc.stderr.decode(errors='replace')[:2000]}") from exc
    if "error" in result:
        raise SandboxError(result["error"])
    return result


def _workspace(memory_limit_mb: int):
    if config.JUDGE_EXECUTOR == "subprocess":
        return SubprocessWorkspace(memory_limit_mb)
    if config.JUDGE_EXECUTOR == "docker":
        return DockerWorkspace(memory_limit_mb)
    raise SandboxError(f"unknown JUDGE_EXECUTOR {config.JUDGE_EXECUTOR!r}")


def wall_limit_ms(cpu_limit_ms: int) -> int:
    """Wall-clock safety net for programs that block or sleep instead of
    computing; scaled up when this container only gets a slice of a CPU.
    Docker sandboxes get their own --cpus, so no scaling there."""
    fraction = config.CPU_FRACTION if config.JUDGE_EXECUTOR == "subprocess" else 1.0
    return int(cpu_limit_ms * 2 / fraction) + 1000


def effective_time_limit_ms(language_config: dict, time_limit_ms: int) -> int:
    return int(time_limit_ms * language_config["time_factor"]) + language_config["time_extra_ms"]


def classify(run: dict, expected_output: str, time_limit_ms: int, memory_limit_mb: int, language_config: dict) -> str:
    """Turn one runner result into a per-test verdict."""
    stderr = run.get("stderr") or ""
    if run["timed_out"] or run["cpu_ms"] > time_limit_ms:
        return "TLE"
    if not language_config["cap_address_space"]:  # JVM
        if any(marker in stderr for marker in JAVA_OOM_MARKERS):
            return "MLE"
    elif run["max_rss_kb"] > memory_limit_mb * 1024:
        return "MLE"
    if run["exit_code"] != 0:
        if any(marker in stderr for marker in NATIVE_OOM_MARKERS + JAVA_OOM_MARKERS):
            return "MLE"
        # SIGKILL that is not a timeout comes from the container OOM killer.
        if run["signal"] == 9:
            return "MLE"
        return "RE"
    if run["output_limit_exceeded"]:
        return "RE"
    if not compare_output(run["stdout"], expected_output):
        return "WRONG_ANSWER"
    return "ACCEPTED"


def judge_submission(language: str, source_code: str, test_cases: list[dict], time_limit_ms: int, memory_limit_mb: int, on_progress=None) -> dict:
    if language not in LANGUAGES:
        return {"verdict": "SYSTEM_ERROR", "error_message": f"Unsupported language: {language}", "test_case_results": []}
    if not test_cases:
        return {"verdict": "SYSTEM_ERROR", "error_message": "Problem has no test cases", "test_case_results": []}
    lang = LANGUAGES[language]
    limit_ms = effective_time_limit_ms(lang, time_limit_ms)
    run_cmd = [part.format(memory_mb=memory_limit_mb) for part in lang["run"]]
    # Address-space cap: limit plus room for the interpreter/runtime mappings.
    as_cap_mb = memory_limit_mb + 64 if lang["cap_address_space"] else 0

    workspace = _workspace(memory_limit_mb)
    try:
        workspace.write_file(lang["filename"], source_code)
        if lang.get("compile"):
            compiled = workspace.run(lang["compile"], "", config.COMPILE_CPU_MS, wall_limit_ms(config.COMPILE_CPU_MS), config.COMPILE_MEMORY_MB if lang["cap_address_space"] else 0)
            if compiled["exit_code"] != 0:
                message = compiled["stderr"] or compiled["stdout"]
                if compiled["timed_out"]:
                    message = "Compilation timed out.\n" + message
                return {
                    "verdict": "CE",
                    "runtime_ms": None,
                    "memory_used_mb": None,
                    "error_message": message[:8000] or "Compilation failed",
                    "test_case_results": [],
                }

        results = []
        final_verdict = "ACCEPTED"
        max_runtime = 0
        max_memory_kb = 0
        isolation = None
        for index, case in enumerate(test_cases):
            run = workspace.run(run_cmd, case["input"], limit_ms, wall_limit_ms(limit_ms), as_cap_mb)
            isolation = run.get("isolation")
            status = classify(run, case["expected_output"], limit_ms, memory_limit_mb, lang)
            # A run stopped by the wall-clock cap has no usable measurement.
            runtime_ms = limit_ms if status == "TLE" else run["cpu_ms"]
            memory_kb = run["max_rss_kb"] if status != "TLE" else 0
            max_runtime = max(max_runtime, runtime_ms)
            max_memory_kb = max(max_memory_kb, memory_kb)
            results.append(
                {
                    "test_case_id": str(case["id"]),
                    "status": status,
                    "runtime_ms": runtime_ms,
                    "memory_used_mb": round(memory_kb / 1024, 2) if status != "TLE" else None,
                    "actual_output": run["stdout"][:5000],
                    "stderr": run["stderr"][:5000],
                }
            )
            if on_progress:
                on_progress(index + 1, len(test_cases))
            if status != "ACCEPTED":
                final_verdict = status
                break  # first failing test decides the verdict
        failing = next((case for case in results if case["status"] != "ACCEPTED"), None)
        error_message = None
        if failing:
            position = results.index(failing) + 1
            error_message = f"Test {position}: {failing['status']}"
            if failing["stderr"].strip():
                error_message += "\n" + failing["stderr"].strip()
        return {
            "verdict": final_verdict,
            "runtime_ms": max_runtime,
            "memory_used_mb": round(max_memory_kb / 1024, 2),
            "error_message": error_message,
            "isolation": isolation,
            "test_case_results": results,
        }
    finally:
        workspace.close()

import os
from pathlib import Path

from process import harden_process

harden_process()


DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://oj_user:oj_secret_password@postgres:5432/online_judge")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://oj_rabbit:oj_rabbit_password@rabbitmq:5672/")
JUDGE_QUEUE_NAME = os.getenv("JUDGE_QUEUE_NAME", "submission_queue")
RESULT_QUEUE_NAME = os.getenv("RESULT_QUEUE_NAME", "result_queue")
WORKER_ID = os.getenv("WORKER_ID", "worker-local")

# "docker": every submission runs in its own throw-away container (strongest).
# "subprocess": runs on the judge host under rlimits, plus Landlock when the
# kernel supports it. Used where Docker is unavailable (e.g. Hugging Face).
JUDGE_EXECUTOR = os.getenv("JUDGE_EXECUTOR", "docker")
SANDBOX_IMAGE = os.getenv("SANDBOX_IMAGE", "distributed-oj-sandbox:latest")
SANDBOX_CPUS = os.getenv("SANDBOX_CPUS", "1")
# off | auto | required  (subprocess mode only)
SANDBOX_LANDLOCK = os.getenv("SANDBOX_LANDLOCK", "auto")
SANDBOX_WORKDIR_ROOT = os.getenv("SANDBOX_WORKDIR_ROOT") or None
RUNNER_PATH = os.getenv("RUNNER_PATH", str(Path(__file__).resolve().parent / "sandbox_image" / "runner.py"))
# Path of runner.py inside the Docker sandbox image.
SANDBOX_RUNNER_PATH = "/opt/oj/runner.py"

def _cpu_fraction() -> float:
    """CPUs available to this container (e.g. 0.1 on Render's free tier).

    Wall-clock caps are divided by this, so programs on a throttled CPU still
    get their full CPU-time limit before the wall-clock safety net fires."""
    override = os.getenv("JUDGE_CPU_FRACTION")
    if override:
        return float(override)
    try:  # cgroup v2
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()[:2]
        if quota != "max":
            return min(1.0, int(quota) / int(period))
    except (OSError, ValueError):
        pass
    try:  # cgroup v1
        quota = int(Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us").read_text())
        period = int(Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us").read_text())
        if quota > 0:
            return min(1.0, quota / period)
    except (OSError, ValueError):
        pass
    return 1.0


CPU_FRACTION = max(0.05, _cpu_fraction())

COMPILE_CPU_MS = int(os.getenv("COMPILE_CPU_MS", "15000"))
COMPILE_MEMORY_MB = int(os.getenv("COMPILE_MEMORY_MB", "1024"))

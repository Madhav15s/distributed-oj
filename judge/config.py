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

COMPILE_CPU_MS = int(os.getenv("COMPILE_CPU_MS", "15000"))
COMPILE_MEMORY_MB = int(os.getenv("COMPILE_MEMORY_MB", "1024"))

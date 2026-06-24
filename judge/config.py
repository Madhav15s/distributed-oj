import os


DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://oj_user:oj_secret_password@postgres:5432/online_judge")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://oj_rabbit:oj_rabbit_password@rabbitmq:5672/")
JUDGE_QUEUE_NAME = os.getenv("JUDGE_QUEUE_NAME", "submission_queue")
RESULT_QUEUE_NAME = os.getenv("RESULT_QUEUE_NAME", "result_queue")
WORKER_ID = os.getenv("WORKER_ID", "worker-local")
JUDGE_EXECUTOR = os.getenv("JUDGE_EXECUTOR", "docker")
SANDBOX_IMAGE = os.getenv("SANDBOX_IMAGE", "distributed-oj-sandbox:latest")
SANDBOX_CPU_QUOTA = os.getenv("SANDBOX_CPU_QUOTA", "50000")

# Distributed Online Judge

An online judge for **Python 3, C++17 and Java 17**: FastAPI, PostgreSQL, Redis, RabbitMQ, horizontally scalable judge workers, sandboxed execution and a React/Monaco frontend with live verdicts over WebSockets.

**Live demo:** https://distributed-oj.onrender.com (free tier: the first request after 15 idle minutes takes about a minute while the app wakes up)

## Architecture

```mermaid
flowchart LR
    B["Browser<br/>React + Monaco"] -- "REST /api" --> A["FastAPI API"]
    A <-- "WebSocket /ws<br/>live verdicts" --> B
    A -- "SQL" --> P[("PostgreSQL")]
    A -- "publish job" --> Q[["RabbitMQ<br/>submission_queue"]]
    Q --> W["Judge workers 1..N"]
    W -- "compile once,<br/>run each test" --> S["Sandbox<br/>Docker container or<br/>Landlock subprocess"]
    W -- "progress events" --> C[("Redis")]
    W -- "verdict" --> R[["RabbitMQ<br/>result_queue"]]
    R --> RS["Result service"]
    RS -- "store verdict" --> P
    RS -- "leaderboard + verdict event" --> C
    C -- "pub/sub" --> A
```

## Results

Measured on the live Render deployment (free tier, 0.15 CPU, 512 MB) with `scripts/smoke_test.py`. Times are CPU time; memory is peak RSS.

| Scenario | Python 3 | C++17 | Java 17 |
|---|---|---|---|
| Correct solution (Accepted) | 16 ms / 8.8 MB | 2 ms / 3.4 MB | 99 ms / 35.7 MB |
| Wrong answer detected | ✓ | not tested | not tested |
| Compile error detected | ✓ | ✓ | ✓ |
| Runtime error detected | ✓ | ✓ | not tested |
| Time limit (2 s) enforced | ✓ | ✓ | not tested |
| Memory limit (256 MB) enforced | ✓ | ✓ | ✓ |

All 19 end-to-end checks pass, including a 99 KB source file, a late WebSocket subscriber and the leaderboard update. A submission that tried to read secrets, open the databases' files, connect to the databases or the internet, write outside its workspace and signal other processes was blocked in every attempt. A CPU-heavy but valid program (727 ms of CPU) is accepted even on the throttled 0.15 CPU instance.

## Run locally (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- App: http://localhost:3000 (nginx serves the frontend and proxies `/api` and `/ws`)
- API docs: http://localhost:8000/docs
- RabbitMQ UI: http://localhost:15672

Seed admin: `admin` / `admin123` (local only; the hosted deployment replaces it, see below).

The seeded problem is `Sum Two Integers`. An accepted Python solution:

```python
a, b = map(int, input().split())
print(a + b)
```

After changing `docker/init.sql`, reset the database with `docker compose down -v`.

For frontend development, run `npm run dev` in `frontend/` (port 3000); Vite proxies `/api` and `/ws` to `http://localhost:8000`.

## Architecture

1. The browser submits code to `POST /api/submissions`.
2. FastAPI stores the submission as `PENDING`, publishes a durable RabbitMQ job (`QUEUED`) and returns its id.
3. The browser opens `/ws/submissions/{id}`. The server subscribes to Redis first and then sends the stored state, so a verdict that finished before the socket connected is never lost. If the socket drops, the client polls the REST API.
4. A judge worker claims the job (idempotently: redelivered jobs for finished submissions are skipped), marks it `RUNNING`, compiles once, runs every test case and streams progress events.
5. The worker publishes the verdict to `result_queue`; the result service stores it with per-test results, updates the Redis leaderboard and publishes the final event.

Judging runs in a background thread so the RabbitMQ heartbeat keeps flowing during long test suites.

## How a submission is judged

- **Compile once** (`g++ -O2 -std=c++17`, `javac`, or a Python syntax check). Failures give `CE` with the compiler output.
- **Run each test** through `judge/sandbox_image/runner.py`, which sets rlimits (CPU, address space, processes, file size, open files) and measures the program itself via the small `oj-exec` helper:
  - **Time** is CPU time (user + sys) of the program, so container start-up and other workers don't count. Java gets `1.5 × limit + 500 ms` for JVM start-up. Sleeping programs are stopped by a wall-clock cap (`3 × limit + 1 s`).
  - **Memory** is the program's peak RSS. Python and C++ run under an address-space cap. Java runs with `-Xmx<limit>` and `OutOfMemoryError` means `MLE`.
- **Verdicts:** `ACCEPTED`, `WRONG_ANSWER` (trailing whitespace and blank lines are ignored), `TLE`, `MLE`, `RE`, `CE`, `SYSTEM_ERROR`. The first failing test decides the verdict.

### Executors

| `JUDGE_EXECUTOR` | Isolation | Used by |
|---|---|---|
| `docker` (default) | A fresh container per submission: `--network none`, read-only root, tmpfs workspace, memory/CPU/PID limits, all capabilities dropped, non-root user | Docker Compose |
| `subprocess` | Runs on the judge host with rlimits, a scrubbed environment and [Landlock](https://docs.kernel.org/userspace-api/landlock.html): read-only system paths, read/write only in its own workspace, no TCP (kernel ≥ 6.7), no signals to other processes (kernel ≥ 6.12) | Hugging Face deployment |

`SANDBOX_LANDLOCK=required` makes subprocess mode refuse to run code when the kernel lacks Landlock.

## Deployment (Render free tier)

`deploy/standalone/Dockerfile` builds one image that runs the API (which also serves the built frontend), the result service and the judge workers under `deploy/standalone/launcher.py`. It also starts PostgreSQL, Redis and RabbitMQ on `127.0.0.1` for any of `DATABASE_URL`, `REDIS_URL` or `RABBITMQ_URL` that is not set, so the same image runs fully self-contained on any Docker host.

`render.yaml` deploys it on free tiers:

| Piece | Service (free tier) |
|---|---|
| Web service (API, frontend, 1 judge worker) | Render free web service, 512 MB, sleeps after 15 min idle |
| Redis | Runs inside the container (only this service uses it; data is disposable) |
| PostgreSQL | [Neon](https://neon.tech) free project |
| RabbitMQ | [CloudAMQP](https://www.cloudamqp.com) free "Little Lemur" instance |

1. Create a Neon project and copy its connection string (`postgresql://...?sslmode=require`).
2. Create a CloudAMQP free instance and copy its AMQP URL (`amqps://...`).
3. In Render choose **New → Blueprint**, pick this repository, and fill in `DATABASE_URL`, `RABBITMQ_URL` and `ADMIN_PASSWORD` when prompted. `SECRET_KEY` is generated.

The schema and seed problem are applied on first boot. The seeded `admin` account takes `ADMIN_PASSWORD`; without it, admin login stays locked (the local default `admin123` is never active in a deployment).

Notes:
- The subprocess sandbox requires Landlock (`SANDBOX_LANDLOCK=required`). If the host kernel lacks it, submissions fail with a clear `SYSTEM_ERROR` instead of running unconfined. The startup log line `sandbox isolation probe` shows the kernel's Landlock ABI version.
- On 512 MB, keep Java problems at a memory limit of 128 MB or less: the JVM's own overhead counts toward the instance's memory.
- `scripts/deploy_hf_space.py` deploys the same image to a Hugging Face Docker Space (needs a PRO plan).

## Tests

```bash
pip install -r api/requirements.txt -r judge/requirements.txt
gcc -O2 -o /usr/local/bin/oj-exec judge/sandbox_image/oj-exec.c   # optional: exact memory figures
PYTHONPATH=api:judge SECRET_KEY=test pytest api/tests judge/tests
```

End-to-end check of a running deployment (every verdict in every language, the WebSocket race and the leaderboard):

```bash
pip install httpx websockets
python scripts/smoke_test.py --base-url http://localhost:3000
```

## Main API

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/problems`, `GET /api/problems/{slug}`
- `POST /api/problems`, `PATCH /api/problems/{problem_id}`, `DELETE /api/problems/{problem_id}` (admin)
- `POST /api/admin/problems/{problem_id}/test-cases`, `DELETE /api/admin/test-cases/{id}`, `GET /api/admin/submissions` (admin)
- `POST /api/submissions`, `GET /api/submissions`, `GET /api/submissions/{submission_id}`
- `GET /api/leaderboard`
- `GET /health`
- `WS /ws/submissions/{submission_id}`

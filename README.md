# Distributed Online Judge

An online judge for **Python 3, C++17 and Java 17**: FastAPI, PostgreSQL, Redis, RabbitMQ, horizontally scalable judge workers, sandboxed execution and a React/Monaco frontend with live verdicts over WebSockets.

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

## Deployment (Hugging Face Spaces, free tier)

`deploy/huggingface/Dockerfile` builds one image that runs PostgreSQL, Redis and RabbitMQ on `127.0.0.1`, plus the API (which also serves the built frontend on port 7860), the result service and two judge workers, supervised by `deploy/huggingface/launcher.py`. Internal service passwords are random on every boot.

```bash
pip install huggingface_hub
HF_TOKEN=... ADMIN_PASSWORD=... SECRET_KEY=... python scripts/deploy_hf_space.py --space <user>/distributed-oj
```

Space secrets: `ADMIN_PASSWORD` (the `admin` account stays locked without it), `SECRET_KEY` (JWT key), and optionally `DATABASE_URL` for an external PostgreSQL such as Neon. Without an external database, data resets whenever the Space restarts; free Spaces also sleep after a period without traffic.

`.github/workflows/deploy.yml` redeploys on every push to `main` once an `HF_TOKEN` repository secret exists (the Space name can be overridden with an `HF_SPACE` repository variable).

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

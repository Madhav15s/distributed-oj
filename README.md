# Distributed Online Judge

[![Live demo](https://img.shields.io/badge/live%20demo-distributed--oj.onrender.com-2ea44f)](https://distributed-oj.onrender.com)
[![Tests](https://github.com/madhav15s/distributed-oj/actions/workflows/test.yml/badge.svg)](https://github.com/madhav15s/distributed-oj/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB)
![React](https://img.shields.io/badge/react-18-61DAFB)

A distributed online judge for **Python 3, C++17 and Java 17**. Submissions flow through a message queue to horizontally scalable judge workers, run in an isolated sandbox, and stream their verdicts back to the browser in real time.

**Live demo: [distributed-oj.onrender.com](https://distributed-oj.onrender.com)**

> Hosted on free tiers: after 15 idle minutes the first request takes about a minute while the service wakes up.

## Features

- **Three languages** with a Monaco code editor: Python 3, C++17 and Java 17
- **Accurate verdicts:** Accepted, Wrong Answer, Compile Error, Runtime Error, Time Limit Exceeded and Memory Limit Exceeded, based on each program's own CPU time and peak memory
- **Live results** over WebSockets, including per-test progress while a submission is judged
- **Isolated execution:** a fresh Docker container per submission, or a Landlock-confined process where Docker is unavailable
- **Scalable design:** RabbitMQ distributes jobs across any number of judge workers; redelivered jobs are handled idempotently
- **Leaderboard** cached in Redis and rebuilt from PostgreSQL when needed
- **Admin panel** for creating problems with sample and hidden test cases
- **Rate limiting** on submissions and JWT authentication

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

1. The browser submits code to `POST /api/submissions`. The API stores it as `PENDING`, publishes a durable job to RabbitMQ and returns the submission id.
2. The browser opens `/ws/submissions/{id}`. The server subscribes to Redis *before* reading the stored state, so a verdict that finishes before the socket connects is never lost; if the socket drops, the client falls back to polling.
3. A judge worker claims the job, compiles the source once, runs every test case in the sandbox and streams progress events.
4. The result service stores the verdict and per-test results, updates the leaderboard and publishes the final event, which the API forwards to the browser.

## Results

Measured on the live deployment (Render free tier: 0.15 CPU, 512 MB) with [`scripts/smoke_test.py`](scripts/smoke_test.py). Times are CPU time; memory is peak resident memory.

| Scenario | Python 3 | C++17 | Java 17 |
|---|:---:|:---:|:---:|
| Accepted solution (time / memory) | 11 ms / 8.9 MB | 1 ms / 3.7 MB | 96 ms / 35.8 MB |
| Wrong Answer detected | ✓ | ✓ | ✓ |
| Compile Error detected | ✓ | ✓ | ✓ |
| Runtime Error detected | ✓ | ✓ | ✓ |
| Time limit enforced (2 s; 3.5 s for Java) | ✓ | ✓ | ✓ |
| Memory limit enforced (256 MB) | ✓ | ✓ | ✓ |

All 23 end-to-end checks pass, including a 99 KB source file, a WebSocket client that connects after judging has finished, and the leaderboard update. In a security test, a submission that tried to read secrets, open database files, connect to the databases or the internet, write outside its workspace and signal other processes was blocked in every attempt.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS, Monaco Editor |
| API | FastAPI, SQLAlchemy, Pydantic, JWT authentication |
| Messaging | RabbitMQ (durable queues with a dead-letter queue) |
| Data | PostgreSQL, Redis (leaderboard, rate limiting, pub/sub) |
| Judge | Python workers, Docker or Landlock sandbox, rlimits |
| Deployment | Docker Compose (local), Render + Neon + CloudAMQP (hosted) |
| CI | GitHub Actions: unit tests, frontend build, all Docker images |

## Getting started

Requirements: Docker with Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL |
|---|---|
| Application | http://localhost:3000 |
| API documentation (Swagger) | http://localhost:8000/docs |
| RabbitMQ management | http://localhost:15672 |

Sign in with the local seed account `admin` / `admin123` and open **Sum Two Integers**. An accepted Python solution:

```python
a, b = map(int, input().split())
print(a + b)
```

After editing `docker/init.sql`, reset the database with `docker compose down -v`. For frontend development, run `npm run dev` in `frontend/`; Vite proxies `/api` and `/ws` to `http://localhost:8000`.

## How judging works

- **Compile once** per submission (`g++ -O2 -std=c++17`, `javac`, or a Python syntax check). A failure returns `CE` with the compiler output.
- **Run each test case** through [`runner.py`](judge/sandbox_image/runner.py), which applies resource limits (CPU, address space, processes, output size, open files) and measures the program through a small C helper, [`oj-exec`](judge/sandbox_image/oj-exec.c):
  - **Time** is the program's CPU time, so container start-up and other workers' load do not count. Java receives `1.5 × limit + 500 ms` for JVM start-up. A wall-clock safety net stops programs that sleep or block, scaled to the CPU share of the host.
  - **Memory** is the program's peak resident memory. Python and C++ run under an address-space cap; Java runs with `-Xmx<limit>`, and `OutOfMemoryError` is reported as `MLE`.
- **Output comparison** ignores trailing whitespace and trailing blank lines. The first failing test decides the verdict.

### Sandbox modes

| `JUDGE_EXECUTOR` | Isolation | Used by |
|---|---|---|
| `docker` (default) | A new container per submission: no network, read-only root filesystem, tmpfs workspace, memory/CPU/process limits, all capabilities dropped, non-root user | Docker Compose |
| `subprocess` | Runs on the judge host with resource limits, an empty environment and [Landlock](https://docs.kernel.org/userspace-api/landlock.html): read-only system paths, read/write only in its own workspace, no TCP connections and no signals to other processes | Hosted deployment |

With `SANDBOX_LANDLOCK=required`, subprocess mode refuses to run code if the kernel does not support Landlock.

## Deployment

[`deploy/standalone/Dockerfile`](deploy/standalone/Dockerfile) builds a single image that runs the API (which also serves the frontend), the result service and the judge workers under [`launcher.py`](deploy/standalone/launcher.py). Any of PostgreSQL, Redis or RabbitMQ without an external URL is started inside the container, so the same image also runs fully self-contained on any Docker host.

The live demo uses free tiers only:

| Component | Service |
|---|---|
| Application, Redis, judge worker | Render free web service ([`render.yaml`](render.yaml)) |
| PostgreSQL | Neon |
| RabbitMQ | CloudAMQP |

To deploy your own copy:

1. Create a free [Neon](https://neon.tech) project and copy its connection string.
2. Create a free [CloudAMQP](https://www.cloudamqp.com) instance and copy its AMQP URL.
3. In [Render](https://render.com), choose **New → Blueprint**, select this repository, and enter `DATABASE_URL`, `RABBITMQ_URL` and `ADMIN_PASSWORD` when prompted.

The database schema and the sample problem are created on first start. The `admin` account uses `ADMIN_PASSWORD`; the local default password is never active in a deployment. On a 512 MB instance, keep Java problems at a memory limit of 128 MB or less.

## Testing

```bash
pip install -r api/requirements.txt -r judge/requirements.txt
gcc -O2 -o /usr/local/bin/oj-exec judge/sandbox_image/oj-exec.c   # optional: exact memory figures
PYTHONPATH=api:judge SECRET_KEY=test pytest api/tests judge/tests
```

End-to-end test against a running instance (every verdict in every language, the WebSocket race and the leaderboard):

```bash
pip install httpx websockets
python scripts/smoke_test.py --base-url http://localhost:3000
```

## API reference

Interactive documentation is available at `/docs` on a local instance.

| Method | Endpoint | Access |
|---|---|---|
| `POST` | `/api/auth/register`, `/api/auth/login` | Public |
| `GET` | `/api/auth/me` | User |
| `GET` | `/api/problems`, `/api/problems/{slug}` | Public |
| `POST` `PATCH` `DELETE` | `/api/problems`, `/api/problems/{id}` | Admin |
| `POST` `DELETE` | `/api/admin/problems/{id}/test-cases`, `/api/admin/test-cases/{id}` | Admin |
| `GET` | `/api/admin/submissions` | Admin |
| `POST` `GET` | `/api/submissions`, `/api/submissions/{id}` | User |
| `GET` | `/api/leaderboard` | Public |
| `GET` | `/health` | Public |
| `WS` | `/ws/submissions/{id}` | Public |

## Project structure

```
api/                  FastAPI application: routes, models, schemas, WebSocket
judge/                Judge worker, result service, sandbox and language settings
  sandbox_image/      Sandbox container image, runner.py and the oj-exec helper
frontend/             React single-page application
docker/init.sql       Database schema and seed data
deploy/standalone/    Single-container image and process launcher
scripts/              End-to-end smoke test and deployment helpers
docker-compose.yml    Local multi-container setup
render.yaml           Render deployment blueprint
```

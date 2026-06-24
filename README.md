# Distributed Online Judge

A Dockerized online judge platform with FastAPI, PostgreSQL, Redis, RabbitMQ, three judge workers, Docker sandbox execution, a React/Monaco frontend, and GitHub Actions for test/build/deploy.

## Run Locally

```bash
cp .env.example .env
docker compose up --build
```

Open:

- Frontend: http://localhost:3000
- API docs: http://localhost:8000/docs
- RabbitMQ UI: http://localhost:15672

Seed admin:

- Email or username: `admin`
- Password: `admin123`

The seeded problem is `Sum Two Integers`. A Python accepted solution is:

```python
a, b = map(int, input().split())
print(a + b)
```

If you change `docker/init.sql` after first boot, reset the local database with:

```bash
docker compose down -v
docker compose up --build
```

## Architecture

1. React submits code to `POST /api/submissions`.
2. FastAPI stores the submission as `PENDING`, publishes a durable RabbitMQ job, and returns a `submission_id`.
3. The frontend opens `ws://localhost:8000/ws/submissions/{submission_id}`.
4. One judge worker consumes the job, marks it `RUNNING`, fetches test cases from PostgreSQL, and executes code.
5. Docker sandbox mode runs code with `--network none`, memory/CPU limits, PID limits, dropped capabilities, and `no-new-privileges`.
6. The worker publishes a verdict to `result_queue`.
7. Result service persists verdicts, stores per-test-case results, updates Redis leaderboard sorted sets, and publishes a Redis event.
8. FastAPI WebSocket forwards the verdict to the browser.

## Sandbox Modes

Default mode is Docker:

```env
JUDGE_EXECUTOR=docker
SANDBOX_IMAGE=distributed-oj-sandbox:latest
```

For quick local debugging on systems where Docker-in-Docker socket access is awkward, set:

```env
JUDGE_EXECUTOR=subprocess
```

Subprocess mode is intentionally insecure and should never be used for untrusted code.

## Main API

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `GET /api/problems`
- `GET /api/problems/{slug}`
- `POST /api/problems` as admin
- `PATCH /api/problems/{problem_id}` as admin
- `DELETE /api/problems/{problem_id}` as admin
- `POST /api/admin/problems/{problem_id}/test-cases` as admin
- `POST /api/submissions`
- `GET /api/submissions`
- `GET /api/submissions/{submission_id}`
- `GET /api/leaderboard`
- `WS /ws/submissions/{submission_id}`

## CI/CD

`.github/workflows/test.yml` installs dependencies, runs Python tests, builds the frontend, and builds Docker images.

`.github/workflows/deploy.yml` publishes images to GHCR on pushes to `main` and deploys on EC2 over SSH. Required secrets:

- `GHCR_TOKEN`
- `EC2_HOST`
- `EC2_USER`
- `EC2_SSH_KEY`

The EC2 host is expected to have this repository checked out at `/opt/distributed-oj`, Docker installed, and a production `.env` file present.

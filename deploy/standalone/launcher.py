#!/usr/bin/env python3
"""Run the whole online judge in one container (Render, Hugging Face, any VM).

Starts PostgreSQL, Redis and RabbitMQ on 127.0.0.1 unless DATABASE_URL,
REDIS_URL or RABBITMQ_URL point at external services, then the API (which also
serves the built frontend), the result service and the judge workers, and
restarts any app process that exits. Meant to run as PID 1: it reaps orphans.

Security model (no Docker available, everything runs as one uid):
  * Internal passwords are random per boot and only live in config files
    inside PRIVATE_DIR and in the environment of non-dumpable app processes.
  * Submitted programs run under Landlock: read-only system paths, read/write
    only in their own workspace, no TCP (kernel >= 6.7) - so PRIVATE_DIR, the
    database files and the services are out of reach.

  * The platform's environment (which may hold external database passwords)
    is only ever seen by this process, which makes itself non-dumpable first.

Environment:
  ADMIN_PASSWORD   password for the seeded "admin" account (required to log in as admin)
  SECRET_KEY       JWT signing key (random per boot if unset: logins reset on restart)
  DATABASE_URL     external PostgreSQL (e.g. Neon); local, ephemeral one if unset
  REDIS_URL        external Redis/Valkey; local one if unset
  RABBITMQ_URL     external RabbitMQ (e.g. CloudAMQP); local one if unset
  JUDGE_WORKERS    number of judge worker processes (default 2)
  SANDBOX_LANDLOCK auto | required | off (default required)
"""

import ctypes
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

APP_DIR = Path(os.getenv("OJ_APP_DIR", "/opt/oj"))
HOME = Path(os.getenv("HOME", "/home/ubuntu"))
PRIVATE_DIR = HOME / "oj-private"
PORT = int(os.getenv("PORT", "7860"))
PG_BIN = Path(os.getenv("PG_BIN", "/usr/lib/postgresql/16/bin"))
PYTHON = sys.executable

children: dict[str, dict] = {}
shutting_down = False


def log(message: str) -> None:
    print(f"[launcher] {message}", flush=True)


def make_nondumpable() -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE = 0


def wait_for_port(port: int, name: str, timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as sock:
            sock.settimeout(1)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                log(f"{name} is accepting connections on {port}")
                return
        time.sleep(0.5)
    raise RuntimeError(f"{name} did not start on port {port}")


def spawn(name: str, cmd: list[str], env: dict, cwd: Path | None = None) -> None:
    proc = subprocess.Popen(cmd, env=env, cwd=cwd, stdin=subprocess.DEVNULL)
    children[name] = {"cmd": cmd, "env": env, "cwd": cwd, "proc": proc, "restarts": 0, "started": time.monotonic()}
    log(f"started {name} (pid {proc.pid})")


def base_env() -> dict:
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TZ")
    return {key: os.environ[key] for key in keep if key in os.environ} | {"LANG": "C.UTF-8"}


# --- infrastructure ----------------------------------------------------------

def start_postgres(password: str) -> str:
    data = PRIVATE_DIR / "pgdata"
    if not (data / "PG_VERSION").exists():
        pwfile = PRIVATE_DIR / "pg.pw"
        pwfile.write_text(password)
        subprocess.run(
            [str(PG_BIN / "initdb"), "-D", str(data), "-U", "oj_user", "--pwfile", str(pwfile), "--auth", "scram-sha-256", "-E", "UTF8", "--no-instructions"],
            check=True,
            env=base_env(),
            stdout=subprocess.DEVNULL,
        )
        pwfile.unlink()
    spawn(
        "postgres",
        [
            str(PG_BIN / "postgres"), "-D", str(data),
            "-c", "listen_addresses=127.0.0.1", "-c", "port=5432",
            "-c", "unix_socket_directories=",  # TCP only
            "-c", "max_connections=100", "-c", "shared_buffers=128MB",
            "-c", "fsync=off", "-c", "synchronous_commit=off",  # data is ephemeral anyway
        ],
        base_env(),
    )
    wait_for_port(5432, "postgres")
    return f"postgresql://oj_user:{password}@127.0.0.1:5432/online_judge"


def start_redis(password: str) -> str:
    conf = PRIVATE_DIR / "redis.conf"
    conf.write_text(
        "bind 127.0.0.1\nport 6379\nprotected-mode yes\n"
        f"requirepass {password}\n"
        f"dir {PRIVATE_DIR}\nsave \"\"\nappendonly no\nmaxmemory 512mb\nmaxmemory-policy noeviction\n"
    )
    conf.chmod(0o600)
    spawn("redis", ["redis-server", str(conf)], base_env())
    wait_for_port(6379, "redis")
    return f"redis://:{password}@127.0.0.1:6379/0"


def start_rabbitmq(password: str) -> str:
    base = PRIVATE_DIR / "rabbitmq"
    base.mkdir(exist_ok=True)
    conf = base / "rabbitmq.conf"
    conf.write_text(
        "listeners.tcp.default = 127.0.0.1:5672\n"
        "default_user = oj_rabbit\n"
        f"default_pass = {password}\n"
        "loopback_users = none\n"
        "vm_memory_high_watermark.absolute = 1GB\n"
        "disk_free_limit.absolute = 50MB\n"
    )
    conf.chmod(0o600)
    (base / "enabled_plugins").write_text("[].\n")
    env = base_env() | {
        "HOME": str(base),  # Erlang cookie lives here, out of reach of submissions
        "RABBITMQ_CONFIG_FILE": str(conf),
        "RABBITMQ_MNESIA_BASE": str(base / "mnesia"),
        "RABBITMQ_LOG_BASE": str(base / "log"),
        "RABBITMQ_LOGS": "-",
        "RABBITMQ_ENABLED_PLUGINS_FILE": str(base / "enabled_plugins"),
        "RABBITMQ_PID_FILE": str(base / "rabbitmq.pid"),
        "RABBITMQ_NODENAME": "rabbit@localhost",
        "RABBITMQ_DIST_PORT": "25672",
        "ERL_EPMD_ADDRESS": "127.0.0.1",
        "RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS": "-kernel inet_dist_use_interface {127,0,0,1}",
    }
    spawn("rabbitmq", ["/usr/lib/rabbitmq/bin/rabbitmq-server"], env)
    wait_for_port(5672, "rabbitmq", timeout=180)
    return f"amqp://oj_rabbit:{password}@127.0.0.1:5672/%2F"


def prepare_database(database_url: str, admin_password: str | None, local: bool) -> None:
    import psycopg2
    from passlib.context import CryptContext

    if local:
        admin_url = database_url.rsplit("/", 1)[0] + "/postgres"
        conn = psycopg2.connect(admin_url)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = 'online_judge'")
            if not cur.fetchone():
                cur.execute("CREATE DATABASE online_judge")
        conn.close()

    conn = psycopg2.connect(database_url)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.users')")
            if cur.fetchone()[0] is None:
                log("applying schema and seed data")
                cur.execute((APP_DIR / "docker" / "init.sql").read_text())
            # Never leave the published default admin password active.
            password = admin_password or secrets.token_urlsafe(32)
            hashed = CryptContext(schemes=["bcrypt"]).hash(password)
            cur.execute("UPDATE users SET hashed_password = %s WHERE username = 'admin'", (hashed,))
        if not admin_password:
            log("ADMIN_PASSWORD is not set: the admin account is locked (random password).")
    finally:
        conn.close()


def probe_isolation() -> str:
    result = subprocess.run([PYTHON, "-I", str(APP_DIR / "judge" / "sandbox_image" / "runner.py"), "--probe"], capture_output=True, text=True)
    return result.stdout.strip()


# --- supervision ---------------------------------------------------------------

def reap() -> dict[int, int]:
    """Collect every exited child (ours and re-parented orphans) without blocking."""
    exited = {}
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return exited
        if pid == 0:
            return exited
        exited[pid] = os.waitstatus_to_exitcode(status)


def shutdown(*_args) -> None:
    global shutting_down
    shutting_down = True
    log("shutting down")
    for name in reversed(list(children)):
        try:
            children[name]["proc"].terminate()
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 20
    remaining = {info["proc"].pid for info in children.values()}
    while remaining and time.monotonic() < deadline:
        remaining -= set(reap())
        time.sleep(0.2)
    for info in children.values():
        if info["proc"].pid in remaining:
            info["proc"].kill()
    sys.exit(0)


def supervise() -> None:
    infrastructure = {"postgres", "redis", "rabbitmq"}
    while not shutting_down:
        time.sleep(1)
        exited = reap()
        for name, info in list(children.items()):
            if info["proc"].pid not in exited:
                continue
            code = exited[info["proc"].pid]
            if name in infrastructure:
                # Restarting a datastore under running clients is not worth the
                # complexity here: exit and let the platform restart the container.
                log(f"{name} exited with {code}; stopping container")
                shutdown()
            delay = min(30, 2 ** min(info["restarts"], 5)) if time.monotonic() - info["started"] < 60 else 1
            log(f"{name} exited with {code}; restarting in {delay}s")
            time.sleep(delay)
            restarts = info["restarts"] + 1
            spawn(name, info["cmd"], info["env"], info["cwd"])
            children[name]["restarts"] = restarts


def main() -> None:
    make_nondumpable()
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    PRIVATE_DIR.chmod(0o700)

    log(f"sandbox isolation probe: {probe_isolation()}")
    external_db = os.getenv("DATABASE_URL")
    database_url = external_db or start_postgres(secrets.token_urlsafe(24))
    redis_url = os.getenv("REDIS_URL") or start_redis(secrets.token_urlsafe(24))
    rabbitmq_url = os.getenv("RABBITMQ_URL") or start_rabbitmq(secrets.token_urlsafe(24))
    log("using " + ", ".join(f"{kind} {'external' if os.getenv(var) else 'local'}" for kind, var in (("database", "DATABASE_URL"), ("redis", "REDIS_URL"), ("rabbitmq", "RABBITMQ_URL"))))
    prepare_database(database_url, os.getenv("ADMIN_PASSWORD") or None, local=not external_db)

    app_env = base_env() | {
        "DATABASE_URL": database_url,
        "REDIS_URL": redis_url,
        "RABBITMQ_URL": rabbitmq_url,
        "SECRET_KEY": os.getenv("SECRET_KEY") or secrets.token_urlsafe(48),
        "FRONTEND_ORIGIN": os.getenv("FRONTEND_ORIGIN", f"http://localhost:{PORT}"),
        "RATE_LIMIT_SUBMISSIONS_PER_MINUTE": os.getenv("RATE_LIMIT_SUBMISSIONS_PER_MINUTE", "10"),
        "ACCESS_TOKEN_EXPIRE_MINUTES": os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "720"),
        "JUDGE_EXECUTOR": "subprocess",
        "SANDBOX_LANDLOCK": os.getenv("SANDBOX_LANDLOCK", "required"),
        "OJ_NONDUMPABLE": "1",
        "PYTHONUNBUFFERED": "1",
    }
    api_env = app_env | {"PYTHONPATH": str(APP_DIR / "api"), "STATIC_DIR": str(APP_DIR / "frontend")}
    judge_env = app_env | {"PYTHONPATH": str(APP_DIR / "judge")}

    spawn("result_service", [PYTHON, "result_service.py"], judge_env, APP_DIR / "judge")
    for index in range(1, int(os.getenv("JUDGE_WORKERS", "2")) + 1):
        spawn(f"judge_worker_{index}", [PYTHON, "worker.py"], judge_env | {"WORKER_ID": f"worker-{index}"}, APP_DIR / "judge")
    spawn(
        "api",
        [PYTHON, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(PORT), "--proxy-headers", "--forwarded-allow-ips", "*"],
        api_env,
        APP_DIR / "api",
    )
    wait_for_port(PORT, "api")
    log("online judge is up")
    supervise()


if __name__ == "__main__":
    if shutil.which("redis-server") is None and not os.getenv("REDIS_URL"):
        sys.exit("redis-server not found: run this inside the deployment image")
    main()

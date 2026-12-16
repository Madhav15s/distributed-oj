# All-in-one image: Render (render.yaml), Hugging Face Spaces, or any Docker host.
# Build context: repository root.

FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Datastores (used when no external URL is configured) and the judge toolchains.
# The whole update+install is retried: if Ubuntu publishes an update while a
# slow build is downloading, the old .deb files 404 and the index must be refreshed.
RUN for attempt in 1 2 3; do \
        apt-get -o Acquire::Retries=5 update \
        && apt-get -o Acquire::Retries=5 install -y --no-install-recommends postgresql-16 redis-server rabbitmq-server python3 python3-venv gcc g++ libc6-dev openjdk-17-jdk-headless ca-certificates \
        && ok=1 && break; \
        echo "apt attempt $attempt failed; retrying"; sleep 10; \
    done \
    && [ "$ok" = 1 ] \
    && rm -rf /var/lib/apt/lists/*

COPY judge/sandbox_image/oj-exec.c /tmp/oj-exec.c
RUN gcc -O2 -Wall -o /usr/local/bin/oj-exec /tmp/oj-exec.c && rm /tmp/oj-exec.c

COPY api/requirements.txt /tmp/api-requirements.txt
COPY judge/requirements.txt /tmp/judge-requirements.txt
RUN python3 -m venv /opt/oj/venv \
    && /opt/oj/venv/bin/pip install --no-cache-dir -r /tmp/api-requirements.txt -r /tmp/judge-requirements.txt

COPY api/ /opt/oj/api/
COPY judge/ /opt/oj/judge/
COPY docker/init.sql /opt/oj/docker/init.sql
COPY deploy/standalone/launcher.py /opt/oj/launcher.py
COPY --from=frontend /src/dist /opt/oj/frontend

# Run unprivileged (Hugging Face requires uid 1000: "ubuntu" in this base image).
USER 1000
ENV HOME=/home/ubuntu PATH=/opt/oj/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
WORKDIR /home/ubuntu
EXPOSE 7860

# The launcher is PID 1: it keeps platform secrets in a non-dumpable process
# and reaps orphaned processes.
CMD ["/opt/oj/venv/bin/python", "/opt/oj/launcher.py"]

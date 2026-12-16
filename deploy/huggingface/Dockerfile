# All-in-one image for Hugging Face Spaces (Docker SDK).
# Build context: repository root. The Space repo has this file at its root.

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

# Datastores, the three judge toolchains and tini (reaps orphaned processes).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-16 redis-server rabbitmq-server \
        python3 python3-venv gcc g++ libc6-dev openjdk-17-jdk-headless \
        tini ca-certificates \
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
COPY deploy/huggingface/launcher.py /opt/oj/launcher.py
COPY --from=frontend /src/dist /opt/oj/frontend

# Spaces run the container as uid 1000 ("ubuntu" in this base image).
USER 1000
ENV HOME=/home/ubuntu PATH=/opt/oj/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
WORKDIR /home/ubuntu
EXPOSE 7860

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/opt/oj/venv/bin/python", "/opt/oj/launcher.py"]

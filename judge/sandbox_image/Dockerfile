FROM ubuntu:24.04

# The whole update+install is retried: if Ubuntu publishes an update while a
# slow build is downloading, the old .deb files 404 and the index must be refreshed.
RUN for attempt in 1 2 3; do \
        apt-get -o Acquire::Retries=5 update \
        && apt-get -o Acquire::Retries=5 install -y --no-install-recommends python3 gcc g++ libc6-dev openjdk-17-jdk-headless ca-certificates \
        && ok=1 && break; \
        echo "apt attempt $attempt failed; retrying"; sleep 10; \
    done \
    && [ "$ok" = 1 ] \
    && useradd -m -u 10001 judge \
    && rm -rf /var/lib/apt/lists/*

COPY oj-exec.c /tmp/oj-exec.c
RUN gcc -O2 -Wall -o /usr/local/bin/oj-exec /tmp/oj-exec.c && rm /tmp/oj-exec.c
COPY runner.py /opt/oj/runner.py

USER judge
WORKDIR /workspace

CMD ["sh"]

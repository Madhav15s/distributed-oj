FROM ubuntu:24.04

RUN apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends python3 gcc g++ libc6-dev openjdk-17-jdk-headless ca-certificates \
    && useradd -m -u 10001 judge \
    && rm -rf /var/lib/apt/lists/*

COPY oj-exec.c /tmp/oj-exec.c
RUN gcc -O2 -Wall -o /usr/local/bin/oj-exec /tmp/oj-exec.c && rm /tmp/oj-exec.c
COPY runner.py /opt/oj/runner.py

USER judge
WORKDIR /workspace

CMD ["sh"]

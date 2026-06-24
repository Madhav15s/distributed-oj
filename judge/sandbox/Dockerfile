FROM ubuntu:24.04

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 g++ openjdk-17-jdk-headless ca-certificates \
    && useradd -m -u 10001 judge \
    && rm -rf /var/lib/apt/lists/*

USER judge
WORKDIR /workspace

CMD ["sh"]

FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

# Clean repository at the recorded base commit (pallets/click 8.5.1)
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
RUN git clone https://github.com/pallets/click.git /app \
    && cd /app \
    && git checkout --detach ${BASE_COMMIT} \
    && test "$(git rev-parse HEAD)" = "${BASE_COMMIT}"

WORKDIR /app

RUN pip install --no-cache-dir -e . pytest==8.4.1

COPY . /tests/

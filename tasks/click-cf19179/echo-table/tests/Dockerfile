FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates less \
    && rm -rf /var/lib/apt/lists/*

# Repository at the recorded base commit (8.5.1)
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1
RUN git clone https://github.com/pallets/click.git /app \
    && cd /app \
    && git checkout --detach ${BASE_COMMIT} \
    && test "$(git rev-parse HEAD)" = "${BASE_COMMIT}"

WORKDIR /app

RUN pip install --no-cache-dir -e . pytest==8.4.1 iniconfig==2.3.1 packaging==26.4 pluggy==1.7.0 Pygments==2.21.0

COPY . /tests/

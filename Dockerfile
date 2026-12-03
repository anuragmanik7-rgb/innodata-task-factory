# The pipeline itself in a container (the guide says judges run it in a standardized Docker environment).
#
# It does not run a Docker daemon of its own. It talks to the host's daemon through the mounted socket and starts the
# task and test containers there (docker-outside-of-docker). Because Harbor hands host paths to the daemon, the repository
# and the starter clone are mounted at the SAME absolute path inside the container as on the host; scripts/docker-run.sh
# and scripts/docker-run.ps1 do that. The pipeline's own code is not baked into the image: it is used from the mounted
# checkout, so evidence/, tasks/ and llm_cache/ are written straight into it.
FROM docker:27-cli AS dockercli

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system --add safe.directory '*'

# Docker CLI and the compose plugin (Harbor starts its trial containers with `docker compose`).
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose

ENV PYTHONUTF8=1 LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

# Third-party dependencies only, read from pyproject.toml so the two cannot drift apart.
COPY pyproject.toml /tmp/pyproject.toml
RUN pip install $(python -c "import tomllib; print(' '.join(tomllib.load(open('/tmp/pyproject.toml','rb'))['project']['dependencies']))")

ENTRYPOINT ["python", "-m", "tfactory"]

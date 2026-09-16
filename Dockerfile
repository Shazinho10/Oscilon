# Runs the bridge API (src/oscilon/api/routes.py). Each request it serves shells out to
# the same `oscilon "<prompt>"` CLI you'd run by hand, which in turn launches
# sibling Manim renderer containers via the host Docker daemon — so this
# image needs the `docker` client (not a daemon) and the host's socket
# mounted in at run time (see docker-compose.app.yml).
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Just the CLI binary — it talks to whatever daemon /var/run/docker.sock
# is bind-mounted from, it doesn't run one itself.
COPY --from=docker:27-cli /usr/local/bin/docker /usr/local/bin/docker

RUN pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY . .
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:${PATH}"

EXPOSE 8000
CMD ["sh", "-c", "set -e; echo 'Running database migrations...'; alembic upgrade head; echo 'Migrations complete. Starting API server...'; uvicorn app.main:app --host 0.0.0.0 --port 8000"]

# syntax=docker/dockerfile:1

# ---- Build stage: resolve dependencies into a virtualenv with uv ------------
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app

# Install dependencies first so code changes do not invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# ---- Model stage: the embedding model, cached until its version changes ------
FROM python:3.13-slim AS model
WORKDIR /download
COPY rag/model_download.py .
RUN python model_download.py /opt/models

# ---- Runtime stage ----------------------------------------------------------
FROM python:3.13-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

# Run as an unprivileged user: a compromised parser should not own the container.
RUN groupadd --system app && useradd --system --gid app --home /app app

# A new Docker volume copies the ownership of the folder it is mounted on, so this
# is what lets the unprivileged user write uploads and the language model.
RUN mkdir -p /data/files /models && chown -R app:app /data /models
ENV FILE_STORAGE_ROOT=/data/files

COPY --from=build /opt/venv /opt/venv
COPY --from=model /opt/models /opt/models
ENV EMBEDDING_MODEL_DIR=/opt/models
COPY --chown=app:app . .

USER app
EXPOSE 8000

CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000"]

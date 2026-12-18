# The API on Cloud Run (RUNNING.md → Deploy). uv's Docker pattern: dependencies first, then the code.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY . .
RUN uv sync --locked
CMD exec uvicorn wdb_api.app:app --host 0.0.0.0 --port ${PORT:-8080}

# BubuBook: one container, one process. The API and the built frontend are both
# served on port 8787. User data lives in the volume mounted at /data.
#
#   docker compose up -d --build        (see README.md, "Pasang di VPS")

# ---- Stage 1: build the frontend ------------------------------------------------
# Node 24 (24.15 or newer): inside `engines.node` of frontend/package.json, and the
# line the CI workflow uses.
FROM node:24-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: install the backend into /app/.venv -------------------------------
FROM python:3.12-slim AS backend
ARG UV_VERSION=0.13.9
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON_PREFERENCE=only-system \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --no-cache-dir "uv==${UV_VERSION}"
WORKDIR /app
# Dependencies first, so this layer is reused until pyproject.toml or uv.lock change.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# The project itself. It is installed in place (editable) on purpose: the app finds
# backend/alembic, frontend/dist, content/, and mascots/ relative to /app.
COPY README.md alembic.ini ./
COPY backend/bububook backend/bububook
COPY backend/alembic backend/alembic
RUN uv sync --locked --no-dev

# ---- Stage 3: the runtime image --------------------------------------------------
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:${PATH}" \
    BUBU_HOST=0.0.0.0 \
    BUBU_PORT=8787 \
    BUBU_DATA_DIR=/data

# A user without root rights. /app stays read-only for it; only /data is writable.
RUN groupadd --gid 1000 bubu \
    && useradd --uid 1000 --gid bubu --no-create-home --home-dir /data --shell /usr/sbin/nologin bubu \
    && mkdir /data \
    && chown bubu:bubu /data

WORKDIR /app
COPY --from=backend /app /app
# Mount over these to use your own links or to add a mascot pack (see README.md).
COPY content content
COPY mascots mascots
COPY --from=frontend /build/frontend/dist frontend/dist

USER bubu
VOLUME ["/data"]
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=3)"]

CMD ["bububook", "start"]

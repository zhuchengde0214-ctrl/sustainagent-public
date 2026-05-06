# ============================================================
# SustainAgent — Multi-stage Docker image
#
# Services:
#   FastAPI     -> port 8001  (REST API + SSE)
#   MCP server  -> port 8000  (FastMCP HTTP)
#
# Build:
#   docker build -t sustainagent .
#
# Run (both services via supervisor):
#   docker run -p 8000:8000 -p 8001:8001 \
#     -v $(pwd)/data_storage:/app/data_storage \
#     -e AWS_REGION=us-east-1 \
#     -e AWS_ACCESS_KEY_ID=... \
#     -e AWS_SECRET_ACCESS_KEY=... \
#     sustainagent
#
# Or run a single service:
#   docker run -p 8001:8001 sustainagent uvicorn backend.main:app --host 0.0.0.0 --port 8001
#   docker run -p 8000:8000 sustainagent python -m sustainagent.mcp.server
# ============================================================

# -- Stage 1: frontend build
FROM node:20-slim AS frontend-builder

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# -- Stage 2: Python dependency builder
FROM python:3.12-slim AS py-builder

WORKDIR /build
RUN pip install --upgrade pip setuptools wheel
COPY requirements.txt ./requirements.txt
COPY pyproject.toml ./
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

# -- Stage 3: runtime image
FROM python:3.12-slim AS runtime

WORKDIR /app

# supervisor to run multiple services in one container
RUN apt-get update && apt-get install -y --no-install-recommends \
        supervisor \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages
COPY --from=py-builder /install /usr/local

# Copy application source
COPY sustainagent/    ./sustainagent/
COPY backend/         ./backend/

# Copy built frontend static files
COPY --from=frontend-builder /build/dist ./frontend/dist

# data_storage is mounted as a volume at runtime
RUN mkdir -p /app/data_storage

# Supervisor config
RUN mkdir -p /etc/supervisor/conf.d
COPY docker/supervisord.conf /etc/supervisor/conf.d/sustainagent.conf

EXPOSE 8000 8001

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8000 \
    BEDROCK_REGION=us-east-1

CMD ["supervisord", "-n", "-c", "/etc/supervisor/conf.d/sustainagent.conf"]

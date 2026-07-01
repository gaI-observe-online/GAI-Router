# P1 Router — Dockerfile
# Multi-stage build: builder → tester → security → runtime

# ============================================================
# STAGE 1: Builder — compile dependencies and install packages
# ============================================================
FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir build && \
    pip install --no-cache-dir -e .[dev]

# Copy source code
COPY src/ ./src/

# Build wheel
RUN python -m build --wheel

# ============================================================
# STAGE 2: Tester — run tests and generate coverage
# ============================================================
FROM builder AS tester

WORKDIR /app

COPY tests/ ./tests/
COPY pytest.ini . || true

RUN pip install --no-cache-dir pytest pytest-asyncio pytest-cov httpx

# Run tests with coverage
RUN python -m pytest tests/ --cov=p1_router --cov-report=xml --cov-report=html -v || \
    (echo "Tests failed — check test output" && exit 1)

# ============================================================
# STAGE 3: Security — scan for vulnerabilities
# ============================================================
FROM builder AS security

WORKDIR /app

# Install security tools
RUN pip install --no-cache-dir bandit semgrep safety

# Run SAST scans
RUN bandit -r src/ -f json -o bandit-report.json || true
RUN semgrep --config=auto src/ --json --output=semgrep-report.json || true
RUN safety check --json --output safety-report.json || true

# ============================================================
# STAGE 4: Runtime — distroless, minimal attack surface
# ============================================================
FROM gcr.io/distroless/python3-debian12 AS runtime

LABEL maintainer="GAI-OBSERVE <ops@gai-observe.online>"
LABEL org.opencontainers.image.title="P1 Router"
LABEL org.opencontainers.image.description="Intent classification and persona selection service"
LABEL org.opencontainers.image.version="1.0.0"
LABEL org.opencontainers.image.source="https://github.com/gaI-observe-online/GAI-Router"

WORKDIR /app

# Copy only the built wheel and install
COPY --from=builder /app/dist/*.whl /tmp/
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin/uvicorn /usr/local/bin/uvicorn

# Copy application source
COPY --from=builder /app/src/ ./src/

# Non-root user
USER 1000:1000

# Read-only root filesystem
# (enforced by Kubernetes securityContext)

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"] || exit 1

# Run with uvicorn
ENTRYPOINT ["python", "-m", "uvicorn"]
CMD ["p1_router.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

# P1 Router — GAI-OBSERVE Intent Classification Service

**Persona:** P1 Router  
**Tier:** Platform Enabler  
**Role:** Intent classification, confidence scoring, and persona selection  
**Version:** 1.0.0  
**License:** MIT

---

## Overview

The P1 Router is the **entry point for all requests** to the GAI-OBSERVE fleet. It receives natural language requests from users, classifies the intent, scores confidence, and routes to the optimal persona for handling.

### Key Capabilities

- **Intent Classification**: Naive Bayes + keyword + ensemble classifiers
- **Confidence Scoring**: Calibrated probability estimates (0.0-1.0)
- **Persona Selection**: Routes to one of 19 personas based on expertise matching
- **Fallback Handling**: Routes to G1 Arbiter when confidence is below threshold
- **Batch Routing**: Efficiently classifies multiple requests in a single call
- **Persona Catalog**: Exposes all available personas with capabilities
- **Health & Metrics**: Kubernetes-ready probes and Prometheus metrics

---

## Quick Start

### Local Development (Docker Compose)

```bash
# Clone the repository
git clone https://github.com/gaI-observe-online/GAI-Router.git
cd GAI-Router

# Start the full stack (Router + Redis + PostgreSQL + TimescaleDB + Prometheus + Grafana)
docker compose up -d

# Check health
curl http://localhost:8000/health

# Route a request
curl -X POST http://localhost:8000/api/v1/route \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "req-001",
    "user_request": "scan for vulnerabilities in our API",
    "context": {}
  }'

# Expected response:
# {
#   "request_id": "req-001",
#   "target_persona": "d2",
#   "confidence": 0.92,
#   "fallback_used": false,
#   "rationale": "Keyword match + NB ensemble: top score 0.92 for d2",
#   "suggested_personas": ["g1"],
#   "estimated_latency_ms": 2000
# }
```

### Local Development (Python)

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"

# Run tests
pytest tests/ --cov=p1_router -v

# Run server (development)
uvicorn p1_router.main:app --reload --host 0.0.0.0 --port 8000
```

---

## API Endpoints

| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/health` | GET | Liveness probe | No |
| `/ready` | GET | Readiness probe | No |
| `/health/deep` | GET | Deep health check | No |
| `/metrics` | GET | Prometheus metrics | No |
| `/api/v1/route` | POST | Classify and route single request | `route` scope |
| `/api/v1/route/batch` | POST | Batch classify and route | `route` scope |
| `/api/v1/personas` | GET | List all personas | `read` scope |
| `/api/v1/stats` | GET | Routing statistics | `read` scope |

### OpenAPI Spec

Access the interactive API documentation at:
- **Swagger UI**: `http://localhost:8000/docs` (development only)
- **ReDoc**: `http://localhost:8000/redoc` (development only)

---

## Configuration

All configuration is via environment variables or `.env` file:

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `p1-router` | Service name |
| `APP_VERSION` | `1.0.0` | Service version |
| `PERSONA_ID` | `p1` | Fleet persona identifier |
| `ENVIRONMENT` | `development` | Runtime environment |
| `HOST` | `0.0.0.0` | Server bind host |
| `PORT` | `8000` | Server port |
| `WORKERS` | `1` | Uvicorn worker processes |
| `CLASSIFIER_MODEL` | `naive_bayes` | Classifier: `naive_bayes`, `keyword`, `ensemble` |
| `CONFIDENCE_THRESHOLD` | `0.75` | Minimum confidence for routing |
| `FALLBACK_PERSONA` | `g1` | Default persona when confidence < threshold |
| `REQUIRE_AUTH` | `false` | Enforce JWT authentication |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `POSTGRES_URL` | `postgresql://...` | PostgreSQL connection |
| `TIMESCALE_URL` | `postgresql://...` | TimescaleDB connection |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_FORMAT` | `json` | Log format: `json` or `console` |
| `METRICS_PORT` | `9090` | Prometheus metrics port |
| `TRACING_ENABLED` | `false` | Enable Jaeger tracing |
| `JAEGER_ENDPOINT` | `` | Jaeger collector endpoint |
| `SLO_LATENCY_MS` | `100` | P99 latency target |
| `SLO_AVAILABILITY` | `99.99` | Availability target |

---

## Architecture

```
User Request
    ↓
P1 Router (FastAPI)
    ├── Intent Classifier
    │   ├── Exact Pattern Match
    │   ├── Keyword Scoring
    │   ├── Naive Bayes (TF-IDF)
    │   └── Ensemble (weighted)
    ├── Confidence Scoring
    ├── Threshold Check
    └── Route to Target Persona
        ├── D2 (Security)
        ├── D9 (Code)
        ├── G1 (Compliance)
        ├── ... (16 more)
        └── Fallback: G1 (Arbiter)
```

---

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=p1_router --cov-report=html

# Run specific test class
pytest tests/test_router.py::TestRoutingEndpoints -v

# Run security tests
pytest tests/test_router.py::TestCircuitBreaker -v
```

---

## Deployment

### Kubernetes (Helm)

```bash
# Install Helm chart
helm install p1-router ./helm/p1-router \
  --namespace gai-observe \
  --set image.tag=1.0.0 \
  --set replicaCount=2
```

### Docker

```bash
# Build multi-stage image
docker build -t p1-router:1.0.0 .

# Run
docker run -p 8000:8000 p1-router:1.0.0
```

---

## Monitoring

### Prometheus Metrics

- `p1_router_request_latency_seconds` — Request latency by path/method
- `p1_router_routing_latency_seconds` — Routing latency by classifier/result
- `p1_router_routing_decisions_total` — Routing decisions by target persona
- `p1_router_confidence_scores` — Confidence score distribution
- `p1_router_fallback_activations_total` — Fallback activations by reason
- `p1_router_active_connections` — Active connections gauge
- `p1_router_health_status` — Health check status

### Grafana Dashboard

Import `./monitoring/grafana/dashboards/p1-router.json` for pre-built dashboards.

### Health Checks

- `/health` — Liveness (always 200 if process running)
- `/ready` — Readiness (200 only if all dependencies healthy)
- `/health/deep` — Deep diagnostic (includes latency benchmarks)

---

## Security

- **JWT RS256** authentication (optional in development)
- **RBAC** with OAuth2 scopes (`route`, `read`, `write`, `admin`)
- **Circuit Breaker** for downstream resilience
- **Rate Limiting** (1000 req/min per default)
- **Input Validation** (Pydantic v2, max request size 1MB)
- **Non-root** container user (UID 1000)
- **Distroless** runtime image (no shell, minimal attack surface)
- **SAST** (Bandit, Semgrep) in CI pipeline
- **Container Scan** (Trivy) in CI pipeline
- **SBOM** generation (Syft) on every build
- **Image Signing** (Cosign + Sigstore) on every push

---

## Contributing

See [CONTRIBUTING.md](../../CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](../../CODE_OF_CONDUCT.md).

### Development Setup

```bash
# Install pre-commit hooks
pre-commit install

# Run linting
black src/ tests/
ruff check src/ tests/
mypy src/

# Run tests
pytest tests/ --cov=p1_router
```

---

## License

MIT License — see [LICENSE](../../LICENSE) for details.

---

## Contact

- **Issues**: [GitHub Issues](https://github.com/gaI-observe-online/GAI-Router/issues)
- **Fleet**: [GAI-OBSERVE](https://github.com/gaI-observe-online/gai-observe-fleet)
- **Docs**: [GAI-DESIGN-SYSTEM](https://github.com/GAI-Engineering/GAI-DESIGN-SYSTEM)

---

**GAI-OBSERVE Fleet** — Intent classified. Persona selected. Request routed. ✅

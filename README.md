# Sentinel-AI

Autonomous cloud security remediation platform for GCP-centric workloads.  
Sentinel-AI observes security signals, reasons over risk context with an LLM + RAG pipeline, proposes and validates fixes, and opens/merges pull requests with traceable audit context.

## Architecture Loop

```mermaid
flowchart TD
    A[Observation: GCP Logs / Security Events] --> B[Reasoning: LangChain Agent + Gemini + Chroma RAG]
    B --> C[Remediation: Propose Patch]
    C --> D[Validation Simulator: Verify Fix]
    D --> E{Verification Success?}
    E -- No --> F[Record Failure + Thought Trace]
    E -- Yes --> G[Create Remediation PR]
    G --> H[Human Approval Endpoint]
    H --> I[Merge PR]
    I --> J[Persist History + Dashboard Update]
    F --> J
```

## Security Standards

Sentinel-AI enforces security-first remediation patterns that align with enterprise practices:

- **RSA / Signatures**: prefer hardened signing/verification patterns (including RSA-PSS where policy requires it), and avoid weak/default crypto.
- **JWT Controls**: explicit token expiration (`exp`), issuer/audience validation, and key-based verification (RS256 flow in `core/security`).
- **OWASP Top 10**: standards and remediation context are ingested into ChromaDB for RAG-assisted security reasoning.

## Monorepo Layout

- `app/`, `agents/`, `core/`, `knowledge_base/`: FastAPI + AI orchestration backend
- `dashboard/`: Next.js 14 + Tailwind enterprise dashboard
- `docker-compose.yml`: local full-stack startup

## Quick Start (Docker Compose)

### 1) Prerequisites

- Docker + Docker Compose
- Set required secrets as environment variables:
  - `GEMINI_API_KEY`
  - `GITHUB_TOKEN`
  - `JWT_PRIVATE_KEY_PEM`
  - `JWT_PUBLIC_KEY_PEM`
  - Persistence defaults to PostgreSQL in `docker-compose.yml`.

### 2) Build and run

```bash
docker compose up --build
```

This starts:
- `postgres` on `localhost:5433`
- API on `localhost:8080` (configured with `HISTORY_REPOSITORY_BACKEND=postgres`)
- Dashboard on `localhost:3000`

### 3) Open services

- API: [http://localhost:8080](http://localhost:8080)
- Dashboard: [http://localhost:3000](http://localhost:3000)

## Key Endpoints

- `POST /v1/remediation/security-gaps` - run autonomous remediation workflow
- `GET /v1/remediation/remediations` - remediation history feed
- `POST /v1/remediation/approve` - approve and merge PR by `trace_id`
- `GET /healthz` - basic process health
- `GET /healthz/deps` - dependency readiness (repository/database)

### Readiness Response Example

```json
{
  "status": "ok",
  "dependencies": {
    "history_repository": {
      "healthy": true,
      "detail": "postgres repository ready"
    }
  }
}
```

`/healthz/deps` returns HTTP `200` when all dependencies are healthy and HTTP `503` when any dependency is degraded. This behavior is suitable for Kubernetes/GKE readiness probes.

## Observability

- Structured JSON logs compatible with GCP Cloud Logging.
- Request-scoped `trace_id` / `correlation_id` propagated through remediation stages.
- `thought_trace` persisted and rendered in dashboard timeline.


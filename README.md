# 🏆 Reward Decision Service

A **high-performance, low-latency** microservice that returns deterministic reward outcomes for financial transactions. Built with **FastAPI**, **async Redis**, and a **config-driven policy engine**.

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green?logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7+-red?logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-blue?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-pytest-yellow?logo=pytest&logoColor=white)

---

## 📑 Table of Contents

- [Architecture](#-architecture)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
- [API Reference](#-api-reference)
- [Configuration](#-configuration)
- [Idempotency](#-idempotency)
- [Reward Logic](#-reward-logic)
- [Caching Strategy](#-caching-strategy)
- [Testing](#-testing)
- [Load Testing](#-load-testing)
- [Performance](#-performance)
- [Design Decisions & Assumptions](#-design-decisions--assumptions)

---

## 🏗 Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                      Client / Load Tester                    │
└──────────────────────┬───────────────────────────────────────┘
                       │  POST /api/v1/reward/decide
                       ▼
┌──────────────────────────────────────────────────────────────┐
│                   FastAPI + Uvicorn Workers                   │
│  ┌────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │  Pydantic   │  │   Router     │  │  Lifespan Manager    │ │
│  │  Validation │  │   (v1)       │  │  (Redis connect/     │ │
│  │             │  │              │  │   disconnect)        │ │
│  └──────┬─────┘  └──────┬───────┘  └──────────────────────┘ │
│         │               │                                    │
│         ▼               ▼                                    │
│  ┌──────────────────────────────────────────────────────┐    │
│  │               Reward Decision Service                │    │
│  │  ┌────────────┐ ┌──────────┐ ┌────────────────────┐ │    │
│  │  │ Idempotency│ │ Policy   │ │ CAC Cap Enforcer   │ │    │
│  │  │ Guard      │ │ Engine   │ │                    │ │    │
│  │  └─────┬──────┘ └────┬─────┘ └─────────┬──────────┘ │    │
│  │        │              │                 │            │    │
│  └────────┼──────────────┼─────────────────┼────────────┘    │
│           │              │                 │                  │
│           ▼              ▼                 ▼                  │
│  ┌──────────────────────────────────────────────────────┐    │
│  │              Cache Layer (Async)                      │    │
│  │         Redis (primary) │ In-Memory (fallback)        │    │
│  └──────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────┘
```

**Key design principles:**

- **Async everywhere** – All I/O operations (Redis, cache, persona lookup) are fully async using `asyncio`.
- **Cache-first** – Idempotency checks, persona lookups, and CAC tracking hit cache before any computation.
- **Config-driven** – All policy rules, thresholds, and feature flags are loaded from a YAML config file.
- **Deterministic** – Same inputs always produce the same reward decision (seeded UUID generation from idempotency key).
- **Horizontally scalable** – Stateless workers behind Uvicorn; all state lives in Redis.

---

## 📁 Project Structure

```
reward-decision-service/
├── docker-compose.yml          # Docker Compose orchestration
├── Dockerfile                  # Multi-stage production Dockerfile
├── requirements.txt            # Pinned Python dependencies
├── .gitignore                  # Comprehensive gitignore
├── README.md                   # This file
│
├── src/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app entry point + lifespan
│   │
│   ├── core/
│   │   ├── config.py           # Settings & policy config loader
│   │   ├── policy.yaml         # Reward policy configuration
│   │   └── persona.json        # Mocked persona data
│   │
│   ├── schema/
│   │   ├── __init__.py
│   │   └── models.py           # Pydantic request/response schemas
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       └── reward.py       # POST /api/v1/reward/decide
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   └── reward_service.py   # Core reward decision logic
│   │
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── policy_engine.py    # Policy evaluation engine
│   │   ├── persona_service.py  # Persona lookup (mocked)
│   │   └── cac_service.py      # Daily CAC cap tracking
│   │
│   └── cache/
│       ├── __init__.py
│       ├── base.py             # Abstract cache interface
│       ├── redis_cache.py      # Async Redis implementation
│       └── memory_cache.py     # In-memory fallback implementation
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py             # Shared fixtures
│   ├── test_reward_service.py  # Reward logic unit tests
│   ├── test_idempotency.py     # Idempotency behavior tests
│   └── test_cac_cap.py         # CAC cap enforcement tests
│
└── loadtests/
    └── locustfile.py           # Locust-based load test
```

---

## 🚀 Getting Started

### Prerequisites

- **Docker** & **Docker Compose** (recommended)
- Or: Python 3.11+, Redis 7+ (for local dev)

### Run with Docker Compose (Recommended)

```bash
# Clone the repository
git clone https://github.com/ziyadperumpalli/reward-decision-service.git
cd reward-decision-service

# Start the service (app + Redis)
docker compose up --build

# The API is now available at http://localhost:8000
# API docs at http://localhost:8000/docs
```

The Docker Compose setup includes:
- **`app`** – FastAPI service with multiple Uvicorn workers
- **`redis`** – Redis 7 Alpine for caching and idempotency storage

### Run Locally (Without Docker)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# (Optional) Start Redis
redis-server

# Run with multiple workers for performance
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4

# Or run in development mode
uvicorn src.main:app --reload
```

### Environment Variables

| Variable | Default | Description |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `REDIS_ENABLED` | `true` | Set `false` to use in-memory cache |
| `WORKERS` | `4` | Number of Uvicorn worker processes |
| `LOG_LEVEL` | `info` | Logging level |
| `POLICY_CONFIG_PATH` | `src/core/policy.yaml` | Path to policy config file |
| `PERSONA_DATA_PATH` | `src/core/persona.json` | Path to persona mock data |

---

## 📡 API Reference

### `POST /api/v1/reward/decide`

Evaluate a transaction and return a deterministic reward decision.

#### Request Body

```json
{
  "txn_id": "txn_abc123",
  "user_id": "user_001",
  "merchant_id": "merchant_42",
  "amount": 1500.00,
  "txn_type": "PURCHASE",
  "ts": "2026-03-09T14:30:00Z"
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `txn_id` | `string` | ✅ | Unique transaction identifier |
| `user_id` | `string` | ✅ | User identifier |
| `merchant_id` | `string` | ✅ | Merchant identifier |
| `amount` | `number` | ✅ | Transaction amount (positive) |
| `txn_type` | `string` | ✅ | Transaction type (e.g., `PURCHASE`, `REFUND`) |
| `ts` | `datetime` | ✅ | Transaction timestamp (ISO 8601) |

#### Response Body

```json
{
  "decision_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "policy_version": "1.0.0",
  "reward_type": "XP",
  "reward_value": 150,
  "xp": 150,
  "reason_codes": ["XP_REWARD", "PERSONA_MULTIPLIER_APPLIED"],
  "meta": {
    "persona": "RETURNING",
    "persona_multiplier": 1.5,
    "cac_remaining": 350.0,
    "policy_evaluated_at": "2026-03-09T14:30:01Z"
  }
}
```

| Field | Type | Description |
|---|---|---|
| `decision_id` | `UUID` | Deterministic UUID derived from idempotency key |
| `policy_version` | `string` | Version of the policy config used |
| `reward_type` | `string` | One of: `XP`, `CHECKOUT`, `GOLD` |
| `reward_value` | `integer` | Monetary reward value (0 if XP-only) |
| `xp` | `integer` | XP points earned |
| `reason_codes` | `list[str]` | Machine-readable explanation codes |
| `meta` | `object` | Additional context and debug info |

#### HTTP Status Codes

| Code | Meaning |
|---|---|
| `200` | Success (includes idempotent replays) |
| `422` | Validation error (Pydantic) |
| `500` | Internal server error |

### `GET /health`

Health check endpoint.

```json
{
  "status": "healthy",
  "redis": "connected",
  "policy_version": "1.0.0"
}
```

---

## ⚙ Configuration

All policy rules are defined in `src/core/policy.yaml`:

```yaml
policy_version: "1.0.0"

reward_type_weights:
  XP: 0.5
  CHECKOUT: 0.3
  GOLD: 0.2

xp:
  xp_per_rupee: 0.1
  max_xp_per_txn: 500

persona_multipliers:
  NEW: 2.0
  RETURNING: 1.5
  POWER: 1.0

daily_cac_cap:
  NEW: 500
  RETURNING: 300
  POWER: 200

feature_flags:
  prefer_xp_mode: false
  cooldown_on_last_reward: true
  cooldown_seconds: 60

idempotency:
  ttl_seconds: 86400  # 24 hours
```

**To update rules:** Edit the YAML file and restart the service. No code changes needed.

---

## 🔁 Idempotency

**Key:** `idem:{txn_id}:{user_id}:{merchant_id}`

| Behavior | Detail |
|---|---|
| First request | Compute reward, cache result, return response |
| Repeated request | Return cached response immediately |
| TTL | Configurable (default 24h) via `src/core/policy.yaml` |
| Deterministic UUID | `decision_id` is derived from the idempotency key using `uuid5`, so it's always identical for the same input |

---

## 🧮 Reward Logic

### XP Calculation

```
xp = min(amount × xp_per_rupee × persona_multiplier, max_xp_per_txn)
```

### Reward Type Selection

1. Weighted random selection from `reward_type_weights` (deterministic via seeded RNG from idempotency key)
2. If `prefer_xp_mode` feature flag is enabled → always return `XP`
3. If cooldown active (last reward within `cooldown_seconds`) → fallback to `XP`
4. If daily CAC cap exceeded → block monetary rewards, return `XP` instead

### CAC Cap Enforcement

- Tracked per user per day: `cac:{user_id}:{YYYY-MM-DD}`
- When a monetary reward (`CHECKOUT` or `GOLD`) would exceed the daily cap:
  - Reward type is switched to `XP`
  - `reason_codes` includes `CAC_CAP_EXCEEDED`

---

## 🗄 Caching Strategy

| Cache Key Pattern | Purpose | TTL |
|---|---|---|
| `idem:{txn_id}:{user_id}:{merchant_id}` | Idempotent response storage | 24h (configurable) |
| `persona:{user_id}` | Persona lookup cache | 1h |
| `last_reward:{user_id}` | Cooldown tracking | Cooldown duration |
| `cac:{user_id}:{date}` | Daily CAC cap tracking | Until midnight |

**Fallback:** If Redis is unavailable at startup, the service automatically falls back to an async-compatible in-memory cache (TTL-based `dict`). A warning is logged, and the health endpoint reflects the fallback state.

---

## 🧪 Testing

### Run Unit Tests

```bash
# With Docker
docker compose exec app pytest tests/ -v

# Locally
pytest tests/ -v --tb=short
```

### Test Coverage

```bash
pytest tests/ --cov=src --cov-report=term-missing
```

### Test Suites

| File | What It Tests |
|---|---|
| `test_reward_service.py` | XP calculation, reward type selection, persona multipliers |
| `test_idempotency.py` | Duplicate request handling, TTL expiry, cache hit/miss |
| `test_cac_cap.py` | Daily cap enforcement, cap exceeded fallback to XP |

---

## 🔥 Load Testing

### Run with Locust

```bash
# With Docker (start app first)
docker compose up -d

# Install Locust (if not in Docker)
pip install locust

# Run load test
locust -f loadtests/locustfile.py --host=http://localhost:8000 \
       --users 100 --spawn-rate 20 --run-time 60s --headless

# To run through the terminal 
locust -f loadtests/locustfile.py --host=http://localhost:8000 \
  --users 100 --spawn-rate 20 --run-time 60s --headless
```


### Performance Targets

| Metric | Target | Notes |
|---|---|---|
| Throughput | ~300+ req/sec | With 4 Uvicorn workers |
| p95 Latency | < 50ms | Cache-hit path |
| p99 Latency | < 100ms | Including cache-miss |

### If Targets Are Not Met

Documented bottlenecks and potential improvements:

1. **Bottleneck: Redis round-trips** → Mitigation: Pipeline multiple cache operations into a single round-trip.
2. **Bottleneck: JSON serialization** → Mitigation: Use `orjson` for 3-5x faster serialization.
3. **Bottleneck: Single-process** → Mitigation: Increase Uvicorn workers or deploy behind a load balancer.
4. **Bottleneck: GIL contention** → Mitigation: Use `uvloop` as the event loop policy for ~20-30% throughput improvement.

---

### Assumptions

1. **Persona data is mocked** – In production, this would be an external service or database lookup.
2. **No persistent storage** – All state is in Redis/memory. Restart clears in-memory state.
3. **Single-node deployment** – The Docker Compose setup is for local/dev. Production would use Kubernetes or similar.
4. **Reward values** – For `CHECKOUT` and `GOLD` types, reward values are calculated as a percentage of the transaction amount (configurable in policy).
5. **Timezone** – All timestamps are processed in UTC.
6. **CAC cap resets at midnight UTC** – Daily cap tracking uses UTC date boundaries.
7. **No authentication** – The service trusts incoming requests. Auth would be handled by an API gateway in production.

---

*Built with ❤️ and FastAPI*

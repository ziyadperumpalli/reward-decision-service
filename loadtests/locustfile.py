"""Locust load test for the Reward Decision Service.

Usage:
    locust -f loadtests/locustfile.py --host=http://localhost:8000 \
           --users 100 --spawn-rate 20 --run-time 60s --headless

Target: ~300 req/sec with 4 Uvicorn workers.
"""

import random
import string
from datetime import datetime, timezone

from locust import HttpUser, task, between


def _random_id(prefix: str, length: int = 6) -> str:
    """Generate a random ID with a given prefix."""
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=length))
    return f"{prefix}_{suffix}"


class RewardDecisionUser(HttpUser):
    """Simulates users calling the reward decision endpoint."""

    wait_time = between(0.01, 0.05)  # Minimal wait for max throughput

    @task(10)
    def decide_reward_unique(self):
        """Send a unique transaction (cache miss path)."""
        payload = {
            "txn_id": _random_id("txn"),
            "user_id": random.choice([f"user_{i:03d}" for i in range(1, 11)]),
            "merchant_id": random.choice([f"merchant_{i:02d}" for i in range(1, 6)]),
            "amount": round(random.uniform(100.0, 10000.0), 2),
            "txn_type": random.choice(["PURCHASE", "PAYMENT"]),
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        self.client.post("/api/v1/reward/decide", json=payload)

    @task(5)
    def decide_reward_repeated(self):
        """Send a repeated transaction (cache hit / idempotency path)."""
        payload = {
            "txn_id": "txn_load_repeat",
            "user_id": "user_001",
            "merchant_id": "merchant_01",
            "amount": 1500.0,
            "txn_type": "PURCHASE",
            "ts": "2026-01-01T00:00:00Z",
        }
        self.client.post("/api/v1/reward/decide", json=payload)

    @task(1)
    def health_check(self):
        """Hit the health endpoint."""
        self.client.get("/health")

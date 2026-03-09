"""Pydantic models for request/response validation."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class RewardRequest(BaseModel):
    """Input schema for the reward decision endpoint.

    Attributes:
        txn_id: Unique transaction identifier.
        user_id: User identifier.
        merchant_id: Merchant identifier.
        amount: Transaction amount in rupees (must be positive).
        txn_type: Transaction type (e.g., PURCHASE, REFUND).
        ts: Transaction timestamp in ISO 8601 format.
    """

    txn_id: str = Field(..., min_length=1, description="Unique transaction identifier")
    user_id: str = Field(..., min_length=1, description="User identifier")
    merchant_id: str = Field(..., min_length=1, description="Merchant identifier")
    amount: float = Field(..., gt=0, description="Transaction amount in rupees")
    txn_type: str = Field(..., min_length=1, description="Transaction type")
    ts: datetime = Field(..., description="Transaction timestamp (ISO 8601)")

    @field_validator("txn_type")
    @classmethod
    def normalize_txn_type(cls, v: str) -> str:
        """Normalize transaction type to uppercase."""
        return v.strip().upper()

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "txn_id": "txn_abc123",
                    "user_id": "user_001",
                    "merchant_id": "merchant_42",
                    "amount": 1500.00,
                    "txn_type": "PURCHASE",
                    "ts": "2026-03-09T14:30:00Z",
                }
            ]
        }
    }


class RewardResponse(BaseModel):
    """Output schema for the reward decision endpoint.

    Attributes:
        decision_id: Deterministic UUID derived from idempotency key.
        policy_version: Version of the policy configuration used.
        reward_type: Reward type – XP, CHECKOUT, or GOLD.
        reward_value: Monetary reward value (0 for XP-only).
        xp: XP points earned.
        reason_codes: Machine-readable explanation codes.
        meta: Additional context and debug info.
    """

    decision_id: UUID = Field(..., description="Deterministic UUID derived from idempotency key")
    policy_version: str = Field(..., description="Policy version used")
    reward_type: str = Field(..., description="Reward type: XP, CHECKOUT, or GOLD")
    reward_value: int = Field(..., ge=0, description="Monetary reward value")
    xp: int = Field(..., ge=0, description="XP points earned")
    reason_codes: list[str] = Field(default_factory=list, description="Reason codes")
    meta: dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    redis: str
    policy_version: str

"""Reward decision API router (v1)."""

from fastapi import APIRouter, Request

from src.schema.models import RewardRequest, RewardResponse

router = APIRouter(prefix="/reward", tags=["Reward"])


@router.post(
    "/decide",
    response_model=RewardResponse,
    summary="Evaluate a transaction and return a deterministic reward decision",
    description=(
        "Accepts transaction details and returns a reward decision based on "
        "the active policy configuration. Requests are idempotent: the same "
        "`txn_id + user_id + merchant_id` always produces an identical response."
    ),
)
async def decide_reward(payload: RewardRequest, request: Request) -> RewardResponse:
    """Evaluate a transaction and return the reward decision.

    Args:
        payload: Validated reward request body.
        request: FastAPI request (used to access app state).

    Returns:
        Reward decision response.
    """
    service = request.app.state.reward_service
    return await service.decide(payload)

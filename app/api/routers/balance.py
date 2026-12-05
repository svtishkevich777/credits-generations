from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api import dependencies as deps
from app.api.schemas import BalanceResponse, OperationResponse, TopUpRequest, TopUpResponse
from app.application.use_cases import GetBalance, TopUp
from app.domain.entities import USER_ID_PATTERN

router = APIRouter(tags=["Balance"])


@router.post(
    "/topup",
    response_model=TopUpResponse,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "Повтор payment_id, не зачислено"}, 409: {}},
)
async def topup(
    body: TopUpRequest,
    response: Response,
    top_up: Annotated[TopUp, Depends(deps.get_top_up)],
) -> TopUpResponse:
    result = await top_up(body.user_id, body.payment_id, body.amount)
    if not result.credited:
        response.status_code = status.HTTP_200_OK
    return TopUpResponse(**body.model_dump(), credited=result.credited, balance=result.balance)


@router.get("/balance", response_model=BalanceResponse)
async def get_balance(
    get: Annotated[GetBalance, Depends(deps.get_get_balance)],
    user_id: Annotated[str, Query(min_length=1, max_length=64, pattern=USER_ID_PATTERN)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> BalanceResponse:
    view = await get(user_id, limit)
    return BalanceResponse(
        user_id=view.user_id,
        balance=view.balance,
        operations=[OperationResponse.model_validate(op) for op in view.operations],
    )

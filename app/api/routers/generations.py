from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.api import dependencies as deps
from app.api.schemas import (
    CompleteGenerationRequest,
    CompleteGenerationResponse,
    CreateGenerationRequest,
    GenerationCreatedResponse,
    GenerationResponse,
)
from app.application.use_cases import (
    CompleteGeneration,
    CreateGeneration,
    GetGeneration,
    ListGenerations,
)
from app.domain.entities import USER_ID_PATTERN, GenerationStatus

router = APIRouter(prefix="/generations", tags=["Generations"])

BIGINT_MAX = 2**63 - 1
# id генерации — BIGINT в БД: вне диапазона 1..2^63-1 сразу 422, а не ошибка драйвера (500).
GenerationId = Annotated[int, Path(ge=1, le=BIGINT_MAX)]


@router.post(
    "",
    response_model=GenerationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    responses={402: {"description": "Not enough credits"}},
)
async def create_generation(
    body: CreateGenerationRequest,
    create: Annotated[CreateGeneration, Depends(deps.get_create_generation)],
) -> GenerationCreatedResponse:
    result = await create(body.user_id)
    return GenerationCreatedResponse(**result.generation.model_dump(), balance=result.balance)


@router.get("", response_model=list[GenerationResponse])
async def list_generations(
    list_: Annotated[ListGenerations, Depends(deps.get_list_generations)],
    user_id: Annotated[
        str | None, Query(min_length=1, max_length=64, pattern=USER_ID_PATTERN)
    ] = None,
    status_: Annotated[GenerationStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[GenerationResponse]:
    """Список задач, новые сверху. Фильтры: user_id, status (pending, done, failed)."""
    items = await list_(user_id=user_id, status=status_, limit=limit, offset=offset)
    return [GenerationResponse.model_validate(g) for g in items]


@router.get("/{generation_id}", response_model=GenerationResponse)
async def get_generation(
    generation_id: GenerationId,
    get: Annotated[GetGeneration, Depends(deps.get_get_generation)],
) -> GenerationResponse:
    return GenerationResponse.model_validate(await get(generation_id))


@router.post(
    "/{generation_id}/complete",
    response_model=CompleteGenerationResponse,
    responses={404: {"description": "Not found"}, 409: {"description": "Finished differently"}},
)
async def complete_generation(
    generation_id: GenerationId,
    body: CompleteGenerationRequest,
    complete: Annotated[CompleteGeneration, Depends(deps.get_complete_generation)],
) -> CompleteGenerationResponse:
    result = await complete(generation_id, body.ok)
    return CompleteGenerationResponse(
        **result.generation.model_dump(),
        changed=result.changed,
        refunded=result.refunded,
        balance=result.balance,
    )

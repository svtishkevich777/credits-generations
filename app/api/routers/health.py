import asyncio
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text

router = APIRouter(tags=["Health"])

DB_CHECK_TIMEOUT = 2.0  # секунды: /health не должен зависать, если БД не отвечает


class HealthResponse(BaseModel):
    status: Literal["ok", "error"]
    checks: dict[str, str]


async def _check_database(request: Request) -> str:
    try:
        async with asyncio.timeout(DB_CHECK_TIMEOUT):
            async with request.app.state.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
    except TimeoutError:
        return "error: timeout"
    except Exception as exc:
        # Только тип исключения: в тексте драйвера могут быть адрес и пользователь БД.
        return f"error: {type(exc).__name__}"
    return "ok"


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "Часть проверок не прошла"}},
)
async def health(request: Request, response: Response) -> HealthResponse:
    checks = {
        "app": "ok",  # раз обработчик выполняется, приложение отвечает
        "database": await _check_database(request),
    }
    healthy = all(value == "ok" for value in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="ok" if healthy else "error", checks=checks)

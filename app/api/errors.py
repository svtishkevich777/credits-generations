from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.errors import (
    DomainError,
    GenerationAlreadyFinishedError,
    GenerationNotFoundError,
    InsufficientCreditsError,
    PaymentConflictError,
)

_STATUS_BY_ERROR: dict[type[DomainError], tuple[int, str]] = {
    InsufficientCreditsError: (status.HTTP_402_PAYMENT_REQUIRED, "Not enough credits"),
    GenerationNotFoundError: (status.HTTP_404_NOT_FOUND, "Generation not found"),
    GenerationAlreadyFinishedError: (status.HTTP_409_CONFLICT, ""),
    PaymentConflictError: (status.HTTP_409_CONFLICT, ""),
}


async def domain_error_handler(_: Request, exc: Exception) -> JSONResponse:
    code, default = _STATUS_BY_ERROR.get(type(exc), (status.HTTP_400_BAD_REQUEST, ""))
    return JSONResponse(status_code=code, content={"detail": default or str(exc)})


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, domain_error_handler)

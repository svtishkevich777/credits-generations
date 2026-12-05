from typing import Annotated

from fastapi import Depends, Request

from app.application.use_cases import (
    CompleteGeneration,
    CreateGeneration,
    GetBalance,
    GetGeneration,
    ListGenerations,
    TopUp,
)
from app.infrastructure.db.uow import SqlAlchemyUnitOfWorkFactory


def get_uow_factory(request: Request) -> SqlAlchemyUnitOfWorkFactory:
    return SqlAlchemyUnitOfWorkFactory(request.app.state.session_factory)


UowFactory = Annotated[SqlAlchemyUnitOfWorkFactory, Depends(get_uow_factory)]


def get_top_up(uow: UowFactory) -> TopUp:
    return TopUp(uow)


def get_create_generation(uow: UowFactory, request: Request) -> CreateGeneration:
    return CreateGeneration(uow, cost=request.app.state.settings.generation_cost)


def get_complete_generation(uow: UowFactory) -> CompleteGeneration:
    return CompleteGeneration(uow)


def get_get_generation(uow: UowFactory) -> GetGeneration:
    return GetGeneration(uow)


def get_get_balance(uow: UowFactory) -> GetBalance:
    return GetBalance(uow)


def get_list_generations(uow: UowFactory) -> ListGenerations:
    return ListGenerations(uow)

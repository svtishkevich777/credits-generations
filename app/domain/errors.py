class DomainError(Exception):
    """Базовая ошибка предметной области."""


class InsufficientCreditsError(DomainError):
    pass


class GenerationNotFoundError(DomainError):
    pass


class GenerationAlreadyFinishedError(DomainError):
    def __init__(self, status: str) -> None:
        super().__init__(f"Generation already finished with status '{status}'")
        self.status = status


class PaymentConflictError(DomainError):
    def __init__(self) -> None:
        super().__init__("payment_id already used with a different user_id or amount")

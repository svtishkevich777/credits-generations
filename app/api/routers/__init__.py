from app.api.routers import balance, generations, health

routers = [balance.router, generations.router, health.router]

openapi_tags = [
    {"name": "Balance", "description": "Пополнение баланса и история операций"},
    {"name": "Generations", "description": "Создание генераций, результат от провайдера, списки"},
    {"name": "Health", "description": "Проверка состояния сервиса"},
]

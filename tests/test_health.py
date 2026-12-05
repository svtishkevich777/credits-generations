import httpx
from asgi_lifespan import LifespanManager
from sqlalchemy.engine import make_url

from app.main import create_app


async def test_health_ok(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"app": "ok", "database": "ok"}}


async def test_health_database_unavailable(settings):
    url = make_url(settings.database_url).set(port=1).render_as_string(hide_password=False)
    app = create_app(settings.model_copy(update={"database_url": url}))
    async with LifespanManager(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get("/health")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "error"
    assert body["checks"]["app"] == "ok"
    assert body["checks"]["database"].startswith("error: ")
    assert "credits" not in body["checks"]["database"]  # без адреса и учётных данных

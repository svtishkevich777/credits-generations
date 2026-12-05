"""GET /generations — список задач."""

import pytest


async def _topup(client, user, amount, payment=None):
    r = await client.post(
        "/topup", json={"user_id": user, "payment_id": payment or f"{user}-pay", "amount": amount}
    )
    assert r.status_code == 201


async def _generation(client, user, ok=None):
    r = await client.post("/generations", json={"user_id": user})
    assert r.status_code == 201
    gid = r.json()["id"]
    if ok is not None:
        r = await client.post(f"/generations/{gid}/complete", json={"ok": ok})
        assert r.status_code == 200
    return gid


@pytest.fixture
async def data(client):
    """alice: 3 задачи (pending, done, failed), bob: 1 задача (pending)."""
    await _topup(client, "alice", 100)
    await _topup(client, "bob", 50)
    ids = {
        "a_pending": await _generation(client, "alice"),
        "a_done": await _generation(client, "alice", ok=True),
        "a_failed": await _generation(client, "alice", ok=False),
        "b_pending": await _generation(client, "bob"),
    }
    return ids


async def _ids(client, params=None):
    r = await client.get("/generations", params=params or {})
    assert r.status_code == 200
    return [g["id"] for g in r.json()]


async def test_list_generations_empty(client):
    assert await _ids(client) == []


async def test_list_generations_all_newest_first(client, data):
    assert await _ids(client) == [
        data["b_pending"],
        data["a_failed"],
        data["a_done"],
        data["a_pending"],
    ]


async def test_list_generations_filter_by_user(client, data):
    assert await _ids(client, {"user_id": "bob"}) == [data["b_pending"]]
    assert len(await _ids(client, {"user_id": "alice"})) == 3
    assert await _ids(client, {"user_id": "nobody"}) == []


@pytest.mark.parametrize(
    "status,expected", [("pending", ["b_pending", "a_pending"]), ("done", ["a_done"])]
)
async def test_list_generations_filter_by_status(client, data, status, expected):
    assert await _ids(client, {"status": status}) == [data[k] for k in expected]


async def test_list_generations_filter_by_user_and_status(client, data):
    assert await _ids(client, {"user_id": "alice", "status": "failed"}) == [data["a_failed"]]


async def test_list_generations_pagination(client, data):
    first = await _ids(client, {"limit": 2})
    second = await _ids(client, {"limit": 2, "offset": 2})
    assert first == [data["b_pending"], data["a_failed"]]
    assert second == [data["a_done"], data["a_pending"]]


async def test_list_generations_item_shape(client, data):
    r = await client.get("/generations", params={"status": "failed"})
    item = r.json()[0]
    assert item["user_id"] == "alice" and item["cost"] == 10 and item["completed_at"]


@pytest.mark.parametrize(
    "params",
    [{"status": "unknown"}, {"limit": 0}, {"limit": 1001}, {"offset": -1}, {"user_id": "a b"}],
)
async def test_list_generations_invalid_params_is_422(client, params):
    r = await client.get("/generations", params=params)
    assert r.status_code == 422

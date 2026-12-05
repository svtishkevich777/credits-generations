import asyncio

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

COST = 10


async def topup(client, user="u1", payment="p1", amount=100):
    return await client.post(
        "/topup", json={"user_id": user, "payment_id": payment, "amount": amount}
    )


async def balance(client, user="u1"):
    r = await client.get("/balance", params={"user_id": user})
    assert r.status_code == 200
    return r.json()


# ------------------------------------------------------------------ topup


@pytest.mark.parametrize(
    "amount",
    [
        0,
        -5,
        -0.01,
        "10",  # строка, даже если похожа на число
        "abc",
        True,  # bool
        False,
        None,
        10.555,  # больше двух знаков после запятой
        0.001,
        1_000_000_000.01,  # больше предела
    ],
)
async def test_topup_invalid_amount_is_422(client, amount):
    r = await topup(client, amount=amount)
    assert r.status_code == 422
    assert (await balance(client))["balance"] == 0


@pytest.mark.parametrize("amount", [0.01, 10.5, 99.99, 1_000_000_000])
async def test_topup_valid_amount(client, amount):
    r = await topup(client, amount=amount)
    assert r.status_code == 201
    assert r.json()["amount"] == amount
    assert (await balance(client))["balance"] == amount


async def test_decimal_amounts_are_exact(client):
    # Во float 0.1 + 0.2 = 0.30000000000000004; в NUMERIC/Decimal — ровно 0.3.
    await topup(client, payment="p-1", amount=0.1)
    await topup(client, payment="p-2", amount=0.2)
    assert (await balance(client))["balance"] == 0.3


async def test_fractional_balance_charge(client):
    await topup(client, payment="p-1", amount=9.99)
    r = await client.post("/generations", json={"user_id": "u1"})
    assert r.status_code == 402
    await topup(client, payment="p-2", amount=0.01)
    r = await client.post("/generations", json={"user_id": "u1"})
    assert r.status_code == 201 and r.json()["balance"] == 0


@pytest.mark.parametrize("ok", ["yes", "true", 1, 0, None])
async def test_complete_ok_must_be_boolean(client, ok):
    await topup(client, amount=COST)
    gid = (await client.post("/generations", json={"user_id": "u1"})).json()["id"]
    r = await client.post(f"/generations/{gid}/complete", json={"ok": ok})
    assert r.status_code == 422


async def test_repeated_payment_id_credits_once(client):
    r1 = await topup(client, payment="pay-42", amount=50)
    assert r1.status_code == 201 and r1.json()["credited"] is True

    r2 = await topup(client, payment="pay-42", amount=50)
    assert r2.status_code == 200
    assert r2.json()["credited"] is False
    assert r2.json()["balance"] == 50

    b = await balance(client)
    assert b["balance"] == 50
    assert [op["kind"] for op in b["operations"]] == ["topup"]


async def test_repeated_payment_id_with_other_amount_is_409(client):
    await topup(client, payment="pay-1", amount=50)
    r = await topup(client, payment="pay-1", amount=70)
    assert r.status_code == 409
    assert (await balance(client))["balance"] == 50


async def test_parallel_same_payment_id_credits_once(client):
    rs = await asyncio.gather(*(topup(client, payment="pay-race", amount=30) for _ in range(10)))
    assert sorted(r.status_code for r in rs) == [200] * 9 + [201]
    assert (await balance(client))["balance"] == 30


# ------------------------------------------------------------ generations


async def test_not_enough_credits_is_402(client):
    await topup(client, amount=COST - 1)
    r = await client.post("/generations", json={"user_id": "u1"})
    assert r.status_code == 402
    b = await balance(client)
    assert b["balance"] == COST - 1
    assert [op["kind"] for op in b["operations"]] == ["topup"]


async def test_unknown_user_is_402(client):
    r = await client.post("/generations", json={"user_id": "nobody"})
    assert r.status_code == 402


async def test_generation_charges_and_is_pending(client):
    await topup(client, amount=25)
    r = await client.post("/generations", json={"user_id": "u1"})
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending"
    assert body["balance"] == 15
    b = await balance(client)
    assert b["balance"] == 15
    assert b["operations"][0] == {
        **b["operations"][0],
        "kind": "charge",
        "amount": -COST,
        "generation_id": body["id"],
    }


async def test_parallel_charges_exactly_one_succeeds(client):
    """Баланс на одну генерацию, 20 одновременных запросов — ровно один успех."""
    await topup(client, amount=COST)
    rs = await asyncio.gather(
        *(client.post("/generations", json={"user_id": "u1"}) for _ in range(20))
    )
    codes = sorted(r.status_code for r in rs)
    assert codes == [201] + [402] * 19
    b = await balance(client)
    assert b["balance"] == 0
    assert sum(op["kind"] == "charge" for op in b["operations"]) == 1


async def test_parallel_charges_never_overdraw(client):
    """Баланс на 3 генерации, 25 одновременных запросов — ровно 3 успеха."""
    await topup(client, amount=3 * COST + 5)
    rs = await asyncio.gather(
        *(client.post("/generations", json={"user_id": "u1"}) for _ in range(25))
    )
    assert sum(r.status_code == 201 for r in rs) == 3
    assert sum(r.status_code == 402 for r in rs) == 22
    assert (await balance(client))["balance"] == 5


# --------------------------------------------------------------- complete


async def _new_generation(client, amount=COST):
    await topup(client, payment=f"p-{amount}", amount=amount)
    r = await client.post("/generations", json={"user_id": "u1"})
    assert r.status_code == 201
    return r.json()["id"]


async def test_complete_ok_marks_done(client):
    gid = await _new_generation(client)
    r = await client.post(f"/generations/{gid}/complete", json={"ok": True})
    assert r.status_code == 200
    assert r.json()["status"] == "done" and r.json()["refunded"] == 0
    assert (await balance(client))["balance"] == 0


async def test_failed_generation_refunds(client):
    gid = await _new_generation(client)
    assert (await balance(client))["balance"] == 0
    r = await client.post(f"/generations/{gid}/complete", json={"ok": False})
    assert r.status_code == 200
    assert r.json()["status"] == "failed"
    assert r.json()["refunded"] == COST
    b = await balance(client)
    assert b["balance"] == COST
    assert [op["kind"] for op in b["operations"]] == ["refund", "charge", "topup"]


@pytest.mark.parametrize("ok", [True, False])
async def test_repeated_complete_same_result_is_noop(client, ok):
    gid = await _new_generation(client)
    r1 = await client.post(f"/generations/{gid}/complete", json={"ok": ok})
    r2 = await client.post(f"/generations/{gid}/complete", json={"ok": ok})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["changed"] is True
    assert r2.json()["changed"] is False and r2.json()["refunded"] == 0
    b = await balance(client)
    assert b["balance"] == (COST if not ok else 0)
    assert sum(op["kind"] == "refund" for op in b["operations"]) == (0 if ok else 1)


@pytest.mark.parametrize("first,second", [(True, False), (False, True)])
async def test_complete_with_other_result_is_409(client, first, second):
    gid = await _new_generation(client)
    await client.post(f"/generations/{gid}/complete", json={"ok": first})
    before = await balance(client)
    r = await client.post(f"/generations/{gid}/complete", json={"ok": second})
    assert r.status_code == 409
    assert await balance(client) == before


async def test_complete_unknown_generation_is_404(client):
    r = await client.post("/generations/999999/complete", json={"ok": True})
    assert r.status_code == 404


BIGINT_MAX = 2**63 - 1


@pytest.mark.parametrize("gid", [0, -1, BIGINT_MAX + 1, 99999999999999999999])
async def test_generation_id_out_of_range_is_422(client, gid):
    # Вне диапазона BIGINT — 422 на валидации, а не 500 от драйвера БД.
    assert (await client.get(f"/generations/{gid}")).status_code == 422
    r = await client.post(f"/generations/{gid}/complete", json={"ok": True})
    assert r.status_code == 422


async def test_generation_id_max_bigint_is_404(client):
    # Граница диапазона допустима: такой задачи нет — обычный 404.
    assert (await client.get(f"/generations/{BIGINT_MAX}")).status_code == 404
    r = await client.post(f"/generations/{BIGINT_MAX}/complete", json={"ok": True})
    assert r.status_code == 404


async def test_parallel_failed_completes_refund_once(client):
    gid = await _new_generation(client)
    rs = await asyncio.gather(
        *(client.post(f"/generations/{gid}/complete", json={"ok": False}) for _ in range(15))
    )
    assert all(r.status_code == 200 for r in rs)
    assert sum(r.json()["changed"] for r in rs) == 1
    b = await balance(client)
    assert b["balance"] == COST
    assert sum(op["kind"] == "refund" for op in b["operations"]) == 1


async def test_parallel_conflicting_completes(client):
    gid = await _new_generation(client)
    rs = await asyncio.gather(
        *(client.post(f"/generations/{gid}/complete", json={"ok": i % 2 == 0}) for i in range(10))
    )
    final = (await client.get(f"/generations/{gid}")).json()["status"]
    winners = [r for r in rs if r.status_code == 200]
    losers = [r for r in rs if r.status_code == 409]
    assert len(winners) == 5 and len(losers) == 5
    assert all(r.json()["status"] == final for r in winners)
    assert (await balance(client))["balance"] == (COST if final == "failed" else 0)


async def test_db_rejects_second_refund_directly(engine):
    """Идемпотентность возврата держится на уникальном индексе, а не только на коде."""
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO users (id, balance) VALUES ('u1', 0)"))
        gid = await conn.scalar(
            text("INSERT INTO generations (user_id, cost) VALUES ('u1', 10) RETURNING id")
        )
    q = text(
        "INSERT INTO operations (user_id, kind, amount, generation_id) "
        "VALUES ('u1', 'refund', 10, :g)"
    )
    async with engine.begin() as conn:
        await conn.execute(q, {"g": gid})
    with pytest.raises(IntegrityError, match="uq_operations_generation_id_kind"):
        async with engine.begin() as conn:
            await conn.execute(q, {"g": gid})


async def test_db_rejects_duplicate_payment_id(engine):
    q = text(
        "INSERT INTO operations (user_id, kind, amount, payment_id) "
        "VALUES ('u1', 'topup', 10, 'pay-1')"
    )
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO users (id) VALUES ('u1')"))
        await conn.execute(q)
    with pytest.raises(IntegrityError, match="uq_operations_payment_id"):
        async with engine.begin() as conn:
            await conn.execute(q)


async def test_db_rejects_negative_balance(engine):
    async with engine.begin() as conn:
        await conn.execute(text("INSERT INTO users (id, balance) VALUES ('u1', 5)"))
    with pytest.raises(IntegrityError, match="balance_non_negative"):
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE users SET balance = balance - 10 WHERE id = 'u1'"))

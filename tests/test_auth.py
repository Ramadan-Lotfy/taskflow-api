from tests.conftest import register_and_login


async def test_register_login_me(client):
    headers = await register_and_login(client)
    r = await client.get("/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["email"] == "ramadan@example.com"
    assert "hashed_password" not in r.json()


async def test_duplicate_email_conflict(client):
    await register_and_login(client)
    r = await client.post(
        "/auth/register", json={"email": "RAMADAN@example.com", "password": "anotherpass1"}
    )
    assert r.status_code == 409


async def test_wrong_password_rejected(client):
    await register_and_login(client)
    r = await client.post(
        "/auth/login", data={"username": "ramadan@example.com", "password": "wrong-password"}
    )
    assert r.status_code == 401


async def test_short_password_validation(client):
    r = await client.post("/auth/register", json={"email": "a@b.com", "password": "short"})
    assert r.status_code == 422


async def test_protected_route_requires_token(client):
    assert (await client.get("/tasks")).status_code == 401
    r = await client.get("/tasks", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401

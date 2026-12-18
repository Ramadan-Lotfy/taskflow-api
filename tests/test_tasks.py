from tests.conftest import register_and_login


async def _create(client, headers, **overrides):
    payload = {"title": "Write tests", "priority": 2, **overrides}
    r = await client.post("/tasks", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_and_get_task(client):
    headers = await register_and_login(client)
    task = await _create(client, headers)
    assert task["status"] == "todo"
    r = await client.get(f"/tasks/{task['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["title"] == "Write tests"


async def test_validation_errors(client):
    headers = await register_and_login(client)
    r = await client.post("/tasks", json={"title": "", "priority": 9}, headers=headers)
    assert r.status_code == 422


async def test_list_filter_and_pagination(client):
    headers = await register_and_login(client)
    for i in range(5):
        await _create(client, headers, title=f"task {i}")
    done = await _create(client, headers, title="finished")
    await client.patch(f"/tasks/{done['id']}", json={"status": "done"}, headers=headers)

    r = await client.get("/tasks", params={"limit": 2, "offset": 0}, headers=headers)
    body = r.json()
    assert body["total"] == 6 and len(body["items"]) == 2

    r = await client.get("/tasks", params={"status": "done"}, headers=headers)
    assert r.json()["total"] == 1


async def test_partial_update(client):
    headers = await register_and_login(client)
    task = await _create(client, headers, description="keep me")
    r = await client.patch(f"/tasks/{task['id']}", json={"status": "in_progress"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["status"] == "in_progress"
    assert r.json()["description"] == "keep me"


async def test_delete_task(client):
    headers = await register_and_login(client)
    task = await _create(client, headers)
    assert (await client.delete(f"/tasks/{task['id']}", headers=headers)).status_code == 204
    assert (await client.get(f"/tasks/{task['id']}", headers=headers)).status_code == 404


async def test_users_cannot_access_each_others_tasks(client):
    alice = await register_and_login(client, "alice@example.com")
    bob = await register_and_login(client, "bob@example.com")
    task = await _create(client, alice)
    assert (await client.get(f"/tasks/{task['id']}", headers=bob)).status_code == 404
    assert (await client.patch(f"/tasks/{task['id']}", json={"title": "x"}, headers=bob)).status_code == 404
    assert (await client.delete(f"/tasks/{task['id']}", headers=bob)).status_code == 404
    assert (await client.get("/tasks", headers=bob)).json()["total"] == 0


async def test_cache_populated_and_invalidated(client, fake_cache):
    headers = await register_and_login(client)
    task = await _create(client, headers)
    await client.get(f"/tasks/{task['id']}", headers=headers)
    assert len(fake_cache.store) == 1

    await client.patch(f"/tasks/{task['id']}", json={"title": "new title"}, headers=headers)
    assert len(fake_cache.store) == 0

    r = await client.get(f"/tasks/{task['id']}", headers=headers)
    assert r.json()["title"] == "new title"


async def test_audit_trail_recorded(client):
    headers = await register_and_login(client)
    task = await _create(client, headers)
    await client.patch(f"/tasks/{task['id']}", json={"priority": 5}, headers=headers)
    await client.delete(f"/tasks/{task['id']}", headers=headers)

    r = await client.get("/audit", headers=headers)
    assert r.status_code == 200
    assert [e["action"] for e in r.json()] == ["task.deleted", "task.updated", "task.created"]

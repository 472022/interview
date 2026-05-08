async def test_status_requires_auth(client):
    resp = await client.get("/api/interviews/anything/status")
    assert resp.status_code == 401

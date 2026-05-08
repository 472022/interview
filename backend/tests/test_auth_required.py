async def test_interviews_requires_auth(client):
    resp = await client.get("/api/interviews")
    assert resp.status_code == 401


async def test_profile_requires_auth(client):
    resp = await client.get("/api/profile")
    assert resp.status_code == 401


async def test_connection_details_requires_auth(client):
    resp = await client.post("/api/livekit/connection-details", json={"interviewId": "x"})
    assert resp.status_code == 401

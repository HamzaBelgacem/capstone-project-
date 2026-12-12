from __future__ import annotations

import uuid

from app.database.session import init_db


def test_auth_portfolio_crud_and_history_routes(client):
    init_db()
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"

    unauth = client.get("/api/portfolio/all")
    assert unauth.status_code == 401

    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "display_name": "Test User", "risk_level": 3},
    )
    assert res.status_code == 201, res.text
    assert "access_token" in res.cookies

    res = client.post(
        "/api/portfolio/create",
        json={
            "name": "Authenticated Portfolio",
            "risk_profile": 3,
            "holdings": [
                {"ticker": "AAPL", "weight": 0.5, "sector": "Technology"},
                {"ticker": "BND", "weight": 0.5, "sector": "Fixed Income"},
            ],
        },
    )
    assert res.status_code == 201, res.text
    portfolio_id = res.json()["id"]

    res = client.get("/api/portfolio/all")
    assert res.status_code == 200
    assert any(item["id"] == portfolio_id for item in res.json()["items"])

    res = client.put(
        f"/api/portfolio/{portfolio_id}/update",
        json={"name": "Updated Portfolio", "risk_profile": 2},
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Updated Portfolio"

    res = client.get("/api/history/runs")
    assert res.status_code == 200
    assert "items" in res.json()

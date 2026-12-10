from app.api import chat as chat_api


def test_chat_fallback_reply_and_daily_cookie_limit(client):
    chat_api._USAGE.clear()
    first = client.post("/api/chat", json={"message": "Где посмотреть пары?"})
    assert first.status_code == 200
    body = first.json()
    assert body["ai"] is False
    assert body["remaining"] == 9
    assert "групп" in body["reply"].lower() or "календар" in body["reply"].lower()
    assert client.cookies.get("ca_chat")

    for _ in range(9):
        assert client.post("/api/chat", json={"message": "привет"}).status_code == 200
    blocked = client.post("/api/chat", json={"message": "привет"})
    assert blocked.status_code == 429
    assert "лимит" in blocked.json()["detail"].lower()
    assert int(blocked.headers["Retry-After"]) > 0


def test_chat_ip_limit_survives_cookie_reset(client):
    chat_api._USAGE.clear()
    for index in range(25):
        client.cookies.set("ca_chat", f"{index:032x}")
        assert client.post("/api/chat", json={"message": "привет"}).status_code == 200
    client.cookies.set("ca_chat", "f" * 32)
    blocked = client.post("/api/chat", json={"message": "привет"})
    assert blocked.status_code == 429
    assert "лимит" in blocked.json()["detail"].lower()

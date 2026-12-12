from app.api import chat as chat_api


def test_chat_round_trip_long_assistant_reply(client, monkeypatch):
    chat_api._USAGE.clear()
    monkeypatch.setattr(chat_api.settings, "llm_api_key", "test")
    sent = []

    def fake_post(url, **kwargs):
        sent.append(kwargs["json"]["messages"])
        return chat_api.httpx.Response(
            200, request=chat_api.httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "я" * 4001}}]},
        )

    monkeypatch.setattr(chat_api.httpx, "post", fake_post)
    reply = client.post("/api/chat", json={"message": "Где пары?"}).json()["reply"]
    assert len(reply) == 4000
    history = [{"role": "assistant", "content": reply}]
    body = {"message": "А завтра?", "history": history}
    assert client.post("/api/chat", json=body).status_code == 200
    assert sent[-1][-2] == history[0]
    for role, length in (("user", 1201), ("assistant", 4001)):
        body["history"] = [{"role": role, "content": "я" * length}]
        assert client.post("/api/chat", json=body).status_code == 422


def test_fallback_prioritizes_conflict_over_general_topics(monkeypatch):
    monkeypatch.setattr(chat_api.settings, "event_default_duration_minutes", 90)
    for question in ("Как проверить накладки с парами?", "Как проверить пересечение события?",
                     "Привет, мероприятие пересекается с парой?", "Конфликт в расписании"):
        reply = chat_api._fallback(question)
        assert "карточку события" in reply
        assert "20 минут" in reply and "90 мин" in reply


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

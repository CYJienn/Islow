import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from app.api.routes import chat
from app.core.limits import DAY, MINUTE, RequestLimit
from app.schemas.chat import ChatRequest, ChatResponse


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def test_minute_cap_frees_up_after_a_minute():
    clock = Clock()
    limit = RequestLimit(clock)
    assert [limit.allow(2, 100) for _ in range(3)] == [True, True, False]
    clock.now += MINUTE
    assert limit.allow(2, 100)


def test_day_cap_frees_up_after_a_day():
    clock = Clock()
    limit = RequestLimit(clock)
    for _ in range(3):
        assert limit.allow(2, 3)
        clock.now += MINUTE
    assert not limit.allow(2, 3)
    clock.now += DAY
    assert limit.allow(2, 3)


def test_refused_requests_are_not_counted():
    clock = Clock()
    limit = RequestLimit(clock)
    assert limit.allow(1, 2)
    for _ in range(5):
        assert not limit.allow(1, 2)
    clock.now += MINUTE
    assert limit.allow(1, 2)


def test_chat_answers_politely_without_calling_the_model():
    manager = AsyncMock()
    with patch.object(chat, "allow_paid_request", return_value=False), patch.object(chat, "manager_respond", manager):
        response = asyncio.run(chat.chat(ChatRequest(text="How were sales?"), None))
    assert response.type == "error"
    assert "try again later" in response.message
    manager.assert_not_called()


def test_chat_under_the_cap_reaches_the_manager():
    manager = AsyncMock(return_value=ChatResponse(type="text", message="Fine"))
    with patch.object(chat, "allow_paid_request", return_value=True), patch.object(chat, "manager_respond", manager):
        response = asyncio.run(chat.chat(ChatRequest(text="How were sales?"), None))
    assert response.message == "Fine"


def test_create_widgets_are_free_and_never_capped():
    with patch.object(chat, "allow_paid_request", return_value=False) as allow:
        response = asyncio.run(chat.chat(ChatRequest(text="/create line chart of sales"), None))
    assert response.type == "widget"
    allow.assert_not_called()


@pytest.mark.parametrize("mode,refused", [("live", True), ("demo", False)])
def test_marketing_route_caps_only_live_research(mode, refused):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from marketing_agent import api

    request = SimpleNamespace(research_mode=mode)
    with patch.object(api, "allow_paid_request", return_value=False), patch.object(api, "analyze", return_value="report") as analyze:
        if refused:
            with pytest.raises(HTTPException) as error:
                api.marketing_analyze(request)
            assert error.value.status_code == 429
            analyze.assert_not_called()
        else:
            assert api.marketing_analyze(request) == "report"

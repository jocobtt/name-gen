"""Ollama rejects an assistant turn with null content; make sure none is ever sent."""
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ThinkingPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.models.openai import OpenAIChatModel

from agents import OllamaChatModel, _make_model


def _history(*parts):
    return [ModelRequest(parts=[UserPromptPart(content="x")]), ModelResponse(parts=list(parts)),
            ModelRequest(parts=[UserPromptPart(content="again")])]


async def test_null_assistant_content_is_replaced_with_empty_string(monkeypatch):
    async def fake_super(self, messages, params):
        return [{"role": "user", "content": "x"}, {"role": "assistant", "content": None},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c"}]}, {"role": "user", "content": "again"}]

    monkeypatch.setattr(OpenAIChatModel, "_map_messages", fake_super)
    model = _make_model()
    assert isinstance(model, OllamaChatModel)
    mapped = await model._map_messages([], ModelRequestParameters())
    assert mapped[1]["content"] == ""                       # was None -> HTTP 400 from Ollama
    assert mapped[2]["content"] is None                     # tool-call turns are accepted as they are, left alone
    assert model.last_request_shape == "user,assistant,assistant(tools)(null),user"


async def test_real_mappings_of_unusual_replies_never_contain_null_assistant_content():
    model = _make_model()
    for parts in ([], [TextPart(content="")], [ThinkingPart(content="hmm")], [TextPart(content="hello")]):
        for m in await model._map_messages(_history(*parts), ModelRequestParameters()):
            assert not (m["role"] == "assistant" and m.get("content") is None and not m.get("tool_calls"))

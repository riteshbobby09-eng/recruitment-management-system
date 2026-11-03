from types import SimpleNamespace

import pytest

from rms.llm.providers import ChatLLM, FallbackLLM, LLMUnavailableError


class RateLimited(Exception):
    status_code = 429


class FakeClient:
    """Replies from a script: an Exception instance is raised, a string is returned as content."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, model, **_):
        self.calls.append(model)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return SimpleNamespace(model=model, choices=[SimpleNamespace(message=SimpleNamespace(content=step))])


def test_empty_answer_is_retried_on_the_same_model():
    client = FakeClient(["", "<think>hmm</think> OK"])
    result = ChatLLM("OpenRouter", client, ["openrouter/free"], 100, 0).complete("hi")
    assert result.text == "OK"
    assert client.calls == ["openrouter/free", "openrouter/free"]


def test_rate_limited_model_falls_through_to_next_model():
    client = FakeClient([RateLimited(), RateLimited(), "answer"])
    result = ChatLLM("OpenRouter", client, ["gemma:free", "other:free"], 100, 0).complete("hi")
    assert (result.model, result.text) == ("other:free", "answer")


def test_fallback_moves_to_next_provider():
    busy = ChatLLM("OpenRouter", FakeClient([RateLimited(), RateLimited()]), ["gemma:free"], 100, 0)
    groq = ChatLLM("Groq", FakeClient(["from groq"]), ["qwen"], 100, 0)
    assert FallbackLLM([busy, groq]).complete("hi").provider == "Groq"


def test_fallback_reports_every_provider_when_all_fail():
    a = ChatLLM("OpenRouter", FakeClient([RateLimited(), RateLimited()]), ["m"], 100, 0)
    b = ChatLLM("Groq", FakeClient([RateLimited(), RateLimited()]), ["n"], 100, 0)
    with pytest.raises(LLMUnavailableError, match="OpenRouter.*Groq"):
        FallbackLLM([a, b]).complete("hi")

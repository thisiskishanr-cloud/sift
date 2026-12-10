"""Tests for provider-independent LLMClient structured JSON validation and failure handling."""

import json
from types import SimpleNamespace

import pytest

from app.agents.llm_client import LLMClient, _extract_json_object
from app.core.config import Settings
from app.schemas.agents import QuantAgentOutput


def test_extract_json_object_strips_markdown_fences():
    raw = """Here is the analysis:
```json
{"agent_name": "quant", "stance": "bullish", "summary": "Uptrend", "confidence": 0.8}
```"""
    parsed = _extract_json_object(raw)
    assert parsed["stance"] == "bullish"
    assert parsed["confidence"] == 0.8


@pytest.mark.asyncio
async def test_llm_client_unconfigured_never_pretends_execution():
    settings = Settings(llm_provider="none", llm_model="", llm_api_key="")
    client = LLMClient(settings)
    assert client.is_configured is False
    out, res = await client.generate_structured("sys", "usr", QuantAgentOutput)
    assert out is None
    assert res.executed is False
    assert "no ai model provider configured" in (res.error or "").lower()


@pytest.mark.asyncio
async def test_llm_client_validates_structured_output_with_mock(monkeypatch):
    settings = Settings(
        llm_provider="openai",
        llm_model="gpt-4o-mini",
        llm_api_key="test-key-not-real",
        llm_max_retries=0,
    )
    client = LLMClient(settings)

    valid_payload = {
        "agent_name": "quant",
        "stance": "bullish",
        "summary": "Positive momentum observed.",
        "trend_signals": ["5d SMA > 20d SMA"],
        "anomalies_detected": [],
        "metrics": {},
        "risks": ["Volatility"],
        "claims": [],
        "confidence": 0.78,
    }

    async def fake_dispatch(self, provider, model, system_prompt, user_prompt):
        return json.dumps(valid_payload)

    monkeypatch.setattr(LLMClient, "_dispatch_request", fake_dispatch)
    out, res = await client.generate_structured("sys", "usr", QuantAgentOutput)
    assert res.executed is True
    assert out is not None
    assert out.stance == "bullish"
    assert out.confidence == 0.78


def test_gemini_configuration_uses_server_environment_names(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    monkeypatch.setenv("GEMINI_MODEL", "routine-model")
    monkeypatch.setenv("GEMINI_COMPLEX_MODEL", "complex-model")
    monkeypatch.setenv("SIFT_LLM_PROVIDER", "gemini")

    settings = Settings(_env_file=None)

    assert settings.is_llm_configured
    assert settings.selected_llm_model == "routine-model"
    assert settings.public_provider_status()["complex_model"] == "complex-model"
    assert "api_key" not in settings.public_provider_status()


@pytest.mark.asyncio
async def test_gemini_uses_sdk_schema_complex_model_and_cache(monkeypatch):
    settings = Settings(
        llm_provider="gemini",
        gemini_api_key="not-a-real-key",
        gemini_model="routine-model",
        gemini_complex_model="complex-model",
        llm_max_retries=0,
    )
    valid_payload = {
        "agent_name": "quant",
        "stance": "bullish",
        "summary": "Positive momentum observed.",
        "trend_signals": [],
        "anomalies_detected": [],
        "metrics": {},
        "risks": [],
        "claims": [],
        "confidence": 0.8,
    }
    calls = []

    class FakeAsyncModels:
        async def generate_content(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                text=json.dumps(valid_payload),
                usage_metadata=SimpleNamespace(
                    prompt_token_count=12,
                    candidates_token_count=8,
                    total_token_count=20,
                ),
            )

    class FakeAsyncClient:
        def __init__(self):
            self.models = FakeAsyncModels()

        async def aclose(self):
            return None

    class FakeClient:
        def __init__(self, *, api_key):
            self.api_key = api_key
            self.aio = FakeAsyncClient()

        def close(self):
            return None

    monkeypatch.setattr("app.agents.llm_client.genai.Client", FakeClient)
    client = LLMClient(settings)

    first, first_result = await client.generate_structured(
        "trusted instructions",
        "unique prompt for Gemini SDK test",
        QuantAgentOutput,
        purpose="quant",
        complex_task=True,
    )
    second, second_result = await client.generate_structured(
        "trusted instructions",
        "unique prompt for Gemini SDK test",
        QuantAgentOutput,
        purpose="quant",
        complex_task=True,
    )

    assert first is not None and second is not None
    assert first_result.model == "complex-model"
    assert first_result.input_tokens == 12
    assert first_result.output_tokens == 8
    assert first_result.total_tokens == 20
    assert second_result.cache_hit is True
    assert len(calls) == 1
    assert calls[0]["config"].response_mime_type == "application/json"
    assert calls[0]["config"].response_schema is QuantAgentOutput

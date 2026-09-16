import pytest
from langchain_deepseek import ChatDeepSeek

from oscilon.domain.agents.llm import (
    ModelProvider,
    create_chat_model,
    model_provider,
    resolve_model_name,
    with_structured_output,
)
from oscilon.domain.schemas import GeneratedCode
from shared.config import Settings


@pytest.mark.parametrize(
    ("model", "provider"),
    [
        ("gpt-4o", ModelProvider.OPENAI),
        ("o3-mini", ModelProvider.OPENAI),
        ("gemini-2.5-pro", ModelProvider.GEMINI),
        ("gemini", ModelProvider.GEMINI),
        ("models/gemini-3.6-flash", ModelProvider.GEMINI),
        ("deepseek-v4-pro", ModelProvider.DEEPSEEK),
        ("deepseek-v4-flash", ModelProvider.DEEPSEEK),
    ],
)
def test_model_provider_is_inferred_from_model_name(model, provider) -> None:
    assert model_provider(model) == provider


def test_model_provider_rejects_unknown_model_family() -> None:
    with pytest.raises(ValueError, match="Cannot infer a provider"):
        model_provider("unknown-model")


def test_gemini_alias_resolves_to_flash() -> None:
    assert resolve_model_name("gemini") == "gemini-3.6-flash"


def test_create_chat_model_uses_chat_deepseek() -> None:
    settings = Settings(
        deepseek_api_key="test-deepseek-key",
        deepseek_base_url="https://api.deepseek.com",
    )

    model = create_chat_model(settings, "deepseek-v4-pro")

    assert isinstance(model, ChatDeepSeek)
    assert model.model_name == "deepseek-v4-pro"
    assert str(model.api_base).rstrip("/") == "https://api.deepseek.com"


def test_create_chat_model_requires_deepseek_api_key() -> None:
    settings = Settings(deepseek_api_key=None)

    with pytest.raises(RuntimeError, match="OSCILON_DEEPSEEK_API_KEY"):
        create_chat_model(settings, "deepseek-v4-flash")


def test_deepseek_structured_output_uses_json_mode() -> None:
    settings = Settings(deepseek_api_key="test-deepseek-key")
    model = create_chat_model(settings, "deepseek-v4-pro")

    structured = with_structured_output(
        model,
        GeneratedCode,
        model_name="deepseek-v4-pro",
        include_raw=True,
    )

    raw_binding = structured.first.steps__["raw"]
    assert raw_binding.kwargs.get("response_format") == {"type": "json_object"}


def test_openai_structured_output_keeps_default_method() -> None:
    settings = Settings(openai_api_key="test-openai-key")
    model = create_chat_model(settings, "gpt-4o-mini")

    structured = with_structured_output(
        model,
        GeneratedCode,
        model_name="gpt-4o-mini",
        include_raw=True,
    )

    raw_binding = structured.first.steps__["raw"]
    method = raw_binding.kwargs["ls_structured_output_format"]["kwargs"]["method"]
    assert method == "json_schema"

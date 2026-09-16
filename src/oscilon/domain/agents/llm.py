from enum import StrEnum
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.runnables import Runnable
from langchain_deepseek import ChatDeepSeek
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from shared.config import Settings


class ModelProvider(StrEnum):
    OPENAI = "openai"
    GEMINI = "gemini"
    DEEPSEEK = "deepseek"


MODEL_ALIASES = {
    "gemini": "gemini-3.6-flash",
}


def resolve_model_name(model: str) -> str:
    normalized = model.lower().removeprefix("models/")
    return MODEL_ALIASES.get(normalized, model)


def model_provider(model: str) -> ModelProvider:
    normalized = resolve_model_name(model).lower().removeprefix("models/")
    if normalized == "gemini" or normalized.startswith("gemini-"):
        return ModelProvider.GEMINI
    if normalized.startswith("deepseek-"):
        return ModelProvider.DEEPSEEK
    if normalized.startswith(("gpt-", "chatgpt-", "o1", "o3", "o4")):
        return ModelProvider.OPENAI
    raise ValueError(
        f"Cannot infer a provider from model '{model}'. "
        "Use an OpenAI model (gpt-*, o1*, o3*, o4*), a Gemini model (gemini-*), "
        "or a DeepSeek model (deepseek-*)."
    )


def create_openai_model(settings: Settings, model: str) -> BaseChatModel:
    if not settings.openai_api_key:
        raise RuntimeError("OSCILON_OPENAI_API_KEY is required for OpenAI models")
    return ChatOpenAI(
        api_key=settings.openai_api_key,
        model=model,
        temperature=0,
    )


def create_gemini_model(settings: Settings, model: str) -> BaseChatModel:
    if not settings.google_api_key:
        raise RuntimeError("OSCILON_GOOGLE_API_KEY is required for Gemini models")
    return ChatGoogleGenerativeAI(
        google_api_key=settings.google_api_key,
        model=model,
        temperature=1,
    )


def create_deepseek_model(settings: Settings, model: str) -> BaseChatModel:
    if not settings.deepseek_api_key:
        raise RuntimeError("OSCILON_DEEPSEEK_API_KEY is required for DeepSeek models")
    return ChatDeepSeek(
        model=model,
        api_key=settings.deepseek_api_key,
        api_base=settings.deepseek_base_url,
        temperature=0,
        max_retries=2,
    )


def create_chat_model(settings: Settings, model: str) -> BaseChatModel:
    resolved = resolve_model_name(model)
    provider = model_provider(resolved)
    if provider == ModelProvider.GEMINI:
        return create_gemini_model(settings, resolved)
    if provider == ModelProvider.DEEPSEEK:
        return create_deepseek_model(settings, resolved)
    return create_openai_model(settings, resolved)


def with_structured_output(
    model: BaseChatModel,
    schema: type[Any],
    *,
    model_name: str,
    include_raw: bool = False,
) -> Runnable:
    """Bind structured output using a provider-compatible response format."""
    if model_provider(model_name) == ModelProvider.DEEPSEEK:
        return model.with_structured_output(
            schema,
            method="json_mode",
            include_raw=include_raw,
        )
    return model.with_structured_output(schema, include_raw=include_raw)

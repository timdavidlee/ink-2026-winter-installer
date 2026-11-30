"""Shared OpenRouter chat model factory."""

import os
from typing import Any

from dotenv import load_dotenv
from langchain_openrouter import ChatOpenRouter
from openrouter.utils.retries import BackoffStrategy, RetryConfig
from pydantic import BaseModel, ConfigDict, SecretStr

DEFAULT_MODEL = "openai/gpt-4o-mini"
KEY_VARS = ("OPEN_ROUTER_API_KEY", "OPENROUTER_API_KEY")
# ChatOpenRouter sets no timeout by default, so a stalled reply hangs forever. With one, the
# call fails and the SDK retries for up to max_retries * 150 s. 60 s with 1 retry tops out
# near 3 minutes, inside a 5-minute command limit. Callers can override both.
DEFAULT_TIMEOUT_MS = 60_000
DEFAULT_MAX_RETRIES = 1
# One attempt, no backoff. langchain-openrouter sends no retry config for max_retries=0,
# and the SDK then falls back to retrying for up to an hour.
NO_RETRY = RetryConfig("none", BackoffStrategy(0, 0, 0, 0), retry_connection_errors=False)


def get_api_key() -> SecretStr:
    """Return the OpenRouter API key from the environment (or .env)."""
    load_dotenv()
    for var in KEY_VARS:
        if value := os.environ.get(var):
            return SecretStr(value)
    raise RuntimeError(f"OpenRouter API key not found; set one of {', '.join(KEY_VARS)}")


def get_chat_model(model: str = DEFAULT_MODEL, **kwargs) -> ChatOpenRouter:
    kwargs.setdefault("timeout", DEFAULT_TIMEOUT_MS)
    kwargs.setdefault("max_retries", DEFAULT_MAX_RETRIES)
    chat = ChatOpenRouter(model=model, api_key=get_api_key(), **kwargs)
    if chat.max_retries == 0:
        chat.client.sdk_configuration.retry_config = NO_RETRY
    return chat


class ModelPreset(BaseModel):
    """A named model + reasoning configuration."""

    model_config = ConfigDict(frozen=True)

    model: str
    # OpenRouter `reasoning` param, e.g. {"effort": "medium"}
    reasoning: dict[str, Any]


# NB: use {"effort": "none"} to turn reasoning off. {"enabled": False} is accepted by the
# API but langchain-openrouter's SDK drops it and sends {}, so reasoning stays on.
OFF: dict[str, Any] = {"effort": "none"}
MINIMAL: dict[str, Any] = {"effort": "minimal"}
MEDIUM: dict[str, Any] = {"effort": "medium"}

PRESETS: dict[str, ModelPreset] = {
    "sonnet-5.5-medium": ModelPreset(model="anthropic/claude-sonnet-5.5", reasoning=MEDIUM),
    # Sonnet 5.5 on OpenRouter rejects effort=none ("Reasoning is mandatory"), so the
    # closest thing to "no thinking" is the lowest allowed effort.
    "sonnet-5.5-minimal": ModelPreset(model="anthropic/claude-sonnet-5.5", reasoning=MINIMAL),
    "haiku-5.5-medium": ModelPreset(model="anthropic/claude-haiku-5.5", reasoning=MEDIUM),
    "haiku-5.5-no-effort": ModelPreset(model="anthropic/claude-haiku-5.5", reasoning=OFF),
    "terra-5.6-medium": ModelPreset(model="openai/gpt-5.6-terra", reasoning=MEDIUM),
    "terra-5.6-no-effort": ModelPreset(model="openai/gpt-5.6-terra", reasoning=OFF),
    "luna-5.6-medium": ModelPreset(model="openai/gpt-5.6-luna", reasoning=MEDIUM),
    "luna-5.6-no-effort": ModelPreset(model="openai/gpt-5.6-luna", reasoning=OFF),
    # Price-matched to Sonnet 5.5 ($2 in / $10 out per million tokens), for the code review
    # lecture's vote across model families.
    "gpt-6.2-sol-medium": ModelPreset(model="openai/gpt-6.2-sol", reasoning=MEDIUM),
    "gemini-4-carbon-medium": ModelPreset(model="google/gemini-4-carbon", reasoning=MEDIUM),
    # Open-weight models. OpenRouter picks the host, so behavior and price can vary between runs.
    "deepseek-v4.1-flash-no-effort": ModelPreset(
        model="deepseek/deepseek-v4.1-flash", reasoning=OFF
    ),
    "glm-5.3-medium": ModelPreset(model="z-ai/glm-5.3", reasoning=MEDIUM),
}


def from_preset(name: str, **kwargs) -> ChatOpenRouter:
    preset = PRESETS[name]
    return get_chat_model(preset.model, reasoning=preset.reasoning, **kwargs)

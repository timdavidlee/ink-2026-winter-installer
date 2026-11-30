"""The assistant's chat model: a small model on OpenRouter."""

import os

from langchain_openrouter import ChatOpenRouter

DEFAULT_MODEL = "anthropic/claude-haiku-5.5"


def make_model():
    return ChatOpenRouter(
        model=os.environ.get("LAB_ASSISTANT_MODEL") or DEFAULT_MODEL,
        api_key=os.environ["OPENROUTER_API_KEY"],
        temperature=0,
    )

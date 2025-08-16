"""
LLM configuration for multi-provider support.

This module provides a unified interface for configuring different LLM providers
(Gemini, OpenAI, Anthropic, Ollama, etc.) using Google ADK's built-in LiteLlm wrapper.
"""

from typing import Optional, Union
from os import getenv

from dotenv import load_dotenv

from google.adk.models import LiteLlm

# Load .env file at module import time
# This makes environment variables available to LiteLlm
load_dotenv()

# Default configuration
DEFAULT_PROVIDER = getenv("DEFAULT_PROVIDER", "gemini")
DEFAULT_MODEL = getenv("DEFAULT_MODEL", "gemini-2.5-flash")

def get_base_url(provider: str) -> Optional[str]:
    if provider == "zai":
        return getenv("ZAI_BASE_URL")
    elif provider == "ollama":
        return getenv("OLLAMA_API_BASE")
    return None

def get_model(
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> Union[str, LiteLlm]:
    provider = provider or DEFAULT_PROVIDER

    if provider == "gemini":
        # Gemini uses plain string (native ADK support)
        return model or DEFAULT_MODEL

    # Other providers use LiteLlm wrapper
    model_name = model or DEFAULT_MODEL
    api_base = get_base_url(provider)
    return LiteLlm(
        model=model_name,
        api_base=api_base,
        )


__all__ = [
    "DEFAULT_PROVIDER",
    "DEFAULT_MODEL",
    "get_model",
    "LiteLlm",
]

def test():
    from litellm import completion
    import os

    # os.environ['ZAI_API_KEY'] = ""
    # response = completion(
    #     model="zai/glm-4.7",
    #     api_base="https://open.bigmodel.cn/api/coding/paas/v4",
    #     messages=[
    #        {"role": "user", "content": "hello from litellm"}
    #    ],
    # )
    # print(response)


    os.environ['OPENROUTER_API_KEY'] = ""
    response = completion(
        model="openrouter/z-ai/glm-4.7-flash",
        # api_base="https://open.bigmodel.cn/api/coding/paas/v4",
        messages=[
        {"role": "user", "content": "hello from litellm"}
    ],
    )
    print(response)


    # import asyncio
    # from google.adk.agents import LlmAgent
    # from google.adk.models.lite_llm import LiteLlm
    # from google.adk.apps import App
    # from google.adk.runners import InMemoryRunner

    # from dotenv import load_dotenv

    # load_dotenv()

    # agent = LlmAgent(
    #     model=LiteLlm(model="zai/glm-4.6", api_base="https://open.bigmodel.cn/api/coding/paas/v4"),
    #     name="direct_agent",
    #     instruction="You are an assistant.",
    # )

    # app = App(
    #     name="agents",
    #     root_agent=agent,
    # )

    # # Set a Runner using the imported application object
    # runner = InMemoryRunner(app=app)

    # async def main():
    #     try:  # run_debug() requires ADK Python 1.18 or higher:
    #         response = await runner.run_debug("Hello there!")

    #     except Exception as e:
    #         print(f"An error occurred during agent execution: {e}")

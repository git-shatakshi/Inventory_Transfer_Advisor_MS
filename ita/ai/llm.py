"""LLM connection. Azure OpenAI first (the workshop stack), then OpenAI, else offline.

Offline mode keeps the whole app working without keys: each AI feature has a
deterministic fallback, clearly labelled in the UI.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

try:  # optional: read a .env file if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


@dataclass
class LLM:
    client: object
    model: str
    provider: str

    def chat(self, messages: list[dict], tools: list[dict] | None = None, json_mode: bool = False):
        kwargs = {"model": self.model, "messages": messages, "temperature": 0}
        if tools:
            kwargs["tools"] = tools
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return self.client.chat.completions.create(**kwargs).choices[0].message


def get_llm() -> LLM | None:
    if os.getenv("ITA_LLM", "").lower() == "offline":
        return None
    try:
        import openai
    except ImportError:
        return None
    if os.getenv("AZURE_OPENAI_ENDPOINT") and os.getenv("AZURE_OPENAI_API_KEY"):
        client = openai.AzureOpenAI(azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
                                    api_key=os.environ["AZURE_OPENAI_API_KEY"],
                                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21"))
        return LLM(client, os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini"), "Azure OpenAI")
    if os.getenv("OPENAI_API_KEY"):
        return LLM(openai.OpenAI(), os.getenv("OPENAI_MODEL", "gpt-4o-mini"), "OpenAI")
    return None

"""Thin wrapper around Claude so tests (and other providers) can swap it out."""

import base64
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

from market_agents.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ImageInput:
    name: str
    media_type: str
    data: bytes


class LLM(Protocol):
    def generate(self, schema: type[T], system: str, user: str, images: Sequence[ImageInput] = ()) -> T: ...


class AnthropicLLM:
    """Claude via langchain-anthropic. No temperature is set: newer Claude models reject non-default values."""

    def __init__(self, settings: Settings | None = None):
        self._s = settings or get_settings()
        if not self._s.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key.")
        self._chat = None

    def _client(self):
        if self._chat is None:
            from langchain_anthropic import ChatAnthropic

            self._chat = ChatAnthropic(
                model=self._s.anthropic_model, api_key=self._s.anthropic_api_key, max_tokens=4096, max_retries=3
            )
        return self._chat

    def generate(self, schema: type[T], system: str, user: str, images: Sequence[ImageInput] = ()) -> T:
        from langchain_core.messages import HumanMessage, SystemMessage

        content: list[dict] = [{"type": "text", "text": user}]
        for img in images:
            b64 = base64.b64encode(img.data).decode()
            content.append({"type": "text", "text": f"Image file name: {img.name}"})
            content.append({"type": "image_url", "image_url": {"url": f"data:{img.media_type};base64,{b64}"}})
        runnable = self._client().with_structured_output(schema, method=self._s.structured_method)
        return runnable.invoke([SystemMessage(content=system), HumanMessage(content=content)])

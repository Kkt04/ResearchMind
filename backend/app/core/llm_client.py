import asyncio
import json
import logging
import random
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator, Optional

from anthropic import APIConnectionError as AnthropicConnectionError
from anthropic import APIStatusError as AnthropicStatusError
from anthropic import APITimeoutError as AnthropicTimeoutError
from anthropic import AsyncAnthropic
from openai import APIConnectionError as OpenAIConnectionError
from openai import APIStatusError as OpenAIStatusError
from openai import APITimeoutError as OpenAITimeoutError
from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Sanitized LLM provider error safe to propagate to API responses."""


class LLMUnavailableError(LLMError):
    """Raised when no LLM provider API key is configured or provider is unreachable."""


class LLMResponseFormatError(LLMError):
    """Raised when an LLM returns malformed JSON or invalid structured output."""


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None


def _is_retryable_status(status_code: int) -> bool:
    return status_code in (408, 409, 429, 500, 502, 503, 504)


def _sanitize_error(exc: Exception) -> str:
    msg = str(exc)
    # Redact potential API keys if any SDK echoes them
    msg = re.sub(r"(sk-[A-Za-z0-9\-_]{8,}|gsk_[A-Za-z0-9\-_]{8,})", "[REDACTED]", msg)
    if len(msg) > 300:
        msg = msg[:300] + "..."
    return msg


class LLMClient:
    """Async LLM abstraction supporting Anthropic Claude (primary) and Groq (fallback)."""

    def __init__(self) -> None:
        self._anthropic: Optional[AsyncAnthropic] = None
        self._groq: Optional[AsyncOpenAI] = None

    def _get_anthropic(self) -> AsyncAnthropic:
        if not settings.anthropic_api_key:
            raise LLMUnavailableError("ANTHROPIC_API_KEY is not configured.")
        if self._anthropic is None:
            self._anthropic = AsyncAnthropic(
                api_key=settings.anthropic_api_key,
                timeout=settings.llm_timeout_seconds,
                max_retries=0,  # Managed explicitly for uniform telemetry and backoff
            )
        return self._anthropic

    def _get_groq(self) -> AsyncOpenAI:
        if not settings.groq_api_key:
            raise LLMUnavailableError("GROQ_API_KEY is not configured.")
        if self._groq is None:
            self._groq = AsyncOpenAI(
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
                timeout=settings.llm_timeout_seconds,
                max_retries=0,
            )
        return self._groq

    def active_provider(self) -> str:
        return settings.resolved_llm_provider()

    def active_model(self) -> str:
        return settings.llm_model if self.active_provider() == "anthropic" else settings.groq_model

    async def complete(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 1500,
        temperature: float = 0.2,
    ) -> LLMResult:
        provider = self.active_provider()
        model = self.active_model()
        last_exc: Optional[Exception] = None

        for attempt in range(settings.llm_max_retries + 1):
            try:
                if provider == "anthropic":
                    client = self._get_anthropic()
                    resp = await client.messages.create(
                        model=model,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        system=system_prompt,
                        messages=messages,
                    )
                    text_parts = [
                        block.text for block in resp.content if getattr(block, "type", "") == "text"
                    ]
                    usage = getattr(resp, "usage", None)
                    return LLMResult(
                        text="\n".join(text_parts).strip(),
                        provider="anthropic",
                        model=model,
                        input_tokens=getattr(usage, "input_tokens", None),
                        output_tokens=getattr(usage, "output_tokens", None),
                    )
                else:
                    client = self._get_groq()
                    oai_messages = [{"role": "system", "content": system_prompt}, *messages]
                    resp = await client.chat.completions.create(
                        model=model,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        messages=oai_messages,
                    )
                    choice_text = (resp.choices[0].message.content or "").strip()
                    usage = getattr(resp, "usage", None)
                    return LLMResult(
                        text=choice_text,
                        provider="groq",
                        model=model,
                        input_tokens=getattr(usage, "prompt_tokens", None),
                        output_tokens=getattr(usage, "completion_tokens", None),
                    )

            except LLMUnavailableError:
                raise
            except (AnthropicTimeoutError, OpenAITimeoutError, AnthropicConnectionError, OpenAIConnectionError) as exc:
                last_exc = exc
                retryable = True
            except AnthropicStatusError as exc:
                last_exc = exc
                retryable = _is_retryable_status(exc.status_code)
            except OpenAIStatusError as exc:
                last_exc = exc
                retryable = _is_retryable_status(exc.status_code)
            except Exception as exc:
                last_exc = exc
                retryable = False

            if not retryable or attempt >= settings.llm_max_retries:
                break

            delay = (0.6 * (2 ** attempt)) + random.uniform(0.0, 0.3)
            logger.warning(
                "LLM call failed, retrying",
                extra={"extra_fields": {"provider": provider, "attempt": attempt + 1, "delay_s": round(delay, 2)}},
            )
            await asyncio.sleep(delay)

        logger.error(
            "LLM completion failed after retries",
            extra={"extra_fields": {"provider": provider, "error": _sanitize_error(last_exc)}},
        )
        raise LLMError(f"LLM service error ({provider}): {_sanitize_error(last_exc)}")

    async def stream(
        self,
        system_prompt: str,
        messages: list[dict[str, str]],
        max_tokens: int = 1500,
        temperature: float = 0.2,
    ) -> AsyncIterator[str]:
        provider = self.active_provider()
        model = self.active_model()

        try:
            if provider == "anthropic":
                client = self._get_anthropic()
                async with client.messages.stream(
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    system=system_prompt,
                    messages=messages,
                ) as stream:
                    async for text in stream.text_stream:
                        if text:
                            yield text
            else:
                client = self._get_groq()
                oai_messages = [{"role": "system", "content": system_prompt}, *messages]
                stream = await client.chat.completions.create(
                    model=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    messages=oai_messages,
                    stream=True,
                )
                async for chunk in stream:
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if delta:
                        yield delta
        except LLMUnavailableError:
            raise
        except Exception as exc:
            logger.error(
                "LLM streaming failed",
                extra={"extra_fields": {"provider": provider, "error": _sanitize_error(exc)}},
            )
            raise LLMError(f"LLM streaming failed ({provider}): {_sanitize_error(exc)}")

    @staticmethod
    def parse_json(raw_text: str) -> dict[str, Any]:
        """Parse JSON from an LLM response, stripping optional markdown fences."""
        cleaned = (raw_text or "").strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass

        raise LLMResponseFormatError("LLM returned malformed JSON payload.")


llm_client = LLMClient()

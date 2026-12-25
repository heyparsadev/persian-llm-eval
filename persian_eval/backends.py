"""Generation backends for the Persian Eval runner."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from .dataset import DatasetRecord

SYSTEM_PROMPT = "شما یک دستیار دقیق فارسی هستید. پاسخ را کوتاه، مستقیم و به زبان فارسی بدهید."

T = TypeVar("T")

# Claude 5.x models think adaptively: they reject sampling parameters and
# budget_tokens, and effort goes in output_config. Per family: how thinking is
# turned off (None: it cannot be) and the API's default effort. Longest prefix wins.
CLAUDE5_FAMILIES: dict[str, tuple[dict[str, str] | None, str]] = {
    "claude-fable-5": (None, "high"),
    "claude-mythos-5": (None, "high"),
    "claude-opus-5": ({"type": "disabled"}, "high"),
    "claude-opus-5-5": (None, "medium"),
    "claude-opus-5-6": (None, "medium"),
    "claude-sonnet-5": ({"type": "disabled"}, "high"),
    "claude-sonnet-5-5": ({"type": "between_tools"}, "high"),
    "claude-sonnet-5-6": (None, "medium"),
    "claude-haiku-5-5": ({"type": "disabled"}, "medium"),
}
CLAUDE5_EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Thinking shares max_tokens with the answer; xhigh and max need at least 64K.
CLAUDE5_THINKING_HEADROOM = {
    "low": 4096,
    "medium": 8192,
    "high": 16384,
    "xhigh": 65536,
    "max": 65536,
}
# List prices in USD per million input/output tokens (December 2026); the longest
# prefix wins. The Messages API returns no cost, so cost_usd is computed from these;
# the Message Batches API charges half. Claude Haiku 5.5 costs more above 100K prompt
# tokens, which no benchmark question comes near.
CLAUDE_PRICES_USD_PER_MILLION = {
    "claude-fable-5": (10.0, 50.0),
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.1, 0.5),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}
# A non-streaming request that may run past ten minutes can lose its idle
# connection, so larger requests are streamed (the SDKs use the same cut-off).
STREAM_ABOVE_MAX_TOKENS = 21_333


class APIError(RuntimeError):
    """An API call failed after retries; ``status`` is the HTTP status when there was one."""

    def __init__(self, message: str, *, status: int | None = None):
        super().__init__(message)
        self.status = status


def format_prompt(record: DatasetRecord) -> str:
    scoring = record.metadata.get("scoring")
    if scoring == "mcq" and record.choices:
        labels = (
            record.metadata.get("choice_labels")
            or ["الف", "ب", "پ", "ت", "ث", "ج", "چ", "ح"][: len(record.choices)]
        )
        rendered_choices = "\n".join(
            f"{label}) {choice}" for label, choice in zip(labels, record.choices, strict=False)
        )
        return f"{record.prompt}\n\nگزینه ها:\n{rendered_choices}\n\nفقط برچسب گزینه درست را بنویس."
    if scoring in {"exact", "f1", "concepts"}:
        return (
            f"{record.prompt}\n\n"
            "فقط پاسخ نهایی را در یک خط بنویس. "
            "بدون توضیح، بدون فرمول، بدون مارک‌داون، بدون پیشوند «پاسخ:»."
        )
    if scoring == "json":
        return f"{record.prompt}\n\nفقط یک شیء JSON معتبر بنویس؛ بدون توضیح و بدون مارک‌داون."
    return record.prompt


def system_prompt(record: DatasetRecord) -> str | None:
    """The system prompt sent with ``record``, or None when its message goes out alone.

    Everyday questions (``rubric`` scoring) are sent the way a person sends them, without the
    benchmark's short-answer prompt. ``metadata.system_prompt`` overrides either default.
    """

    if "system_prompt" in record.metadata:
        return str(record.metadata["system_prompt"] or "") or None
    return None if record.metadata.get("scoring") == "rubric" else SYSTEM_PROMPT


def chat_messages(record: DatasetRecord) -> list[dict[str, str]]:
    """The system message, if any, and the user message for ``record``."""

    system = system_prompt(record)
    messages = [{"role": "system", "content": system}] if system else []
    return [*messages, {"role": "user", "content": format_prompt(record)}]


def prompt_hash(record: DatasetRecord) -> str:
    """Identifies the exact text a model is sent for ``record``.

    It is stored with every answer, because an answer only counts while its question still
    reads the same.
    """

    text = format_prompt(record)
    system = system_prompt(record)
    if system != SYSTEM_PROMPT:  # Every answer before this rule had the same system prompt.
        text = f"{system or ''}\n\n{text}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass
class GenerationConfig:
    max_new_tokens: int = 96
    temperature: float = 0.0
    base_url: str | None = None
    dtype: str = "bfloat16"
    quantization: str | None = None
    reasoning_effort: str | None = None
    thinking_type: str | None = None
    thinking_budget_tokens: int | None = None
    provider_order: list[str] | None = None
    allow_fallbacks: bool = True
    data_collection: str | None = None


class BaseBackend:
    name = "base"

    def generate(self, record: DatasetRecord) -> str:
        raise NotImplementedError

    def generate_with_meta(self, record: DatasetRecord) -> tuple[str, dict[str, Any]]:
        """Return the prediction plus optional call metadata (tokens, cost, provider)."""

        return self.generate(record), {}


class MockBackend(BaseBackend):
    """A deterministic backend for smoke tests. It does not inspect answer keys."""

    name = "mock"

    def generate(self, record: DatasetRecord) -> str:
        if record.track == "judge":
            # As a smoke-test judge it fails every check without reading the reply, so
            # that made-up answers never look like a good score.
            check_ids = re.findall(r"\[id: ([^\]]+)\]", record.prompt)
            return json.dumps({"checks": [{"id": name, "pass": False} for name in check_ids]})
        if record.metadata.get("scoring") == "mcq":
            return "الف"
        if record.metadata.get("scoring") == "instruction":
            return "این یک پاسخ کوتاه آزمایشی برای سنجش مسیر اجرا است."
        return "پاسخ آزمایشی"


class HFBackend(BaseBackend):
    name = "hf"

    def __init__(self, model_id: str, *, revision: str | None, config: GenerationConfig):
        try:
            import torch  # noqa: PLC0415 - optional backend dependency
            from transformers import (  # noqa: PLC0415 - optional backend dependency
                AutoModelForCausalLM,
                AutoTokenizer,
                BitsAndBytesConfig,
            )
        except ImportError as exc:
            raise RuntimeError(
                "Install the Hugging Face backend with: pip install -e '.[hf]'"
            ) from exc

        self.torch = torch
        self.model_id = model_id
        self.config = config
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_id, revision=revision, trust_remote_code=True
        )
        load_kwargs: dict[str, Any] = {
            "revision": revision,
            "device_map": "auto",
            "trust_remote_code": True,
        }
        dtype = self._resolve_dtype(config.dtype)
        if dtype is not None:
            load_kwargs["torch_dtype"] = dtype
        if config.quantization == "4bit":
            load_kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=dtype or torch.float16,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True,
            )
        elif config.quantization == "8bit":
            load_kwargs["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True)
        self.model = AutoModelForCausalLM.from_pretrained(model_id, **load_kwargs)

    def _resolve_dtype(self, dtype_name: str) -> Any:
        if dtype_name == "auto":
            return None
        if dtype_name == "float16":
            return self.torch.float16
        if dtype_name == "bfloat16":
            return self.torch.bfloat16
        if dtype_name == "float32":
            return self.torch.float32
        raise ValueError(f"Unsupported dtype: {dtype_name}")

    def generate(self, record: DatasetRecord) -> str:
        messages = chat_messages(record)
        if getattr(self.tokenizer, "chat_template", None):
            template_kwargs = {
                "add_generation_prompt": True,
                "return_tensors": "pt",
                "return_dict": True,
            }
            if "qwen3" in self.model_id.lower():
                template_kwargs["enable_thinking"] = False
            try:
                encoded = self.tokenizer.apply_chat_template(messages, **template_kwargs)
            except TypeError:
                template_kwargs.pop("enable_thinking", None)
                encoded = self.tokenizer.apply_chat_template(messages, **template_kwargs)
        else:
            plain = "\n\n".join(message["content"] for message in messages)
            encoded = self.tokenizer(plain, return_tensors="pt")

        encoded = encoded.to(self.model.device)
        input_ids = encoded["input_ids"]

        do_sample = self.config.temperature > 0
        generate_kwargs = {
            "max_new_tokens": self.config.max_new_tokens,
            "do_sample": do_sample,
            "pad_token_id": self.tokenizer.eos_token_id,
            "attention_mask": encoded.get("attention_mask"),
        }
        generate_kwargs = {
            key: value for key, value in generate_kwargs.items() if value is not None
        }
        if do_sample:
            generate_kwargs["temperature"] = self.config.temperature
        with self.torch.no_grad():
            output_ids = self.model.generate(input_ids, **generate_kwargs)
        generated = output_ids[0][input_ids.shape[-1] :]
        return self.tokenizer.decode(generated, skip_special_tokens=True).strip()


class OpenAICompatibleBackend(BaseBackend):
    name = "openai-compatible"

    def __init__(self, model_id: str, *, config: GenerationConfig):
        self.model_id = model_id
        self.config = config
        self.base_url = (
            config.base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the openai-compatible backend")

    def generate(self, record: DatasetRecord) -> str:
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": chat_messages(record),
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_new_tokens,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        data = post_json(request, timeout=120)
        return data["choices"][0]["message"]["content"].strip()


class AnthropicBackend(BaseBackend):
    """Claude through Anthropic's Messages API, or the Message Batches API with ``--batch``.

    Claude 5.x models get adaptive thinking driven by ``--reasoning-effort``
    (``none`` turns thinking off where the model allows it) and an
    effort-scaled ``max_tokens`` headroom. Older models keep the payloads their
    published results were run with. Token usage and a list-price cost are
    returned as call metadata.
    """

    name = "anthropic"

    def __init__(self, model_id: str, *, config: GenerationConfig):
        self.model_id = model_id
        self.config = config
        self.messages_url = normalize_anthropic_messages_url(
            config.base_url or os.getenv("ANTHROPIC_BASE_URL") or "https://api.anthropic.com"
        )
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required for the anthropic backend")
        self.api_key: str = api_key
        self.claude5 = _by_prefix(model_id, CLAUDE5_FAMILIES)
        if self.claude5 is not None:
            self._check_claude5_config(*self.claude5)

    def _check_claude5_config(self, off_mode: dict[str, str] | None, default_effort: str) -> None:
        effort = self.config.reasoning_effort
        if self.config.thinking_budget_tokens:
            raise ValueError(
                f"{self.model_id} takes no thinking token budget; use --reasoning-effort"
            )
        if effort == "none" and off_mode is None:
            raise ValueError(
                f"{self.model_id} cannot turn thinking off; use --reasoning-effort low or higher"
            )
        if effort is not None and effort != "none" and effort not in CLAUDE5_EFFORTS:
            raise ValueError(
                f"{self.model_id} takes --reasoning-effort {', '.join(CLAUDE5_EFFORTS)}"
                + (" or none" if off_mode is not None else "")
                + f" (default {default_effort})"
            )

    def build_payload(self, record: DatasetRecord) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model_id,
            "max_tokens": self.config.max_new_tokens,
            "messages": [
                {"role": "user", "content": format_prompt(record)},
            ],
        }
        system = system_prompt(record)
        if system:
            payload["system"] = system
        if self.claude5 is not None:
            payload.update(self._claude5_fields(*self.claude5))
            return payload
        effort = self.config.reasoning_effort
        use_thinking = bool(effort and effort != "none")
        is_47plus = self._is_47plus()
        if use_thinking and not is_47plus:
            # Legacy enabled-thinking API needs explicit budget plus headroom.
            budget = _resolve_thinking_budget(effort)
            payload["max_tokens"] = max(self.config.max_new_tokens + budget, budget + 256)
        elif use_thinking and is_47plus:
            # Adaptive thinking on 4.7+ shares max_tokens between thinking and
            # the final answer; raise the ceiling so high-effort runs have
            # room for both.
            headroom = _adaptive_thinking_headroom(effort)
            payload["max_tokens"] = max(self.config.max_new_tokens + headroom, headroom)
        if use_thinking:
            if is_47plus:
                payload["thinking"] = {"type": "adaptive"}
                payload["output_config"] = {"effort": _map_effort_47(effort)}
            else:
                payload["thinking"] = {
                    "type": "enabled",
                    "budget_tokens": _resolve_thinking_budget(effort),
                }
        elif not is_47plus:
            payload["temperature"] = self.config.temperature
        return payload

    def _claude5_fields(
        self, off_mode: dict[str, str] | None, default_effort: str
    ) -> dict[str, Any]:
        effort = self.config.reasoning_effort
        if effort == "none" and off_mode is not None:
            # No effort is sent: between_tools only accepts the default (high) or lower.
            return {"thinking": dict(off_mode)}
        headroom = CLAUDE5_THINKING_HEADROOM[effort or default_effort]
        fields: dict[str, Any] = {"max_tokens": self.config.max_new_tokens + headroom}
        if effort:
            fields["thinking"] = {"type": "adaptive"}
            fields["output_config"] = {"effort": effort}
        return fields

    def generate(self, record: DatasetRecord) -> str:
        return self.generate_with_meta(record)[0]

    def generate_with_meta(self, record: DatasetRecord) -> tuple[str, dict[str, Any]]:
        started = time.monotonic()
        data = self._post(self.build_payload(record))
        prediction, meta = self.parse_message(data)
        meta["latency_s"] = round(time.monotonic() - started, 3)
        return prediction, meta

    def parse_message(
        self, data: dict[str, Any], *, batch: bool = False
    ) -> tuple[str, dict[str, Any]]:
        """Prediction and call metadata from one Messages response or batch result."""

        stop_reason = data.get("stop_reason")
        usage = _as_dict(data.get("usage"))
        meta: dict[str, Any] = {
            "served_model": data.get("model"),
            "finish_reason": stop_reason,
            "prompt_tokens": usage.get("input_tokens"),
            "completion_tokens": usage.get("output_tokens"),
            "cost_usd": anthropic_cost_usd(self.model_id, usage, batch=batch),
        }
        if stop_reason == "refusal":
            # A safety-classifier decline scores as an empty answer. No fallback
            # model is configured: its answer would be scored as this model's.
            meta["refusal_category"] = _as_dict(data.get("stop_details")).get("category")
            prediction = ""
        else:
            prediction = extract_anthropic_text(data)
            if not prediction:
                # Kept to diagnose answers that came back without a text block.
                blocks = [block for block in data.get("content", []) if isinstance(block, dict)]
                meta["content_types"] = [block.get("type") for block in blocks]
        return prediction, {key: value for key, value in meta.items() if value is not None}

    def _is_47plus(self) -> bool:
        prefixes = ("claude-opus-4-7", "claude-sonnet-4-7", "claude-haiku-4-7")
        return self.model_id.startswith(prefixes)

    def _accepts_temperature(self) -> bool:
        return self.claude5 is None and not self._is_47plus()

    def _request(
        self, method: str, url: str, payload: dict[str, Any] | None = None
    ) -> urllib.request.Request:
        return urllib.request.Request(
            url,
            data=None if payload is None else json.dumps(payload).encode("utf-8"),
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            method=method,
        )

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if payload["max_tokens"] > STREAM_ABOVE_MAX_TOKENS:
            request = self._request("POST", self.messages_url, {**payload, "stream": True})
            return post_json(
                request, timeout=300, provider="Anthropic", reader=read_anthropic_stream
            )
        request = self._request("POST", self.messages_url, payload)
        return post_json(request, timeout=600, provider="Anthropic")

    @property
    def batches_url(self) -> str:
        return f"{self.messages_url}/batches"

    def submit_batch(self, requests: list[dict[str, Any]]) -> dict[str, Any]:
        """Create a Message Batch from ``{"custom_id", "params"}`` requests."""

        # Retrying after a dropped connection could create and bill a second
        # batch, so only error responses (the batch was not created) are retried.
        request = self._request("POST", self.batches_url, {"requests": requests})
        return post_json(request, timeout=300, provider="Anthropic", retry_network_errors=False)

    def get_batch(self, batch_id: str) -> dict[str, Any]:
        request = self._request("GET", f"{self.batches_url}/{batch_id}")
        return post_json(request, timeout=60, provider="Anthropic")

    def batch_results(self, batch_id: str) -> list[dict[str, Any]]:
        """One ``{"custom_id", "result"}`` row per request, in no particular order."""

        request = self._request("GET", f"{self.batches_url}/{batch_id}/results")
        data = post_json(request, timeout=300, provider="Anthropic", reader=_read_jsonl)
        return list(data["results"])


def _adaptive_thinking_headroom(effort: str | None) -> int:
    # Max tokens budget the model can spend on thinking before the final
    # answer. Pick generous defaults so high-effort runs do not exhaust the
    # budget before emitting text.
    return {
        "minimal": 2048,
        "low": 4096,
        "medium": 8192,
        "high": 16384,
        "xhigh": 32768,
    }.get(effort or "", 8192)


def _map_effort_47(effort: str | None) -> str:
    # The 4.7+ adaptive thinking API accepts low/medium/high; coalesce the
    # finer-grained effort levels we expose elsewhere into the closest match.
    if effort in {"minimal", "low"}:
        return "low"
    if effort in {"high", "xhigh"}:
        return "high"
    return "medium"


def _resolve_thinking_budget(effort: str | None) -> int:
    if not effort or effort == "none":
        return 0
    return {
        "minimal": 1024,
        "low": 2048,
        "medium": 4096,
        "high": 8192,
        "xhigh": 16384,
    }.get(effort, 0)


def _by_prefix(model_id: str, table: dict[str, T]) -> T | None:
    matches = [prefix for prefix in table if model_id.startswith(prefix)]
    return table[max(matches, key=len)] if matches else None


def anthropic_cost_usd(
    model_id: str, usage: dict[str, Any], *, batch: bool = False
) -> float | None:
    """List-price cost of one call (thinking is billed as output), or None if unknown."""

    prices = _by_prefix(model_id, CLAUDE_PRICES_USD_PER_MILLION)
    tokens_in = usage.get("input_tokens")
    tokens_out = usage.get("output_tokens")
    if prices is None or not isinstance(tokens_in, int) or not isinstance(tokens_out, int):
        return None
    cost = (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000
    return round(cost / 2 if batch else cost, 8)


def read_anthropic_stream(response: Any) -> dict[str, Any]:
    """Assemble a streamed Messages response into the non-streaming response shape."""

    message: dict[str, Any] = {"usage": {}}
    blocks: dict[int, dict[str, Any]] = {}
    for raw in response:
        line = raw.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue  # "event:" names and blank separators; the type is in the data.
        event = json.loads(line[len("data:") :])
        kind = event.get("type")
        if kind == "message_start":
            start = _as_dict(event.get("message"))
            message.update({k: v for k, v in start.items() if k not in {"content", "usage"}})
            message["usage"].update(_as_dict(start.get("usage")))
        elif kind == "content_block_start":
            blocks[int(event.get("index", len(blocks)))] = dict(
                _as_dict(event.get("content_block"))
            )
        elif kind == "content_block_delta":
            delta = _as_dict(event.get("delta"))
            block = blocks.setdefault(int(event.get("index", 0)), {"type": "text"})
            if delta.get("type") == "text_delta":
                block["text"] = str(block.get("text") or "") + str(delta.get("text") or "")
        elif kind == "message_delta":
            message.update(_as_dict(event.get("delta")))
            message["usage"].update(_as_dict(event.get("usage")))
        elif kind == "error":
            error = _as_dict(event.get("error"))
            status = {"overloaded_error": 529, "api_error": 500}.get(str(error.get("type")))
            raise APIError(f"Anthropic stream error: {error}", status=status)
    message["content"] = [blocks[index] for index in sorted(blocks)]
    return message


def _read_jsonl(response: Any) -> dict[str, Any]:
    lines = response.read().decode("utf-8").splitlines()
    return {"results": [json.loads(line) for line in lines if line.strip()]}


def extract_anthropic_text(data: dict[str, Any]) -> str:
    chunks: list[str] = []
    for block in data.get("content", []):
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            text = block.get("text")
            if isinstance(text, str):
                chunks.append(text.strip())
    if chunks:
        return "\n".join(chunks).strip()
    # No text block: most often the model exhausted max_tokens on thinking.
    # Return empty so the run continues; scoring will register a 0 for this
    # item rather than aborting the whole benchmark.
    return ""


class OpenAIResponsesBackend(BaseBackend):
    name = "openai-responses"

    def __init__(self, model_id: str, *, config: GenerationConfig):
        self.model_id = model_id
        self.config = config
        self.base_url = (
            config.base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is required for the openai-responses backend")

    def generate(self, record: DatasetRecord) -> str:
        payload: dict[str, Any] = {
            "model": self.model_id,
            "input": chat_messages(record),
            "max_output_tokens": self.config.max_new_tokens,
        }
        if self.config.reasoning_effort:
            payload["reasoning"] = {"effort": self.config.reasoning_effort}
        request = urllib.request.Request(
            f"{self.base_url}/responses",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        data = post_json(request, timeout=300)
        return extract_response_text(data)


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_APP_URL = "https://github.com/heyparsadev/persian-llm-eval"
OPENROUTER_APP_TITLE = "persian-llm-eval"


class OpenRouterUpstreamError(APIError):
    """OpenRouter answered 200 but the routed provider failed; worth retrying."""


class OpenRouterBackend(BaseBackend):
    """Any model behind OpenRouter's OpenAI-compatible Chat Completions API.

    One ``OPENROUTER_API_KEY`` reaches every provider. Reasoning uses
    OpenRouter's unified ``reasoning`` parameter: ``--reasoning-effort`` maps
    to ``effort`` and ``--thinking-budget-tokens`` to an explicit budget.
    Reasoning tokens share ``max_tokens`` with the answer, so an effort-scaled
    headroom is added on top of ``--max-new-tokens`` (same idea as the
    Anthropic backend). Token usage, cost, and the serving provider are
    returned as call metadata.
    """

    name = "openrouter"

    def __init__(self, model_id: str, *, config: GenerationConfig):
        self.model_id = model_id
        self.config = config
        self.base_url = (
            config.base_url or os.getenv("OPENROUTER_BASE_URL") or OPENROUTER_BASE_URL
        ).rstrip("/")
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is required for the openrouter backend")
        self.api_key: str = api_key

    def build_payload(self, record: DatasetRecord) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model_id,
            "messages": chat_messages(record),
            "max_tokens": self.config.max_new_tokens + self._reasoning_headroom(),
        }
        reasoning = self._reasoning()
        if reasoning is not None:
            payload["reasoning"] = reasoning
        if not self._reasoning_headroom():
            payload["temperature"] = self.config.temperature
        provider: dict[str, Any] = {}
        if self.config.provider_order:
            provider["order"] = list(self.config.provider_order)
            provider["allow_fallbacks"] = self.config.allow_fallbacks
        if self.config.data_collection:
            provider["data_collection"] = self.config.data_collection
        if provider:
            payload["provider"] = provider
        return payload

    def _reasoning(self) -> dict[str, Any] | None:
        if self.config.thinking_budget_tokens:
            return {"max_tokens": self.config.thinking_budget_tokens, "exclude": True}
        effort = self.config.reasoning_effort
        if not effort:
            return None
        if effort == "none":
            return {"effort": "none"}
        return {"effort": effort, "exclude": True}

    def _reasoning_headroom(self) -> int:
        if self.config.thinking_budget_tokens:
            return self.config.thinking_budget_tokens
        effort = self.config.reasoning_effort
        if not effort or effort == "none":
            return 0
        return {
            "minimal": 2048,
            "low": 4096,
            "medium": 8192,
            "high": 16384,
            "xhigh": 32768,
            "max": 65536,
        }.get(effort, 8192)

    def generate(self, record: DatasetRecord) -> str:
        return self.generate_with_meta(record)[0]

    def generate_with_meta(self, record: DatasetRecord) -> tuple[str, dict[str, Any]]:
        body = json.dumps(self.build_payload(record)).encode("utf-8")
        for attempt in range(3):
            request = urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=body,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": OPENROUTER_APP_URL,
                    "X-Title": OPENROUTER_APP_TITLE,
                },
                method="POST",
            )
            started = time.monotonic()
            data = post_json(request, timeout=600, provider="OpenRouter", attempts=6)
            try:
                text = extract_openrouter_text(data)
            except OpenRouterUpstreamError:
                if attempt == 2:
                    raise
                time.sleep(2 ** (attempt + 1))
                continue
            meta = openrouter_call_meta(data)
            meta["latency_s"] = round(time.monotonic() - started, 3)
            return text, meta
        raise RuntimeError("unreachable")


def extract_openrouter_text(data: dict[str, Any]) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise OpenRouterUpstreamError(f"OpenRouter response had no choices: {data.get('error')}")
    choice = choices[0]
    if choice.get("error") or choice.get("finish_reason") == "error":
        raise OpenRouterUpstreamError(f"OpenRouter upstream error: {choice.get('error')}")
    message = choice.get("message") or {}
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "\n".join(
            part["text"]
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    if not isinstance(content, str):
        # Typically the whole budget went to reasoning (finish_reason=length).
        # Return empty so the item scores 0 instead of aborting the run.
        return ""
    return content.strip()


def openrouter_call_meta(data: dict[str, Any]) -> dict[str, Any]:
    usage = _as_dict(data.get("usage"))
    details = _as_dict(usage.get("completion_tokens_details"))
    choices = data.get("choices")
    choice = _as_dict(choices[0]) if isinstance(choices, list) and choices else {}
    meta = {
        "provider": data.get("provider"),
        "served_model": data.get("model"),
        "finish_reason": choice.get("finish_reason"),
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "reasoning_tokens": details.get("reasoning_tokens"),
        "cost_usd": usage.get("cost"),
    }
    return {key: value for key, value in meta.items() if value is not None}


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def normalize_anthropic_messages_url(base_url: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith("/v1/messages"):
        return base
    if base.endswith("/v1"):
        return f"{base}/messages"
    return f"{base}/v1/messages"


def post_json(
    request: urllib.request.Request,
    *,
    timeout: int,
    provider: str = "OpenAI",
    attempts: int = 4,
    reader: Callable[[Any], dict[str, Any]] | None = None,
    retry_network_errors: bool = True,
) -> dict[str, Any]:
    """Send ``request`` and decode the JSON reply (or let ``reader`` parse the response).

    Rate limits, overload, and server errors are retried with backoff; so are
    network errors unless ``retry_network_errors`` is False, for requests that
    must not run twice.
    """

    retry_statuses = {408, 409, 429, 500, 502, 503, 504, 529}
    last_error: Exception | None = None
    for attempt in range(attempts):
        delay = float(2**attempt)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if reader is not None:
                    return reader(response)
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code not in retry_statuses or attempt == attempts - 1:
                detail = exc.read().decode("utf-8", errors="replace")
                raise APIError(
                    f"{provider} API error {exc.code}: {detail}", status=exc.code
                ) from exc
            delay = max(delay, _retry_after_seconds(exc))
        except APIError as exc:
            # Raised by a reader, e.g. an overloaded error in the middle of a stream.
            last_error = exc
            if exc.status not in retry_statuses or attempt == attempts - 1:
                raise
        except (
            urllib.error.URLError,
            http.client.RemoteDisconnected,
            http.client.IncompleteRead,
            ConnectionError,
            TimeoutError,
        ) as exc:
            last_error = exc
            if not retry_network_errors or attempt == attempts - 1:
                raise APIError(f"{provider} API request failed: {exc}") from exc
        time.sleep(delay)
    raise APIError(f"{provider} API request failed: {last_error}")


def _retry_after_seconds(exc: urllib.error.HTTPError) -> float:
    """Honour a numeric Retry-After header on 429/503, capped at one minute."""

    value = exc.headers.get("Retry-After") if exc.headers else None
    try:
        return min(60.0, max(0.0, float(value))) if value else 0.0
    except ValueError:
        return 0.0


def extract_response_text(data: dict[str, Any]) -> str:
    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    chunks: list[str] = []
    for item in data.get("output", []):
        if not isinstance(item, dict):
            continue
        for content in item.get("content", []):
            if not isinstance(content, dict):
                continue
            text = content.get("text")
            if isinstance(text, str):
                chunks.append(text)
    if chunks:
        return "\n".join(chunks).strip()
    raise RuntimeError("Responses API response did not include output text")


def create_backend(
    backend_name: str,
    model_id: str,
    *,
    revision: str | None,
    config: GenerationConfig,
) -> BaseBackend:
    if backend_name == "mock":
        return MockBackend()
    if backend_name == "hf":
        return HFBackend(model_id, revision=revision, config=config)
    if backend_name == "openai-compatible":
        return OpenAICompatibleBackend(model_id, config=config)
    if backend_name == "openai-responses":
        return OpenAIResponsesBackend(model_id, config=config)
    if backend_name == "anthropic":
        return AnthropicBackend(model_id, config=config)
    if backend_name == "openrouter":
        return OpenRouterBackend(model_id, config=config)
    raise ValueError(f"Unsupported backend: {backend_name}")

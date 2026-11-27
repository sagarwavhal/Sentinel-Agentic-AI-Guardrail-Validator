"""Qualcomm Cloud AI Playground / AI Inference Suite provider (OpenAI-compatible API)."""
from __future__ import annotations

import json
import os
import re
import time
from typing import Any

from openai import OpenAI

from guardrail.llm.base import LLMUnavailable


def extract_json(text: str) -> dict:
    """Tolerate code fences or stray text around a JSON object. Raise LLMUnavailable on failure."""
    if not text or not isinstance(text, str):
        raise LLMUnavailable("Empty or non-string response from LLM")
    
    clean = text.strip()
    # Strip markdown code fences if wrapped
    if clean.startswith("```"):
        clean = re.sub(r"^```(?:json)?\s*", "", clean, flags=re.IGNORECASE)
        clean = re.sub(r"\s*```$", "", clean)
        clean = clean.strip()
    
    try:
        data = json.loads(clean)
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, TypeError):
        pass

    # Fallback: search for outermost JSON object { ... }
    m = re.search(r"\{.*\}", clean, flags=re.DOTALL)
    if m:
        try:
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except Exception:
            pass

    # Fallback: parse key-value lines (e.g. injection: false\nconfidence: 0.9)
    kv_pairs = re.findall(r"^([a-zA-Z_]+)\s*:\s*(.*)$", clean, flags=re.MULTILINE)
    if kv_pairs:
        parsed: dict[str, Any] = {}
        for k, v in kv_pairs:
            key = k.lower().strip()
            val = v.strip().strip("\"'")
            if val.lower() == "true":
                parsed[key] = True
            elif val.lower() == "false":
                parsed[key] = False
            else:
                try:
                    parsed[key] = float(val) if "." in val else int(val)
                except ValueError:
                    parsed[key] = val
        if len(parsed) >= 2:
            return parsed

    raise LLMUnavailable(f"Failed to extract JSON object from response: {text[:150]}")


import threading
import httpx

_thread_local = threading.local()


class QualcommLLM:
    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 2,
    ):
        self.base_url = (base_url or os.environ.get("QUALCOMM_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("QUALCOMM_API_KEY", "")
        self.model = model or os.environ.get("QUALCOMM_MODEL", "Llama-3.3-70B")
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)

    def _get_client(self) -> OpenAI:
        if not self.base_url or not self.api_key:
            raise LLMUnavailable("QUALCOMM_BASE_URL and QUALCOMM_API_KEY are required")
        client = getattr(_thread_local, "client", None)
        if client is None:
            client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_key,
                timeout=self.timeout,
                max_retries=self.max_retries,
            )
            _thread_local.client = client
        return client

    def ping(self) -> bool:
        """Call the Models endpoint; return bool, never raise."""
        try:
            client = self._get_client()
            client.models.list()
            return True
        except Exception:
            # Fallback to direct httpx ping
            try:
                url = f"{self.base_url}/models"
                headers = {"Authorization": f"Bearer {self.api_key}"}
                r = httpx.get(url, headers=headers, timeout=10.0)
                return r.status_code == 200
            except Exception:
                return False

    def _httpx_chat_fallback(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> str:
        """Fallback to direct httpx request matching Qualcomm/OpenAI spec."""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": 0,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"] or ""

    def chat_text(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> str:
        """Execute chat completion and return response text with retries."""
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                client = self._get_client()
                kwargs: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": 0}
                if max_tokens is not None:
                    kwargs["max_tokens"] = max_tokens
                response = client.chat.completions.create(**kwargs)
                return response.choices[0].message.content or ""
            except Exception as e:
                last_err = e
                # Try httpx fallback before sleeping
                try:
                    return self._httpx_chat_fallback(messages, max_tokens)
                except Exception as fb_err:
                    last_err = fb_err
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
        raise LLMUnavailable(f"Qualcomm chat_text failed after {self.max_retries} retries: {last_err}") from last_err

    def chat_json(self, system: str, user: str) -> dict:
        """Execute chat completion with temperature=0, strip fences, parse JSON, raise LLMUnavailable on failure."""
        last_err: Exception | None = None
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        for attempt in range(self.max_retries + 1):
            try:
                client = self._get_client()
                response = client.chat.completions.create(
                    model=self.model,
                    temperature=0,
                    messages=messages,
                )
                content = response.choices[0].message.content or ""
                return extract_json(content)
            except Exception as e:
                last_err = e
                # Try httpx fallback before retrying
                try:
                    content = self._httpx_chat_fallback(messages)
                    return extract_json(content)
                except Exception as fb_err:
                    last_err = fb_err
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
        raise LLMUnavailable(f"Qualcomm chat_json failed after {self.max_retries} retries: {last_err}") from last_err

    def complete_json(self, system: str, user: str) -> dict:
        """Backward-compatible alias for chat_json."""
        return self.chat_json(system, user)


# Alias for backward compatibility
QualcommProvider = QualcommLLM

"""Optional LLM providers for Raven.

The deterministic policy brain drives decisions and the benchmark; an LLM is optional
and only used to write a richer answer in the analyst copilot.

Providers:
  template    no external call — extractive answer built from Meko evidence (default)
  claude-cli  the locally installed Claude Code CLI (`claude -p --output-format json`)
  openai      any OpenAI-compatible /chat/completions endpoint (OPENAI_API_KEY)
"""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass

import httpx

from . import config


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


class Provider:
    name = "template"
    model = ""

    def complete(self, system: str, prompt: str, timeout: float = 90.0) -> LLMResult:  # pragma: no cover
        raise NotImplementedError


class TemplateProvider(Provider):
    name = "template"
    model = "extractive"

    def complete(self, system: str, prompt: str, timeout: float = 90.0) -> LLMResult:
        return LLMResult(text="", provider=self.name, model=self.model, error="template provider has no model")


class ClaudeCliProvider(Provider):
    name = "claude-cli"

    def __init__(self, cmd: str = "claude", model: str = ""):
        self.cmd = cmd
        self.model = model or "claude-code"

    def available(self) -> bool:
        return bool(shutil.which(self.cmd))

    def complete(self, system: str, prompt: str, timeout: float = 120.0) -> LLMResult:
        args = [self.cmd, "-p", "--output-format", "json"]
        if self.model and self.model != "claude-code":
            args += ["--model", self.model]
        if system:
            args += ["--append-system-prompt", system]
        try:
            proc = subprocess.run(
                args,
                input=prompt,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            return LLMResult(text="", provider=self.name, model=self.model, error=str(e))
        if proc.returncode != 0:
            return LLMResult(text="", provider=self.name, model=self.model, error=(proc.stderr or "claude failed")[:300])
        try:
            raw = json.loads(proc.stdout)
            usage = raw.get("usage") or {}
            text = raw.get("result") or ""
            return LLMResult(
                text=text.strip(),
                provider=self.name,
                model=str(raw.get("model") or self.model),
                input_tokens=int(usage.get("input_tokens") or 0),
                output_tokens=int(usage.get("output_tokens") or 0),
            )
        except (json.JSONDecodeError, TypeError):
            text = proc.stdout.strip()
            return LLMResult(text=text[:4000], provider=self.name, model=self.model)


class OpenAICompatProvider(Provider):
    name = "openai"

    def __init__(self, api_key: str, base_url: str, model: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def complete(self, system: str, prompt: str, timeout: float = 90.0) -> LLMResult:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        try:
            r = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "messages": messages, "temperature": 0.1},
                timeout=timeout,
            )
            r.raise_for_status()
            data = r.json()
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
            usage = data.get("usage") or {}
            return LLMResult(
                text=text.strip(),
                provider=self.name,
                model=self.model,
                input_tokens=int(usage.get("prompt_tokens") or 0),
                output_tokens=int(usage.get("completion_tokens") or 0),
            )
        except Exception as e:  # noqa: BLE001 - surfaced in the answer metadata
            return LLMResult(text="", provider=self.name, model=self.model, error=str(e)[:300])


def get_provider(settings: config.Settings) -> Provider:
    choice = (settings.llm_provider or "auto").strip().lower()
    if choice in ("none", "off", "template", "0", "false"):
        return TemplateProvider()
    if choice in ("claude", "claude-cli", "auto"):
        if shutil.which(settings.claude_cmd):
            return ClaudeCliProvider(settings.claude_cmd, settings.llm_model)
        if choice != "auto":
            return TemplateProvider()
    if choice in ("openai", "openai-compatible", "auto") and settings.openai_api_key:
        return OpenAICompatProvider(settings.openai_api_key, settings.openai_base_url, settings.openai_model)
    return TemplateProvider()

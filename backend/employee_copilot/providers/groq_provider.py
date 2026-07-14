import json
import urllib.error
import urllib.request

from django.conf import settings

from .base_provider import AIProviderUnavailable, AIResponse, BaseAIProvider


class GroqProvider(BaseAIProvider):
    provider_name = "groq"

    def __init__(self):
        self.api_key = getattr(settings, "GROQ_API_KEY", "")
        self.base_url = getattr(settings, "GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
        self.model = getattr(settings, "AI_MODEL", "llama-3.1-8b-instant")
        self.timeout = getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 45)
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")

    def _request(self, messages, stream=False):
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "stream": stream,
                "temperature": 0.2,
                "max_tokens": 1600,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "Employee360-Copilot/1.0",
            },
            method="POST",
        )
        return urllib.request.urlopen(request, timeout=self.timeout)

    def complete(self, messages):
        try:
            with self._request(messages, stream=False) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AIProviderUnavailable("AI provider is temporarily unavailable.") from exc

        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        usage = data.get("usage") or {}
        usage.update({"model": data.get("model", self.model)})
        return AIResponse(content=message.get("content", ""), token_usage=usage)

    def stream(self, messages):
        try:
            with self._request(messages, stream=True) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_text = line.removeprefix("data:").strip()
                    if data_text == "[DONE]":
                        break
                    data = json.loads(data_text)
                    delta = ((data.get("choices") or [{}])[0].get("delta") or {})
                    chunk = delta.get("content", "")
                    if chunk:
                        yield chunk
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AIProviderUnavailable("AI provider is temporarily unavailable.") from exc

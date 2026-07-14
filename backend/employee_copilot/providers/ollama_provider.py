import json
import urllib.error
import urllib.request

from django.conf import settings

from .base_provider import AIProviderUnavailable, AIResponse, BaseAIProvider


class OllamaProvider(BaseAIProvider):
    provider_name = "ollama"

    def __init__(self):
        self.base_url = getattr(settings, "OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
        self.model = getattr(settings, "AI_MODEL", "qwen2.5:7b")
        self.timeout = getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 45)

    def _request(self, messages, stream=False):
        payload = json.dumps({"model": self.model, "messages": messages, "stream": stream}).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        return urllib.request.urlopen(request, timeout=self.timeout)

    def complete(self, messages):
        try:
            with self._request(messages, stream=False) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AIProviderUnavailable("AI provider is temporarily unavailable.") from exc
        usage = {
            "prompt_eval_count": data.get("prompt_eval_count"),
            "eval_count": data.get("eval_count"),
            "model": data.get("model", self.model),
        }
        return AIResponse(content=(data.get("message") or {}).get("content", ""), token_usage=usage)

    def stream(self, messages):
        try:
            with self._request(messages, stream=True) as response:
                for line in response:
                    if not line:
                        continue
                    data = json.loads(line.decode("utf-8"))
                    chunk = (data.get("message") or {}).get("content", "")
                    if chunk:
                        yield chunk
                    if data.get("done"):
                        break
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise AIProviderUnavailable("AI provider is temporarily unavailable.") from exc

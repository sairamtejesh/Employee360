from dataclasses import dataclass, field


class AIProviderUnavailable(RuntimeError):
    pass


@dataclass
class AIResponse:
    content: str
    token_usage: dict = field(default_factory=dict)


class BaseAIProvider:
    provider_name = "base"

    def complete(self, messages):
        raise NotImplementedError

    def stream(self, messages):
        response = self.complete(messages)
        yield response.content

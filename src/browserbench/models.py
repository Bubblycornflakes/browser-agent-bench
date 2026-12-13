"""Model clients. Each returns (text, tokens_used). No key is needed for Ollama; hosted endpoints are optional."""
import json
import os
import urllib.request


def _post(url, body, headers=None, timeout=300):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class OllamaClient:
    def __init__(self, model, seed=0, temperature=0.2, host="http://127.0.0.1:11434"):
        self.model, self.seed, self.temperature, self.host = model, seed, temperature, host

    def complete(self, messages):
        out = _post(self.host + "/api/chat", dict(model=self.model, messages=messages, stream=False, think=False, format="json",
                    options=dict(temperature=self.temperature, seed=self.seed, num_ctx=8192, num_predict=200)))
        return out["message"]["content"], out.get("prompt_eval_count", 0) + out.get("eval_count", 0)


class OpenAICompatibleClient:
    """Any server with an OpenAI style /chat/completions route. Base URL and key come from the environment and are never stored."""
    def __init__(self, model, seed=0, temperature=0.2):
        self.model, self.seed, self.temperature = model, seed, temperature
        self.base = os.environ["OPENAI_BASE_URL"].rstrip("/")
        self.key = os.environ.get("OPENAI_API_KEY", "")

    def complete(self, messages):
        out = _post(self.base + "/chat/completions", dict(model=self.model, messages=messages, temperature=self.temperature,
                    seed=self.seed, max_tokens=200), {"Authorization": f"Bearer {self.key}"} if self.key else {})
        return out["choices"][0]["message"]["content"], out.get("usage", {}).get("total_tokens", 0)


class ScriptedClient:
    """Replays fixed replies; used by tests and CI."""
    def __init__(self, replies):
        self.replies, self.model = list(replies), "scripted"

    def complete(self, messages):
        return (self.replies.pop(0) if self.replies else '{"action": "give_up", "reason": "script ended"}'), 0

"""OpenAI-compatible teacher adapters using only Python's standard library."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class Teacher:
    id: str
    name: str
    dashboard_name: str
    base_url: str
    model: str
    api_key: str

    @property
    def configured(self) -> bool:
        # Hosted providers require their own API key. A self-hosted StarCoder
        # endpoint may be configured without authentication.
        credentials_ok = bool(self.api_key) or self.id == "starcoder"
        return bool(self.base_url and self.model and credentials_ok)

    def complete(self, prompt: str, max_tokens: int = 1200) -> str:
        if not self.configured:
            raise RuntimeError("Enseignant non configuré.")
        url = self.base_url.rstrip("/")
        if not url.endswith("/chat/completions"):
            url += "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": (
                    "You are a programming teacher helping train THE CODE. "
                    "Return correct, safe, maintainable code. Explain assumptions "
                    "briefly and include tests when useful. Never claim tests ran "
                    "unless you actually ran them."
                )},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"API HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"Connexion API impossible : {exc}") from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Réponse API au format inattendu.") from exc
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("Le modèle a renvoyé une réponse vide.")
        return content.strip()


def load_teachers() -> list[Teacher]:
    # Public endpoints and model IDs are prefilled. No provider is considered
    # configured until the required credentials (or a self-hosted StarCoder
    # endpoint) are supplied. These defaults are not connection guarantees.
    definitions = [
        ("qwen", "Qwen", "Qwen",
         "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
         "qwen3-coder-plus"),
        ("deepseek", "DeepSeek", "DeepSeek",
         "https://api.deepseek.com",
         "deepseek-v4-flash"),
        ("starcoder", "StarCoder", "StarCoder",
         "",
         "bigcode/starcoder2-15b-instruct-v0.1"),
        ("nemotron", "NVIDIA Nemotron", "Nemotron",
         "https://integrate.api.nvidia.com/v1",
         "nvidia/nemotron-3.5-lightning-30b-a3b"),
        ("gemini", "Gemini", "Gemini",
         "https://generativelanguage.googleapis.com/v1beta/openai",
         "gemini-flash-latest"),
    ]
    teachers = []
    for key, name, dashboard_name, default_url, default_model in definitions:
        prefix = "TEACHER_" + key.upper()
        teachers.append(Teacher(
            id=key,
            name=name,
            dashboard_name=dashboard_name,
            base_url=os.getenv(prefix + "_BASE_URL", default_url).strip(),
            model=os.getenv(prefix + "_MODEL", default_model).strip(),
            api_key=os.getenv(prefix + "_API_KEY", "").strip(),
        ))
    return teachers

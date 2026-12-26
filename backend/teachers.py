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
        return bool(self.base_url and self.model)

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
    definitions = [
        ("qwen", "Qwen", "Qwen"),
        ("deepseek", "DeepSeek", "DeepSeek"),
        ("starcoder", "StarCoder", "StarCoder"),
        ("nemotron", "NVIDIA Nemotron", "Nemotron"),
        ("gemini", "Gemini", "Gemini"),
    ]
    teachers = []
    for key, name, dashboard_name in definitions:
        prefix = "TEACHER_" + key.upper()
        teachers.append(Teacher(
            id=key,
            name=name,
            dashboard_name=dashboard_name,
            base_url=os.getenv(prefix + "_BASE_URL", "").strip(),
            model=os.getenv(prefix + "_MODEL", "").strip(),
            api_key=os.getenv(prefix + "_API_KEY", "").strip(),
        ))
    return teachers

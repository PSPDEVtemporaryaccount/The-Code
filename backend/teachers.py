from __future__ import annotations

import os
from dataclasses import dataclass

import httpx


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

    async def complete(self, prompt: str, max_tokens: int = 1200) -> str:
        if not self.configured:
            raise RuntimeError("Enseignant non configuré.")
        url = self.base_url.rstrip("/")
        if not url.endswith("/chat/completions"):
            url += "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a programming teacher helping train THE CODE. "
                        "Return correct, safe, maintainable code. Explain assumptions "
                        "briefly and include tests when useful. Never claim tests ran "
                        "unless you actually ran them."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        timeout = httpx.Timeout(120.0, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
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
    teachers: list[Teacher] = []
    for key, name, dashboard_name in definitions:
        prefix = "TEACHER_" + key.upper()
        teachers.append(
            Teacher(
                id=key,
                name=name,
                dashboard_name=dashboard_name,
                base_url=os.getenv(prefix + "_BASE_URL", "").strip(),
                model=os.getenv(prefix + "_MODEL", "").strip(),
                api_key=os.getenv(prefix + "_API_KEY", "").strip(),
            )
        )
    return teachers

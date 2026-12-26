"""Android bridge for configuring teacher models and collecting reviewed training examples."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

import app as backend

TEACHER_IDS = {"qwen", "deepseek", "starcoder", "nemotron", "gemini"}


def initialize(data_dir: str) -> str:
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    backend.DATA_DIR = root
    backend.INBOX_FILE = root / "inbox.jsonl"
    backend.APPROVED_FILE = root / "approved.jsonl"
    return health_json()


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False)


def health_json() -> str:
    configured = sum(1 for teacher in backend.load_teachers() if teacher.configured)
    return _json({
        "ok": True,
        "service": "THE CODE Android Engine",
        "version": backend.VERSION,
        "configured_teachers": configured,
    })


def stats_json() -> str:
    return _json({
        "collected": backend.count_lines(backend.INBOX_FILE),
        "approved": backend.count_lines(backend.APPROVED_FILE),
    })


def teachers_json() -> str:
    return _json({
        "teachers": [
            {
                "id": teacher.id,
                "name": teacher.name,
                "model": teacher.model,
                "base_url": teacher.base_url,
                "status": (
                    "configured" if teacher.configured
                    else "needs_key" if teacher.base_url and teacher.model
                    else "needs_endpoint"
                ),
            }
            for teacher in backend.load_teachers()
        ]
    })


def configure_teacher_json(teacher_id: str, base_url: str, model: str, api_key: str) -> str:
    if teacher_id not in TEACHER_IDS:
        return _json({"ok": False, "error": "Enseignant inconnu."})
    base_url = (base_url or "").strip().rstrip("/")
    model = (model or "").strip()
    api_key = (api_key or "").strip()
    prefix = "TEACHER_" + teacher_id.upper()

    if base_url and not re.match(r"^https://[^\s/]+(?:/[^\s]*)?$", base_url):
        return _json({"ok": False, "error": "L'URL doit être une adresse HTTPS valide."})
    if bool(base_url) != bool(model):
        return _json({"ok": False, "error": "Renseigne à la fois l'URL HTTPS et le nom du modèle."})

    os.environ[prefix + "_BASE_URL"] = base_url
    os.environ[prefix + "_MODEL"] = model
    os.environ[prefix + "_API_KEY"] = api_key
    return _json({"ok": True, "teacher": teacher_id})


def test_teacher_json(teacher_id: str) -> str:
    if teacher_id not in TEACHER_IDS:
        return _json({"ok": False, "error": "Enseignant inconnu."})
    teacher = next((item for item in backend.load_teachers() if item.id == teacher_id), None)
    if teacher is None or not teacher.configured:
        return _json({"ok": False, "error": "Enseignant non configuré."})
    try:
        answer = teacher.complete(
            "Reply with exactly: THE CODE connection successful.",
            max_tokens=48,
        )
        return _json({
            "ok": True,
            "teacher": teacher.name,
            "model": teacher.model,
            "preview": answer[:180],
        })
    except Exception as exc:
        return _json({"ok": False, "error": str(exc)[:500]})


def collect_json(prompt: str) -> str:
    result, status = backend.handle_collect({"prompt": prompt})
    return _json({"status": status, "data": result})


def pending_json() -> str:
    rows = []
    if backend.INBOX_FILE.exists():
        with backend.INBOX_FILE.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                    rows.append({
                        "id": item.get("id", ""),
                        "teacher": item.get("teacher_name") or item.get("teacher", "Enseignant"),
                        "model": item.get("model", ""),
                        "prompt": item.get("prompt", ""),
                        "response": item.get("response", ""),
                    })
                except json.JSONDecodeError:
                    continue
    approved = set()
    if backend.APPROVED_FILE.exists():
        with backend.APPROVED_FILE.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    approved.add(json.loads(line).get("id", ""))
                except json.JSONDecodeError:
                    continue
    return _json({"records": [row for row in rows if row["id"] not in approved]})


def approve_json(record_id: str) -> str:
    if not isinstance(record_id, str) or not record_id:
        return _json({"status": 422, "data": {"detail": "Identifiant manquant."}})
    if not backend.INBOX_FILE.exists():
        return _json({"status": 404, "data": {"detail": "Aucune réponse à examiner."}})
    target = None
    with backend.INBOX_FILE.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                item = json.loads(line)
                if item.get("id") == record_id:
                    target = item
                    break
            except json.JSONDecodeError:
                continue
    if target is None:
        return _json({"status": 404, "data": {"detail": "Réponse introuvable."}})
    approved_ids = set()
    if backend.APPROVED_FILE.exists():
        with backend.APPROVED_FILE.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    approved_ids.add(json.loads(line).get("id", ""))
                except json.JSONDecodeError:
                    pass
    if record_id in approved_ids:
        return _json({"status": 409, "data": {"detail": "Déjà approuvée."}})
    fields = ("id", "created_at", "teacher", "model", "prompt", "response")
    backend.append_jsonl(backend.APPROVED_FILE, {key: target[key] for key in fields})
    backend.publish({"type": "log", "agent": "Dataset Builder",
                     "message": "Un exemple a été approuvé manuellement."})
    return _json({"status": 200, "data": {"ok": True, "record_id": record_id}})

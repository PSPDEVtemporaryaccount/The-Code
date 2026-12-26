"""Small JSON bridge between the native Android UI and THE CODE Python backend."""
from __future__ import annotations

import json
from pathlib import Path

import app as backend


def initialize(data_dir: str) -> str:
    root = Path(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    backend.DATA_DIR = root
    backend.INBOX_FILE = root / "inbox.jsonl"
    backend.APPROVED_FILE = root / "approved.jsonl"
    return health_json()


def health_json() -> str:
    configured = sum(1 for teacher in backend.load_teachers() if teacher.configured)
    return json.dumps({
        "ok": True,
        "service": "THE CODE Android Engine",
        "version": backend.VERSION,
        "configured_teachers": configured,
    }, ensure_ascii=False)


def stats_json() -> str:
    return json.dumps({
        "collected": backend.count_lines(backend.INBOX_FILE),
        "approved": backend.count_lines(backend.APPROVED_FILE),
    }, ensure_ascii=False)


def teachers_json() -> str:
    return json.dumps({
        "teachers": [
            {
                "id": teacher.id,
                "name": teacher.name,
                "model": teacher.model if teacher.configured else None,
                "status": "configured" if teacher.configured else "not_configured",
            }
            for teacher in backend.load_teachers()
        ]
    }, ensure_ascii=False)


def collect_json(prompt: str) -> str:
    result, status = backend.handle_collect({"prompt": prompt})
    return json.dumps({"status": status, "data": result}, ensure_ascii=False)


def approve_json(record_id: str) -> str:
    if not isinstance(record_id, str) or not record_id:
        return json.dumps({"status": 422, "data": {"detail": "Identifiant manquant."}})
    if not backend.INBOX_FILE.exists():
        return json.dumps({"status": 404, "data": {"detail": "Aucune réponse à examiner."}})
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
        return json.dumps({"status": 404, "data": {"detail": "Réponse introuvable."}})
    approved_ids = set()
    if backend.APPROVED_FILE.exists():
        with backend.APPROVED_FILE.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    approved_ids.add(json.loads(line).get("id", ""))
                except json.JSONDecodeError:
                    pass
    if record_id in approved_ids:
        return json.dumps({"status": 409, "data": {"detail": "Déjà approuvée."}})
    fields = ("id", "created_at", "teacher", "model", "prompt", "response")
    backend.append_jsonl(backend.APPROVED_FILE, {key: target[key] for key in fields})
    backend.publish({"type": "log", "agent": "Dataset Builder",
                     "message": "Un exemple a été approuvé manuellement."})
    return json.dumps({"status": 200, "data": {"ok": True, "record_id": record_id}})

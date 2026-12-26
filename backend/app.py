from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from teachers import Teacher, load_teachers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
INBOX_FILE = DATA_DIR / "inbox.jsonl"
APPROVED_FILE = DATA_DIR / "approved.jsonl"

app = FastAPI(title="THE CODE Training API", version="0.1.0")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(ROOT / "dashboard" / "index.html")
subscribers: set[asyncio.Queue[dict[str, Any]]] = set()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def publish(event: dict[str, Any]) -> None:
    stale: list[asyncio.Queue[dict[str, Any]]] = []
    for queue in subscribers:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            stale.append(queue)
    for queue in stale:
        subscribers.discard(queue)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n")


def configured_teachers() -> list[Teacher]:
    return load_teachers()


class CollectRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=12000)
    teachers: list[str] | None = None
    max_tokens: int = Field(default=1200, ge=64, le=4096)


class ApproveRequest(BaseModel):
    record_id: str


@app.get("/api/health")
async def health() -> dict[str, Any]:
    teachers = configured_teachers()
    return {
        "ok": True,
        "service": "THE CODE Training API",
        "version": app.version,
        "configured_teachers": sum(1 for item in teachers if item.configured),
        "timestamp": now_iso(),
    }


@app.get("/api/teachers")
async def teachers_status() -> dict[str, Any]:
    return {
        "teachers": [
            {
                "id": item.id,
                "name": item.name,
                "model": item.model if item.configured else None,
                "status": "configured" if item.configured else "not_configured",
                "kind": "openai_compatible_endpoint",
            }
            for item in configured_teachers()
        ],
        "note": "Configured means credentials and endpoint settings exist; it does not mean a live test has passed.",
    }


@app.get("/api/events")
async def events() -> StreamingResponse:
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
    subscribers.add(queue)

    async def stream() -> AsyncIterator[str]:
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=20)
                    yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            subscribers.discard(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def ask_teacher(teacher: Teacher, prompt: str, max_tokens: int) -> dict[str, Any]:
    record_id = str(uuid.uuid4())
    await publish({
        "type": "agent_status",
        "agent": teacher.dashboard_name,
        "status": "working",
        "task": "Répond à une demande de programmation",
        "progress": 10,
    })
    try:
        answer = await teacher.complete(prompt, max_tokens=max_tokens)
        record = {
            "id": record_id,
            "created_at": now_iso(),
            "teacher": teacher.id,
            "teacher_name": teacher.name,
            "model": teacher.model,
            "prompt": prompt,
            "response": answer,
            "review_status": "pending",
        }
        append_jsonl(INBOX_FILE, record)
        await publish({
            "type": "agent_status",
            "agent": teacher.dashboard_name,
            "status": "completed",
            "task": "Réponse reçue — en attente de vérification",
            "progress": 100,
        })
        await publish({
            "type": "log",
            "agent": teacher.name,
            "message": "Réponse reçue et enregistrée dans data/inbox.jsonl.",
        })
        return {"ok": True, "record_id": record_id, "teacher": teacher.id, "model": teacher.model, "response": answer}
    except Exception as exc:
        await publish({
            "type": "agent_status",
            "agent": teacher.dashboard_name,
            "status": "error",
            "task": "Échec de connexion : " + str(exc)[:180],
            "progress": 0,
        })
        return {"ok": False, "teacher": teacher.id, "error": str(exc)[:500]}


@app.post("/api/collect")
async def collect(request: CollectRequest) -> dict[str, Any]:
    available = [item for item in configured_teachers() if item.configured]
    if request.teachers:
        wanted = set(request.teachers)
        available = [item for item in available if item.id in wanted]
    if not available:
        raise HTTPException(
            status_code=503,
            detail="Aucun enseignant configuré. Ajoute les URL, noms de modèles et clés dans les variables d'environnement du serveur.",
        )

    await publish({
        "type": "log",
        "agent": "Orchestrateur",
        "message": f"Nouvelle tâche envoyée à {len(available)} enseignant(s).",
    })
    results = await asyncio.gather(
        *(ask_teacher(item, request.prompt, request.max_tokens) for item in available)
    )
    success_count = sum(1 for item in results if item["ok"])
    await publish({
        "type": "log",
        "agent": "Orchestrateur",
        "message": f"Collecte terminée : {success_count}/{len(results)} réponse(s) reçue(s).",
    })
    return {"requested": len(results), "received": success_count, "results": results}


@app.post("/api/approve")
async def approve(request: ApproveRequest) -> dict[str, Any]:
    if not INBOX_FILE.exists():
        raise HTTPException(status_code=404, detail="Aucune réponse à examiner.")
    target: dict[str, Any] | None = None
    with INBOX_FILE.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            if item.get("id") == request.record_id:
                target = item
                break
    if target is None:
        raise HTTPException(status_code=404, detail="Identifiant de réponse introuvable.")

    already_approved: set[str] = set()
    if APPROVED_FILE.exists():
        with APPROVED_FILE.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    already_approved.add(json.loads(line).get("id", ""))
                except json.JSONDecodeError:
                    continue
    if request.record_id in already_approved:
        raise HTTPException(status_code=409, detail="Cette réponse est déjà approuvée.")

    append_jsonl(APPROVED_FILE, {
        "id": target["id"],
        "created_at": target["created_at"],
        "teacher": target["teacher"],
        "model": target["model"],
        "prompt": target["prompt"],
        "response": target["response"],
    })
    await publish({
        "type": "log",
        "agent": "Dataset Builder",
        "message": "Un exemple a été approuvé manuellement pour le dataset.",
    })
    return {"ok": True, "record_id": request.record_id, "saved_to": "data/approved.jsonl"}


@app.get("/api/dataset/stats")
async def dataset_stats() -> dict[str, int]:
    def count_lines(path: Path) -> int:
        if not path.exists():
            return 0
        with path.open("r", encoding="utf-8") as handle:
            return sum(1 for line in handle if line.strip())

    return {"collected": count_lines(INBOX_FILE), "approved": count_lines(APPROVED_FILE)}

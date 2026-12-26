"""THE CODE backend — Android/Pydroid-compatible, Python standard library only."""
from __future__ import annotations

import json
import queue
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from teachers import load_teachers

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
INBOX_FILE = DATA_DIR / "inbox.jsonl"
APPROVED_FILE = DATA_DIR / "approved.jsonl"
VERSION = "0.1.0"
subscribers = set()
subscribers_lock = threading.Lock()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def publish(event):
    with subscribers_lock:
        targets = list(subscribers)
    for q in targets:
        try:
            q.put_nowait(event)
        except queue.Full:
            pass


def append_jsonl(path, value):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False) + "\n")


def count_lines(path):
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def error(detail, status):
    return {"detail": detail}, status


def handle_collect(body):
    prompt = body.get("prompt", "")
    if not isinstance(prompt, str) or not 8 <= len(prompt.strip()) <= 12000:
        return error("Le prompt doit contenir entre 8 et 12000 caractères.", 422)
    try:
        max_tokens = int(body.get("max_tokens", 1200))
    except (TypeError, ValueError):
        return error("max_tokens invalide.", 422)
    if not 64 <= max_tokens <= 4096:
        return error("max_tokens doit être compris entre 64 et 4096.", 422)

    available = [t for t in load_teachers() if t.configured]
    selected = body.get("teachers")
    if isinstance(selected, list) and selected:
        wanted = set(selected)
        available = [t for t in available if t.id in wanted]
    if not available:
        return error("Aucun enseignant configuré. Configure les variables TEACHER_* du serveur.", 503)

    publish({"type": "log", "agent": "Orchestrateur",
             "message": f"Nouvelle tâche envoyée à {len(available)} enseignant(s)."})
    def ask(teacher):
        record_id = str(uuid.uuid4())
        publish({"type": "agent_status", "agent": teacher.dashboard_name,
                 "status": "working", "task": "Répond à une demande de programmation",
                 "progress": 10})
        try:
            answer = teacher.complete(prompt, max_tokens=max_tokens)
            record = {"id": record_id, "created_at": now_iso(), "teacher": teacher.id,
                      "teacher_name": teacher.name, "model": teacher.model, "prompt": prompt,
                      "response": answer, "review_status": "pending"}
            append_jsonl(INBOX_FILE, record)
            publish({"type": "agent_status", "agent": teacher.dashboard_name,
                     "status": "completed", "task": "Réponse reçue — en attente de vérification",
                     "progress": 100})
            publish({"type": "log", "agent": teacher.name,
                     "message": "Réponse reçue et enregistrée dans data/inbox.jsonl."})
            return {"ok": True, "record_id": record_id, "teacher": teacher.id,
                    "model": teacher.model, "response": answer}
        except Exception as exc:
            publish({"type": "agent_status", "agent": teacher.dashboard_name,
                     "status": "error", "task": "Échec de connexion : " + str(exc)[:180],
                     "progress": 0})
            return {"ok": False, "teacher": teacher.id, "error": str(exc)[:500]}

    with ThreadPoolExecutor(max_workers=min(5, len(available))) as pool:
        results = list(pool.map(ask, available))
    received = sum(1 for item in results if item["ok"])
    publish({"type": "log", "agent": "Orchestrateur",
             "message": f"Collecte terminée : {received}/{len(results)} réponse(s) reçue(s)."})
    return {"requested": len(results), "received": received, "results": results}, 200


class Handler(BaseHTTPRequestHandler):
    server_version = "TheCodeAndroid/0.1"

    def log_message(self, fmt, *args):
        print("[THE CODE] " + (fmt % args))

    def send_json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/":
            file_path = ROOT / "dashboard" / "index.html"
            if not file_path.is_file():
                return self.send_json({"detail": "Dashboard introuvable."}, 404)
            raw = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path == "/api/health":
            configured = sum(1 for t in load_teachers() if t.configured)
            return self.send_json({"ok": True, "service": "THE CODE Training API",
                                   "version": VERSION, "configured_teachers": configured,
                                   "timestamp": now_iso()})
        if path == "/api/teachers":
            teachers = load_teachers()
            return self.send_json({"teachers": [
                {"id": t.id, "name": t.name, "model": t.model if t.configured else None,
                 "status": "configured" if t.configured else "not_configured",
                 "kind": "openai_compatible_endpoint"} for t in teachers],
                "note": "Configured means settings exist; it does not mean a live test has passed."})
        if path == "/api/dataset/stats":
            return self.send_json({"collected": count_lines(INBOX_FILE),
                                   "approved": count_lines(APPROVED_FILE)})
        if path == "/api/events":
            q = queue.Queue(maxsize=100)
            with subscribers_lock:
                subscribers.add(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                self.wfile.write(b"event: connected\ndata: {}\n\n")
                self.wfile.flush()
                while True:
                    try:
                        event = q.get(timeout=18)
                        payload = ("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode("utf-8")
                    except queue.Empty:
                        payload = b": keep-alive\n\n"
                    self.wfile.write(payload)
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                with subscribers_lock:
                    subscribers.discard(q)
            return
        return self.send_json({"detail": "Route introuvable."}, 404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 1024 * 1024:
                return self.send_json({"detail": "Requête trop volumineuse."}, 413)
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError("JSON object required")
        except Exception:
            return self.send_json({"detail": "Corps JSON invalide."}, 400)

        if path == "/api/collect":
            data, status = handle_collect(body)
            return self.send_json(data, status)
        if path == "/api/approve":
            record_id = body.get("record_id")
            if not isinstance(record_id, str) or not record_id:
                return self.send_json({"detail": "record_id manquant."}, 422)
            if not INBOX_FILE.exists():
                return self.send_json({"detail": "Aucune réponse à examiner."}, 404)
            target = None
            with INBOX_FILE.open("r", encoding="utf-8") as handle:
                for line in handle:
                    try:
                        item = json.loads(line)
                        if item.get("id") == record_id:
                            target = item
                            break
                    except json.JSONDecodeError:
                        continue
            if target is None:
                return self.send_json({"detail": "Identifiant de réponse introuvable."}, 404)
            approved_ids = set()
            if APPROVED_FILE.exists():
                with APPROVED_FILE.open("r", encoding="utf-8") as handle:
                    for line in handle:
                        try:
                            approved_ids.add(json.loads(line).get("id", ""))
                        except json.JSONDecodeError:
                            pass
            if record_id in approved_ids:
                return self.send_json({"detail": "Cette réponse est déjà approuvée."}, 409)
            append_jsonl(APPROVED_FILE, {k: target[k] for k in
                         ("id", "created_at", "teacher", "model", "prompt", "response")})
            publish({"type": "log", "agent": "Dataset Builder",
                     "message": "Un exemple a été approuvé manuellement pour le dataset."})
            return self.send_json({"ok": True, "record_id": record_id,
                                   "saved_to": "data/approved.jsonl"})
        return self.send_json({"detail": "Route introuvable."}, 404)


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print("\nTHE CODE est disponible sur http://127.0.0.1:8000/")
    print("Garde Pydroid ouvert. Arrêt : bouton Stop dans Pydroid.\n")
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()


if __name__ == "__main__":
    main()

"""
Application FastAPI de la WebUI.

Points d'entrée :
- ``GET /`` : sert l'interface web (HTML/CSS/JS).
- ``/api/types`` : schéma du formulaire (types de génération + champs).
- ``/api/jobs`` : création / liste / statut / annulation de jobs.
- ``/api/jobs/{id}/events`` : flux SSE des logs d'un job en temps réel.

Lancement :
- Mode développement : ``python webui_main.py`` (ou ``python -m webui.app``).
- Mode compilé : exécutable généré depuis ``webui_main.py`` (PyInstaller).
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Optional, Tuple

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .job_manager import job_manager
from .runner import get_main_runner, get_static_dir
from .schema import build_commands, build_types_schema

STATIC_DIR = get_static_dir()

app = FastAPI(title="Recup-Etiage WebUI", version="1.0")

# CORS permissif : permet d'appeler l'API depuis d'autres outils si besoin.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class JobRequest(BaseModel):
    type: str
    params: dict


def _resolve_runner() -> Tuple[str, Optional[str]]:
    """Résout l'exécutable de génération pour les jobs.

    Convertit l'absence de ``main.bin`` (mode compilé) en erreur HTTP 500 avec
    un message lisible, plutôt qu'une exception interne.
    """
    try:
        return get_main_runner()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


# ----------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


# ----------------------------------------------------------------------------
# Métadonnées
# ----------------------------------------------------------------------------

@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/types")
async def get_types():
    return build_types_schema()


@app.post("/api/preview")
async def preview_command(req: JobRequest):
    """Retourne la commande CLI qui serait exécutée, sans lancer de job.

    Sert l'aperçu temps réel du frontend : la commande est construite par
    ``build_commands`` (source de vérité), donc strictement identique à celle
    d'un job réellement lancé.
    """
    schema = build_types_schema()
    if req.type not in schema:
        raise HTTPException(status_code=400, detail=f"Type inconnu : {req.type}")
    py, script = _resolve_runner()
    try:
        commands = build_commands(req.type, req.params, python_executable=py, main_script=script)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Paramètres invalides : {exc}")
    return {"commands": [" ".join(c) for c in commands]}


# ----------------------------------------------------------------------------
# Jobs
# ----------------------------------------------------------------------------

@app.post("/api/jobs")
async def create_job(req: JobRequest):
    schema = build_types_schema()
    if req.type not in schema:
        raise HTTPException(status_code=400, detail=f"Type inconnu : {req.type}")
    py, script = _resolve_runner()
    try:
        commands = build_commands(req.type, req.params, python_executable=py, main_script=script)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Paramètres invalides : {exc}")
    label = schema[req.type]["label"]
    job = job_manager.create_job(commands, label)
    return job.to_dict()


@app.get("/api/jobs")
async def list_jobs():
    return [job.to_dict() for job in job_manager.list_jobs()]


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job introuvable")
    return job.to_dict()


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job introuvable")
    if not job_manager.cancel_job(job_id):
        raise HTTPException(status_code=400, detail="Job non annulable (déjà terminé ?)")
    return job.to_dict()


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str):
    """Flux SSE : diffuse les logs d'un job en temps réel."""
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job introuvable")

    async def event_stream():
        cursor = 0
        last_status = None
        while True:
            new_logs = job.get_logs_since(cursor)
            if new_logs:
                for line in new_logs:
                    cursor += 1
                    payload = json.dumps({"type": "log", "line": line}, ensure_ascii=False)
                    yield f"data: {payload}\n\n"
            if job.status != last_status:
                last_status = job.status
                payload = json.dumps(
                    {"type": "status", "status": job.status, "exit_code": job.exit_code},
                    ensure_ascii=False,
                )
                yield f"data: {payload}\n\n"
            if job.status in ("completed", "failed", "cancelled"):
                break
            await asyncio.sleep(0.3)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ----------------------------------------------------------------------------
# Point d'entrée
# ----------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("WEBUI_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBUI_PORT", "8000"))
    uvicorn.run("webui.app:app", host=host, port=port, reload=False)

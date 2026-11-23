"""FastAPI application exposed on the LAN. The client talks to this API only."""
import asyncio
import os
import socket
import threading
import time

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from ..common.protocol import API_PORT, APP_NAME, VERSION
from ..core import trainer
from .jobs import JobManager

manager = JobManager()
app = FastAPI(title=f"{APP_NAME} Server", version=VERSION)
_gpu = {}


def server_info():
    if not _gpu:
        _gpu.update(trainer.gpu_info())
    return {"app": APP_NAME, "version": VERSION, "name": socket.gethostname(), "port": API_PORT, "gpu": _gpu,
            "busy": manager.active is not None, "queue": manager.q.qsize(), "time": time.time()}


def _job(job_id):
    job = manager.jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return job


@app.get("/api/info")
def info():
    return server_info()


@app.get("/api/jobs")
def list_jobs():
    return [j.summary() for j in sorted(manager.jobs.values(), key=lambda j: j.created, reverse=True)]


@app.post("/api/jobs")
async def create_job(request: Request):
    cfg = await request.json()
    cfg.setdefault("model", "ResNet-Mini")
    for key, default in (("epochs", 10), ("batch_size", 128), ("lr", 0.001), ("image_size", 32), ("device", "gpu")):
        cfg.setdefault(key, default)
    job = manager.create(cfg, request.client.host if request.client else "unknown")
    job.state = "uploading"
    return {"job_id": job.id}


@app.put("/api/jobs/{job_id}/dataset")
async def upload_dataset(job_id: str, request: Request):
    job = _job(job_id)
    t0, received = time.time(), 0
    with open(job.zip_path, "wb") as f:
        async for chunk in request.stream():
            f.write(chunk)
            received += len(chunk)
            job.bytes_received = received
    job.upload_seconds = time.time() - t0
    manager.log(f"job {job.id}: dataset received {received / 1e6:.0f} MB at {received / 1e6 / max(job.upload_seconds, 1e-6):.0f} MB/s")
    return {"received": received, "seconds": job.upload_seconds}


@app.post("/api/jobs/{job_id}/start")
def start_job(job_id: str):
    job = _job(job_id)
    if not os.path.exists(job.zip_path):
        raise HTTPException(400, "Dataset has not been uploaded")
    manager.enqueue(job)
    return {"state": job.state}


@app.post("/api/jobs/{job_id}/{action}")
def control(job_id: str, action: str):
    if action not in ("pause", "resume", "cancel"):
        raise HTTPException(404, "Unknown action")
    job = _job(job_id)
    manager.control(job, action)
    return {"state": job.state}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    return _job(job_id).summary()


@app.get("/api/jobs/{job_id}/{kind}")
def download(job_id: str, kind: str):
    job = _job(job_id)
    name = {"model": "model.pt", "report": "report.json"}.get(kind)
    path = os.path.join(job.dir, name or "?")
    if not name or not os.path.exists(path):
        raise HTTPException(404, "Not available yet")
    return FileResponse(path, filename=f"job_{job.id}_{name}")


@app.websocket("/ws/jobs/{job_id}")
async def stream(ws: WebSocket, job_id: str):
    await ws.accept()
    job = manager.jobs.get(job_id)
    if not job:
        await ws.close(code=4004)
        return
    i = 0
    try:
        while True:
            while i < len(job.events):
                await ws.send_json(job.events[i])
                i += 1
            if job.state in ("done", "failed", "cancelled") and i >= len(job.events):
                break
            await asyncio.sleep(0.2)
        await ws.close()
    except (WebSocketDisconnect, RuntimeError):
        pass


class _Server(uvicorn.Server):
    def install_signal_handlers(self):  # we run in a background thread
        pass


def start_api(port=API_PORT):
    cfg = uvicorn.Config(app, host="0.0.0.0", port=port, log_config=None)
    srv = _Server(cfg)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    return srv, t

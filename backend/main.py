"""络筒染色纱批台 — FastAPI 入口。"""
from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.auth import ensure_seed_user, login, logout, require_user
from backend.cones.routes import router as cones_router
from backend.db import init_db, session
from backend.outbound.routes import router as outbound_router
from backend.pending_cuts.registry import list_pending
from backend.reports.shift_board import full_shift_board
from backend.seed_loader import load_seed
from backend.tension.routes import router as tension_router
from backend.vats.routes import router as vats_router
from backend.workflow.lifecycle import lot_health_snapshot

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"


class LoginBody(BaseModel):
    username: str
    password: str


def _lot_count() -> int:
    with session() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM yarn_lots").fetchone()
    return int(row["c"])


app = FastAPI(title="络筒染色纱批台", version="1.0.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    ensure_seed_user()
    if _lot_count() == 0:
        load_seed()


@app.post("/api/auth/login")
def api_login(body: LoginBody, response: Response):
    return login(body.username, body.password, response)


@app.post("/api/auth/logout")
def api_logout(response: Response):
    return logout(response)


@app.get("/api/auth/me")
def api_me(user=Depends(require_user)):
    return user


@app.get("/api/pending-cuts")
def pending_cuts(user=Depends(require_user)):
    return {"items": list_pending()}


@app.get("/api/shift-board")
def shift_board(user=Depends(require_user)):
    return full_shift_board()


@app.get("/api/lots/{lot_id}/health")
def lot_health(lot_id: int, user=Depends(require_user)):
    return lot_health_snapshot(lot_id)


app.include_router(cones_router)
app.include_router(vats_router)
app.include_router(tension_router)
app.include_router(outbound_router)

if FRONTEND.exists():
    assets = FRONTEND / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def index():
        return FileResponse(FRONTEND / "index.html")
from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException, Request, Response

from backend.config import LOGIN_PASS, LOGIN_USER, SESSION_COOKIE
from backend.db import row_to_dict, session

_sessions: dict[str, dict[str, Any]] = {}


def ensure_seed_user() -> None:
    with session() as conn:
        row = conn.execute("SELECT id FROM users WHERE username=?", (LOGIN_USER,)).fetchone()
        if row:
            return
        conn.execute(
            "INSERT INTO users(username,password,display_name) VALUES(?,?,?)",
            (LOGIN_USER, LOGIN_PASS, "络筒一线"),
        )


def login(username: str, password: str, response: Response) -> dict[str, Any]:
    if username != LOGIN_USER or password != LOGIN_PASS:
        raise HTTPException(status_code=401, detail="账号或口令不符")
    token = secrets.token_urlsafe(24)
    _sessions[token] = {"username": username, "display_name": "络筒一线"}
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return {"ok": True, "display_name": "络筒一线"}


def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


def current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(SESSION_COOKIE)
    if not token or token not in _sessions:
        raise HTTPException(status_code=401, detail="请先登录")
    return _sessions[token]


def require_user(request: Request) -> dict[str, Any]:
    return current_user(request)

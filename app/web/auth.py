"""Single-admin cookie session authentication for the web panel."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from app.config import settings

SESSION_KEY = "admin_user"


def is_authenticated(request: Request) -> bool:
    return request.session.get(SESSION_KEY) == settings.admin_username


def require_admin(request: Request) -> str:
    if not is_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/login"},
        )
    return settings.admin_username


def check_credentials(username: str, password: str) -> bool:
    u_ok = hmac.compare_digest(username.encode(), settings.admin_username.encode())
    p_ok = hmac.compare_digest(password.encode(), settings.admin_password.encode())
    return u_ok and p_ok


def login(request: Request) -> None:
    request.session[SESSION_KEY] = settings.admin_username


def logout(request: Request) -> None:
    request.session.pop(SESSION_KEY, None)


AdminDep = Annotated[str, Depends(require_admin)]

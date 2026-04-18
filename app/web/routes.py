"""HTML routes for the web panel (iteration 1: accounts + proxies)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.accounts import delete_account, health_check, import_session_file
from app.core.proxy import tcp_probe
from app.db.models import Account, Proxy, ProxyKind, ProxyType
from app.db.session import get_session
from app.web.auth import AdminDep, check_credentials, login, logout

router = APIRouter()

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

DbDep = Annotated[AsyncSession, Depends(get_session)]


# ---------- Auth ----------


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request):
    return templates.TemplateResponse(request, "login.html", {"error": None})


@router.post("/login")
async def login_submit(
    request: Request,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
):
    if not check_credentials(username, password):
        return templates.TemplateResponse(
            request, "login.html", {"error": "Неверные логин или пароль"}, status_code=400
        )
    login(request)
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
async def logout_post(request: Request):
    logout(request)
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)


# ---------- Dashboard ----------


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, _: AdminDep, db: DbDep):
    accounts = (await db.execute(select(Account))).scalars().all()
    proxies = (await db.execute(select(Proxy))).scalars().all()
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"accounts": accounts, "proxies": proxies},
    )


# ---------- Proxies ----------


@router.get("/proxies", response_class=HTMLResponse)
async def proxies_list(request: Request, _: AdminDep, db: DbDep):
    rows = (await db.execute(select(Proxy).order_by(Proxy.id))).scalars().all()
    return templates.TemplateResponse(
        request,
        "proxies.html",
        {
            "proxies": rows,
            "types": [t.value for t in ProxyType],
            "kinds": [k.value for k in ProxyKind],
        },
    )


@router.post("/proxies")
async def proxies_create(
    _: AdminDep,
    db: DbDep,
    type: Annotated[str, Form()],
    host: Annotated[str, Form()],
    port: Annotated[int, Form()],
    kind: Annotated[str, Form()] = ProxyKind.UNKNOWN.value,
    username: Annotated[str | None, Form()] = None,
    password: Annotated[str | None, Form()] = None,
    secret: Annotated[str | None, Form()] = None,
    note: Annotated[str | None, Form()] = None,
):
    p = Proxy(
        type=type,
        host=host.strip(),
        port=port,
        username=(username or None),
        password=(password or None),
        secret=(secret or None),
        kind=kind,
        note=(note or None),
    )
    db.add(p)
    try:
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RedirectResponse("/proxies", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/proxies/{proxy_id}/delete")
async def proxies_delete(_: AdminDep, db: DbDep, proxy_id: int):
    await db.execute(delete(Proxy).where(Proxy.id == proxy_id))
    await db.commit()
    return RedirectResponse("/proxies", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/proxies/{proxy_id}/check")
async def proxies_check(_: AdminDep, db: DbDep, proxy_id: int):
    row = (await db.execute(select(Proxy).where(Proxy.id == proxy_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "proxy not found")
    ok = await tcp_probe(row.host, row.port)
    row.health_status = "ok" if ok else "unreachable"
    from datetime import datetime

    row.last_checked_at = datetime.utcnow()
    await db.commit()
    return RedirectResponse("/proxies", status_code=status.HTTP_303_SEE_OTHER)


# ---------- Accounts ----------


@router.get("/accounts", response_class=HTMLResponse)
async def accounts_list(request: Request, _: AdminDep, db: DbDep):
    rows = (await db.execute(select(Account).order_by(Account.id))).scalars().all()
    proxies = (await db.execute(select(Proxy).order_by(Proxy.id))).scalars().all()
    return templates.TemplateResponse(
        request,
        "accounts.html",
        {"accounts": rows, "proxies": proxies},
    )


@router.post("/accounts/import")
async def accounts_import(
    _: AdminDep,
    db: DbDep,
    phone: Annotated[str, Form()],
    session_file: Annotated[UploadFile, File()],
    proxy_id: Annotated[int | None, Form()] = None,
    device_model: Annotated[str, Form()] = "Samsung SM-G998B",
    system_version: Annotated[str, Form()] = "SDK 33",
    app_version: Annotated[str, Form()] = "10.13.3",
    lang_code: Annotated[str, Form()] = "ru",
    system_lang_code: Annotated[str, Form()] = "ru",
    is_donor: Annotated[bool, Form()] = False,
):
    data = await session_file.read()
    if not data:
        raise HTTPException(400, "empty session file")
    await import_session_file(
        db,
        phone=phone.strip(),
        uploaded_bytes=data,
        proxy_id=(int(proxy_id) if proxy_id else None),
        device_model=device_model,
        system_version=system_version,
        app_version=app_version,
        lang_code=lang_code,
        system_lang_code=system_lang_code,
        is_donor=is_donor,
    )
    return RedirectResponse("/accounts", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/accounts/{account_id}/check")
async def accounts_check(_: AdminDep, db: DbDep, account_id: int):
    row = (
        await db.execute(select(Account).where(Account.id == account_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "account not found")
    await health_check(db, row)
    return RedirectResponse("/accounts", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/accounts/{account_id}/delete")
async def accounts_delete(_: AdminDep, db: DbDep, account_id: int):
    row = (
        await db.execute(select(Account).where(Account.id == account_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "account not found")
    await delete_account(db, row)
    return RedirectResponse("/accounts", status_code=status.HTTP_303_SEE_OTHER)

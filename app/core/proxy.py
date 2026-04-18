"""Proxy helpers: conversion to Telethon format and health-check."""

from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass

import socks

from app.db.models import Proxy, ProxyType


@dataclass
class TelethonProxy:
    """Tuple/dict accepted by TelegramClient(proxy=...)."""

    value: tuple | dict

    def as_kwarg(self) -> tuple | dict:
        return self.value


_SOCKS_TYPE_MAP = {
    ProxyType.SOCKS5.value: socks.SOCKS5,
    ProxyType.SOCKS4.value: socks.SOCKS4,
    ProxyType.HTTP.value: socks.HTTP,
}


def proxy_to_telethon(proxy: Proxy | None) -> tuple | dict | None:
    """Convert DB Proxy row to Telethon-compatible proxy argument.

    For SOCKS/HTTP: returns (proxy_type, host, port, rdns, username, password).
    For MTProto: returns dict per Telethon docs.
    """
    if proxy is None:
        return None

    if proxy.type == ProxyType.MTPROTO.value:
        d: dict = {
            "proxy_type": "mtproto",
            "addr": proxy.host,
            "port": proxy.port,
        }
        if proxy.secret:
            d["secret"] = proxy.secret
        return d

    socks_type = _SOCKS_TYPE_MAP.get(proxy.type)
    if socks_type is None:
        return None

    return (
        socks_type,
        proxy.host,
        proxy.port,
        True,  # rdns — resolve DNS through proxy
        proxy.username or None,
        proxy.password or None,
    )


async def tcp_probe(host: str, port: int, timeout: float = 5.0) -> bool:
    """Cheap TCP reachability probe. Does not verify proxy protocol — but catches
    dead hosts quickly before wasting a Telethon handshake."""
    loop = asyncio.get_running_loop()
    try:
        fut = loop.run_in_executor(None, _blocking_tcp_probe, host, port, timeout)
        return await asyncio.wait_for(fut, timeout=timeout + 1)
    except Exception:
        return False


def _blocking_tcp_probe(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

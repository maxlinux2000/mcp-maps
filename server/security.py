# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Protección común de los dos puertos (MCP y visor) contra páginas web ajenas abiertas en el navegador.

- Peticiones que cambian algo (POST/PUT/PATCH/DELETE): si traen `Origin` y no es local ni está en `cors_origins` → 403.
  Un navegador envía siempre `Origin` en un POST entre sitios (incluso con `Content-Type: text/plain`, que no
  necesita permiso previo), así que esto cierra el CSRF. Los clientes que no son navegadores (KASAII, curl) no
  mandan `Origin` y siguen funcionando.
- Todas las peticiones: si el servidor escucha solo en este equipo, el `Host` debe ser local (anti DNS-rebinding).
  Para un proxy inverso, añade su nombre a `allowed_hosts` en mcp.json.
"""
from __future__ import annotations

import fnmatch
from urllib.parse import urlparse

from aiohttp import web

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LOOPBACK = ("127.0.0.1", "localhost", "::1")


def origin_ok(origin: str, cfg: dict) -> bool:
    """Origin local (cualquier puerto) o incluido en `cors_origins`."""
    try:
        if (urlparse(origin).hostname or "") in LOOPBACK:
            return True
    except Exception:
        return False
    return any(fnmatch.fnmatch(origin, pat) for pat in cfg.get("cors_origins", []))


def _host_name(host_header: str) -> str:
    h = (host_header or "").strip().lower()
    if h.startswith("["):
        return h[1:].split("]")[0]
    return h.rsplit(":", 1)[0] if h.count(":") == 1 else h


def _cfg(request: web.Request) -> dict:
    for key in ("cfg", ):
        if key in request.app:
            return request.app[key]
    for k in request.app:                      # webui_server usa una AppKey
        if getattr(k, "name", "") in ("cfg", "config"):
            return request.app[k]
    return {}


@web.middleware
async def origin_guard(request: web.Request, handler):
    cfg = _cfg(request)
    # 1) Host local si el servidor solo escucha en loopback
    if (cfg.get("mcp_host") or cfg.get("host") or "127.0.0.1") in LOOPBACK:
        extra = [str(x).lower() for x in cfg.get("allowed_hosts", [])]
        name = _host_name(request.headers.get("Host", ""))
        if name not in LOOPBACK and name not in extra:
            return web.json_response({"error": "host not allowed"}, status=403)
    # 2) Origin en las peticiones que cambian algo
    if request.method not in SAFE_METHODS:
        origin = request.headers.get("Origin")
        if origin is not None and not origin_ok(origin, cfg):
            return web.json_response({"error": "origin not allowed"}, status=403)
    return await handler(request)

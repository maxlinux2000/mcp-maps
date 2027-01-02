# Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Protección común de los dos puertos (MCP y visor) contra páginas web ajenas abiertas en el navegador.

- Peticiones que cambian algo (POST/PUT/PATCH/DELETE): si traen `Origin` y no es local ni está en `cors_origins` → 403.
  Un navegador envía siempre `Origin` en un POST entre sitios (incluso con `Content-Type: text/plain`, que no
  necesita permiso previo), así que esto cierra el CSRF. Los clientes que no son navegadores (KASAII, curl) no
  mandan `Origin` y siguen funcionando.
- Todas las peticiones: si el servidor escucha solo en este equipo, el `Host` debe ser local (anti DNS-rebinding),
  salvo que la petición traiga el token Bearer correcto (nadie más lo conoce). Para un proxy inverso sin token,
  añade su nombre a `allowed_hosts` en mcp.json.
"""
from __future__ import annotations

import fnmatch
import hmac
import os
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


def bearer_ok(request: web.Request, cfg: dict) -> bool:
    """True solo si el servidor tiene un token configurado y la petición lo trae correcto.

    Una página web ajena (DNS-rebinding) no conoce el token, así que con él se puede aceptar cualquier `Host`: así
    KASAII, si en el futuro hace de puerta de red hacia este servidor (contrato 2.8.0), no choca con la comprobación."""
    auth = cfg.get("auth") or {}
    if auth.get("type") != "bearer":
        return False
    token = os.environ.get(auth.get("token_env") or "MCP_MAPS_TOKEN", "")
    got = request.headers.get("Authorization", "")
    return bool(token) and hmac.compare_digest(got.encode(), f"Bearer {token}".encode())


@web.middleware
async def origin_guard(request: web.Request, handler):
    cfg = _cfg(request)
    # 1) Host local si el servidor solo escucha en loopback (salvo petición con el token correcto)
    if (cfg.get("mcp_host") or cfg.get("host") or "127.0.0.1") in LOOPBACK and not bearer_ok(request, cfg):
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

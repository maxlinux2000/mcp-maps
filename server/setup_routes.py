# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración inicial dentro del propio servidor (contrato KASAII: `setup_url`).

El instalador es ligero y no descarga mapas. KASAII abre `http://127.0.0.1:<webui>/setup` (la dirección que el servidor
publica en mcp.json → "setup_url" mientras falte configurar) y aquí se elige y descarga el mapa (barra de progreso real)
y, si se quiere, se construye el grafo de rutas offline (barra estimada).

Seguridad: solo se atiende a Host locales y, en las peticiones que cambian algo, a un Origin local (o ausente).
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import threading
import time
from pathlib import Path

from aiohttp import web
from aiohttp.web import Request, Response

import config
import geofabrik
import i18n
import map_manager
import routing
import tools_manager

logger = logging.getLogger("setup")
ROUTING_FACTOR = 1.5     # ESTIMACIÓN orientativa: tamaño del grafo ≈ 1,5 × tamaño del PBF (no medido)
LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]", "::1")

_route_state: dict[str, dict] = {}
_route_lock = threading.Lock()


def _jr(data, status: int = 200) -> Response:
    import json
    return web.json_response(data, status=status, dumps=lambda o: json.dumps(o, ensure_ascii=False))


def _pbf(cfg: dict, rid: str) -> Path:
    return Path(cfg["pbf_dir"]) / f"{rid}.osm.pbf"


def _local_origin(origin: str) -> bool:
    from urllib.parse import urlparse
    try:
        return (urlparse(origin).hostname or "") in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


@web.middleware
async def guard(request: Request, handler):
    if not request.path.startswith("/setup"):
        return await handler(request)
    h = request.headers.get("Host") or ""
    host = (h.split("]")[0] + "]") if h.startswith("[") else (h.rsplit(":", 1)[0] if ":" in h else h)
    if host not in LOCAL_HOSTS:
        return web.Response(status=403, text="host not allowed")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")
        if origin and not _local_origin(origin):
            return _jr({"error": "origin not allowed"}, 403)
    return await handler(request)


def _cfg() -> dict:
    cfg = config.load_config()
    config.ensure_dirs(cfg)
    return cfg


async def _run(fn, *a):
    import contextvars
    ctx = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(fn, *a))


# --------------------------------------------------------------------------
async def page(request: Request) -> Response:
    f = Path(__file__).resolve().parent.parent / "webui" / "setup.html"
    html = f.read_text(encoding="utf-8")
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})


async def api_info(request: Request) -> Response:
    cfg = _cfg()
    free = await _run(lambda: shutil.disk_usage(cfg["data_dir"]).free)
    return _jr({
        "disk_free": free,
        "tools": {"osmium": bool(config.find_tool("osmium")), "tilemaker": bool(config.find_tool("tilemaker"))},
        "routing_available": routing.available(),
        "maps": await _run(lambda: map_manager.list_maps(cfg)),
        "routing_factor": ROUTING_FACTOR,
        "setup_done": config.setup_done(),
    })


async def api_tree(request: Request) -> Response:
    cfg = _cfg()
    parent = request.query.get("parent") or None
    try:
        items = await _run(lambda: map_manager.geofabrik_tree(parent, cfg))
    except Exception as e:
        return _jr({"error": i18n.t("geofabrik_offline", err=e)}, 502)
    return _jr({"items": items})


async def api_size(request: Request) -> Response:
    cfg = _cfg()
    region = request.query.get("region", "")

    def work():
        index = geofabrik.fetch_index(cfg["data_dir"], cfg["geofabrik_mirror"], refresh=False)
        reg = geofabrik.find_region(index, region, cfg["geofabrik_mirror"])
        url = geofabrik.pbf_url(reg) if reg else ""
        return geofabrik.remote_size(url) if url else None
    try:
        n = await _run(work)
    except Exception:
        n = None
    return _jr({"bytes": n, "pbf_exists": _pbf(cfg, region).is_file()})


async def api_download(request: Request) -> Response:
    cfg = _cfg()
    try:
        body = await request.json()
    except Exception:
        body = {}
    region = str(body.get("region", "")).strip()
    if not region:
        return _jr({"ok": False, "error": i18n.t("need_region")}, 400)
    res = await _run(lambda: map_manager.download_map(
        region, str(body.get("province", "")).strip(), str(body.get("city", "")).strip(), cfg,
        reuse_existing=bool(body.get("reuse"))))
    return _jr(res, 200 if res.get("ok") else 400)


async def api_status(request: Request) -> Response:
    cfg = _cfg()
    rid = request.query.get("id", "")
    st = map_manager.get_download_status(rid) if rid else {}
    with _route_lock:
        rt = dict(_route_state.get(rid, {"status": "idle"}))
    if rt.get("status") == "running":
        rt["size"] = routing.dir_size(cfg, rid)
        est = rt.get("estimate") or 0
        rt["progress"] = min(95, int(rt["size"] * 100 / est)) if est else 0
        rt["elapsed"] = int(time.time() - rt["t0"])
    rt["ready"] = routing.is_ready(cfg, rid) if rid else False
    return _jr({"map": st, "routing": rt})


def _run_routing(rid: str, cfg: dict, lang: str) -> None:
    i18n.set_lang(lang)

    def note(m: str) -> None:
        with _route_lock:
            _route_state[rid]["stage"] = m
    try:
        pbf = _pbf(cfg, rid)
        if not pbf.is_file():
            raise RuntimeError(f"PBF not found: {pbf}")
        routing.build_routing(pbf, rid, cfg, note=note)
        config.update_mcp_json(index_routing=True)
        with _route_lock:
            _route_state[rid].update(status="done", progress=100)
    except Exception as e:
        logger.exception("routing graph")
        with _route_lock:
            _route_state[rid].update(status="error", error=str(e))


async def api_routing(request: Request) -> Response:
    cfg = _cfg()
    try:
        body = await request.json()
    except Exception:
        body = {}
    rid = str(body.get("id", "")).strip()
    if not routing.available():
        return _jr({"ok": False, "error": i18n.t("rt_unavailable")}, 400)
    pbf = _pbf(cfg, rid)
    if not rid or not pbf.is_file():
        return _jr({"ok": False, "error": "no_map"}, 400)
    with _route_lock:
        if _route_state.get(rid, {}).get("status") == "running":
            return _jr({"ok": False, "error": "running"}, 400)
        _route_state[rid] = {"status": "running", "t0": time.time(), "stage": "",
                             "estimate": int(pbf.stat().st_size * ROUTING_FACTOR)}
    threading.Thread(target=_run_routing, args=(rid, cfg, i18n.lang()), daemon=True).start()
    return _jr({"ok": True})


async def api_finish(request: Request) -> Response:
    """Da por terminada la configuración (quita `setup_url` de mcp.json). Exige un mapa instalado."""
    cfg = _cfg()
    maps = await _run(lambda: map_manager.list_maps(cfg))
    if not any(m.get("exists") for m in maps):
        return _jr({"ok": False, "error": "no_map"}, 400)
    await _run(config.mark_setup_done)
    return _jr({"ok": True})


async def api_tools(request: Request) -> Response:
    cfg = _cfg()
    maps = await _run(lambda: map_manager.list_maps(cfg))
    notiles = [mp["id"] for mp in maps if mp.get("pbf_exists") and not mp.get("has_tiles")]
    om = tools_manager.status("osmium")
    om["downloadable"] = tools_manager.asset("micromamba") is not None
    return _jr({"tilemaker": tools_manager.status("tilemaker"), "osmium": om, "maps_without_tiles": notiles})


async def api_tools_install(request: Request) -> Response:
    try:
        body = await request.json()
    except Exception:
        body = {}
    name = body.get("name") if body.get("name") in ("tilemaker", "osmium") else "tilemaker"
    res = await _run(tools_manager.install, name)
    return _jr(res, 200 if res.get("ok") else 400)


async def api_tools_skip(request: Request) -> Response:
    try:
        body = await request.json()
    except Exception:
        body = {}
    tools_manager.set_skipped("tilemaker", bool(body.get("skip", True)))
    await _run(config.sync_setup_url)
    return _jr({"ok": True})


async def api_reprocess(request: Request) -> Response:
    cfg = _cfg()
    try:
        body = await request.json()
    except Exception:
        body = {}
    res = await _run(lambda: map_manager.reprocess(str(body.get("id", "")), cfg))
    return _jr(res, 200 if res.get("ok") else 400)


def register(app: web.Application) -> None:
    app.middlewares.insert(0, guard)
    r = app.router
    r.add_get("/setup", page)
    async def _slash(request):           # las rutas del HTML son relativas: solo valen en /setup, sin barra final
        raise web.HTTPFound("/setup" + (("?" + request.query_string) if request.query_string else ""))
    r.add_get("/setup/", _slash)
    r.add_get("/setup/api/info", api_info)
    r.add_get("/setup/api/tree", api_tree)
    r.add_get("/setup/api/size", api_size)
    r.add_post("/setup/api/download", api_download)
    r.add_get("/setup/api/status", api_status)
    r.add_post("/setup/api/routing", api_routing)
    r.add_post("/setup/api/finish", api_finish)
    r.add_get("/setup/api/tools", api_tools)
    r.add_post("/setup/api/tools/install", api_tools_install)
    r.add_post("/setup/api/tools/skip", api_tools_skip)
    r.add_post("/setup/api/reprocess", api_reprocess)

# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""WebUI + API REST local (puerto webui_port). Todo se sirve desde disco: funciona offline.

API para el visor (WebUI propia o Maple):
  GET    /api/health
  GET    /api/config              mapa activo, centro, límites, URL de teselas
  GET    /api/state               vista + marcadores actuales (los que dejó el MCP)
  GET    /api/events              SSE: view | markers | layers | map_installed | download
  GET    /api/layers              capas de otros servidores MCP (metadatos)   GET /api/layer?id=carpeta/id  (GeoJSON)
  POST   /api/view                {lat,lon,zoom} | {bbox:[w,s,e,n]} | {place_id}
  POST   /api/markers             {markers:[...], replace:true, fit:true}
  DELETE /api/markers
  GET    /api/search?q=&limit=    GET /api/place/{id}    GET /api/labels?bbox=&zoom=
  POST   /api/route {origin,destination,mode}   DELETE /api/route   GET /api/gps   POST /api/gps/rescan
  GET    /api/maps                POST /api/maps/download {region,province,city}
  DELETE /api/maps/{id}           POST /api/maps/{id}/activate    GET /api/maps/status?id=
  GET    /api/geofabrik/tree?parent=   POST /api/geofabrik/refresh
  GET    /tiles/{map_id}/{z}/{x}/{y}.pbf
"""
from __future__ import annotations

import asyncio
import contextvars
import fnmatch
import json
import logging
import sqlite3
import sys
import threading
from pathlib import Path

from aiohttp import web
from aiohttp.web import Request, Response

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gps
import i18n
import layers
import map_manager
import osm_engine
import routing
import security
import setup_routes
import viewer_state
from config import load_config, ensure_dirs, PROJECT_ROOT

logger = logging.getLogger("webui_server")
WEBUI_DIR = PROJECT_ROOT / "webui"
CFG_KEY = web.AppKey("cfg", dict)


# --------------------------------------------------------------------------
# CORS
# --------------------------------------------------------------------------
def origin_allowed(origin: str, cfg: dict) -> bool:
    return security.origin_ok(origin, cfg)


async def _add_cors(request: Request, response: web.StreamResponse) -> None:
    cfg = request.app[CFG_KEY]
    origin = request.headers.get("Origin")
    if origin and origin_allowed(origin, cfg):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, Accept, Accept-Language, X-Kasaii-Lang"
        response.headers["Access-Control-Allow-Private-Network"] = "true"
        response.headers["Access-Control-Max-Age"] = "86400"


async def _embed_headers(request: Request, response: web.StreamResponse) -> None:
    """Contrato KASAII: la interfaz va en un iframe, así que no se envía X-Frame-Options ni frame-ancestors
    (KASAII avisa si ve cualquiera de los dos). La protección está en Host/Origin (ver setup_routes.guard)."""
    response.headers.pop("X-Frame-Options", None)
    response.headers.pop("Content-Security-Policy", None)


async def _no_cache(request: Request, response: web.StreamResponse) -> None:
    """Estáticos (app.js, estilo, fuentes): el navegador debe revalidar siempre; las teselas sí se cachean."""
    path = request.path
    if not path.startswith(("/tiles/", "/api/")) and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache"


async def options_handler(request: Request) -> Response:
    return web.Response(status=204)


def _json(data, status: int = 200) -> Response:
    return web.json_response(data, status=status, dumps=lambda o: json.dumps(o, ensure_ascii=False))


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
        return b if isinstance(b, dict) else {}
    except Exception:
        return {}


async def _run(fn, *a, **k):
    ctx = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(fn, *a, **k))


@web.middleware
async def lang_middleware(request: Request, handler):
    """Idioma de cada petición de la interfaz: ?lang= / X-Kasaii-Lang / Accept-Language / KASAII_LANG."""
    i18n.set_lang(i18n.pick(request.headers, request.query))
    return await handler(request)


# --------------------------------------------------------------------------
# Configuración y estado del visor
# --------------------------------------------------------------------------
async def api_health(request: Request) -> Response:
    return _json({"status": "ok", "service": "mcp-maps-webui"})


async def api_config(request: Request) -> Response:
    m = await _run(map_manager.get_active_map)
    st = await _run(viewer_state.get_state)
    return _json({
        "active_map": m["id"] if m else None,
        "name": m.get("name") if m else None,
        "center": (m or {}).get("center") or st["default_view"],
        "bounds": (m or {}).get("bounds"),
        "has_tiles": bool(m and m.get("has_tiles")),
        "has_routing": bool(m and m.get("has_routing")),
        "tiles_url": f"/tiles/{m['id']}/{{z}}/{{x}}/{{y}}.pbf" if m and m.get("has_tiles") else None,
        "maxzoom": 14,
    })


async def api_state(request: Request) -> Response:
    return _json(await _run(viewer_state.get_state))


async def api_view(request: Request) -> Response:
    b = await _body(request)
    try:
        if b.get("place_id"):
            p = await _run(osm_engine.get_place_details, str(b["place_id"]))
            if not p:
                return _json({"ok": False, "error": i18n.t("place_id_nf", id=request.query.get("id", ""))}, 404)
            view = viewer_state.set_view(p["lat"], p["lon"], b.get("zoom", 14))
        else:
            view = viewer_state.set_view(b.get("lat"), b.get("lon"), b.get("zoom"), b.get("bbox"))
    except (ValueError, TypeError) as e:
        return _json({"ok": False, "error": str(e)}, 400)
    return _json({"ok": True, "view": view})


async def api_markers_set(request: Request) -> Response:
    b = await _body(request)
    try:
        cur = viewer_state.set_markers(b.get("markers") or [], bool(b.get("replace", True)),
                                       bool(b.get("fit", True)))
    except (ValueError, TypeError) as e:
        return _json({"ok": False, "error": str(e)}, 400)
    return _json({"ok": True, "count": len(cur)})


async def api_markers_clear(request: Request) -> Response:
    viewer_state.clear_markers()
    return _json({"ok": True})


async def api_layers(request: Request) -> Response:
    return _json({"layers": layers.list_meta()})


async def api_layer(request: Request) -> Response:
    data = layers.get_data(request.rel_url.query.get("id", ""))
    if data is None:
        return _json({"error": "capa no disponible"}, 404)
    return _json(data)


async def api_events(request: Request) -> web.StreamResponse:
    resp = web.StreamResponse(headers={
        "Content-Type": "text/event-stream", "Cache-Control": "no-cache",
        "Connection": "keep-alive", "X-Accel-Buffering": "no"})
    await resp.prepare(request)
    q = viewer_state.subscribe()
    try:
        st = await _run(viewer_state.get_state)
        await resp.write(f"event: state\ndata: {json.dumps(st, ensure_ascii=False)}\n\n".encode())
        while True:
            try:
                ev = await asyncio.wait_for(q.get(), timeout=15)
                payload = json.dumps(ev["data"], ensure_ascii=False)
                await resp.write(f"event: {ev['event']}\ndata: {payload}\n\n".encode())
            except asyncio.TimeoutError:
                downloads = map_manager.get_download_status()
                active = {k: v for k, v in downloads.items()
                          if v.get("status") in ("starting", "downloading", "processing")}
                if active:
                    await resp.write(
                        f"event: download\ndata: {json.dumps(active, ensure_ascii=False)}\n\n".encode())
                else:
                    await resp.write(b": keepalive\n\n")
    except (asyncio.CancelledError, ConnectionResetError):
        pass
    finally:
        viewer_state.unsubscribe(q)
    return resp


# --------------------------------------------------------------------------
# Búsqueda / lugares
# --------------------------------------------------------------------------
async def api_search(request: Request) -> Response:
    q = request.rel_url.query.get("q", "").strip()
    try:
        limit = int(request.rel_url.query.get("limit", "10"))
    except ValueError:
        limit = 10
    if not q:
        return _json({"query": "", "count": 0, "results": []})
    results = await _run(osm_engine.search_places, q, limit)
    return _json({"query": q, "count": len(results), "results": results})


async def api_place(request: Request) -> Response:
    d = await _run(osm_engine.get_place_details, request.match_info["osm_id"])
    return _json(d) if d else _json({"error": "not found"}, 404)


async def api_labels(request: Request) -> Response:
    try:
        w, s, e, n = [float(x) for x in request.rel_url.query["bbox"].split(",")]
        zoom = float(request.rel_url.query.get("zoom", "8"))
    except (KeyError, ValueError):
        return _json({"error": "bbox=w,s,e,n&zoom=z"}, 400)
    return _json({"labels": await _run(osm_engine.labels_in_bbox, w, s, e, n, zoom)})


# --------------------------------------------------------------------------
# Mapas
# --------------------------------------------------------------------------
async def api_maps_list(request: Request) -> Response:
    maps = await _run(map_manager.list_maps)
    active = await _run(map_manager.get_active_map)
    return _json({"installed": maps, "active": active["id"] if active else None,
                  "downloads": map_manager.get_download_status()})


async def api_maps_download(request: Request) -> Response:
    b = await _body(request)
    region = b.get("region") or b.get("id") or b.get("path") or request.rel_url.query.get("region", "")
    if not region:
        return _json({"ok": False, "error": i18n.t("need_region")}, 400)
    res = await _run(map_manager.download_map, str(region),
                     str(b.get("province") or ""), str(b.get("city") or ""))
    return _json(res, 200 if res.get("ok") else 400)


async def api_maps_delete(request: Request) -> Response:
    res = await _run(map_manager.delete_map, request.match_info["region_id"])
    return _json(res, 200 if res.get("ok") else 404)


async def api_maps_activate(request: Request) -> Response:
    ok = await _run(map_manager.set_active, request.match_info["region_id"])
    if ok:
        m = await _run(map_manager.get_active_map)
        viewer_state.notify_map_installed(m)
    return _json({"ok": ok}, 200 if ok else 404)


async def api_maps_reprocess(request: Request) -> Response:
    res = await _run(map_manager.reprocess, request.match_info["region_id"])
    return _json(res, 200 if res.get("ok") else 400)


async def api_route(request: Request) -> Response:
    b = await _body(request)
    if not b.get("origin") or not b.get("destination"):
        return _json({"ok": False, "error": i18n.t("need_origin_dest")}, 400)
    prefs = viewer_state.get_prefs()
    mode = b.get("mode") or prefs["mode"]
    trails = bool(b["prefer_trails"]) if "prefer_trails" in b else prefs["prefer_trails"]
    res = await _run(lambda: routing.route(b["origin"], b["destination"], mode, prefer_trails=trails))
    if res.get("ok") and b.get("show", True):
        viewer_state.set_route(viewer_state.route_view(res))
    return _json(res, 200 if res.get("ok") else 422)


async def api_route_prefs_get(request: Request) -> Response:
    return _json(viewer_state.get_prefs())


async def api_route_prefs(request: Request) -> Response:
    """El usuario cambia modo / «preferir caminos» en el visor: se guarda y, si hay una ruta dibujada, se recalcula."""
    b = await _body(request)
    prefs = viewer_state.set_prefs(b.get("mode"), b.get("prefer_trails") if "prefer_trails" in b else None)
    cur = viewer_state.get_state().get("route")
    if not cur or not cur.get("origin") or not cur.get("destination"):
        return _json({"ok": True, "prefs": prefs, "recalculated": False})
    pt = lambda p: {"lat": p["lat"], "lon": p["lon"], "name": p.get("label")}
    res = await _run(lambda: routing.route(pt(cur["origin"]), pt(cur["destination"]), prefs["mode"],
                                           prefer_trails=prefs["prefer_trails"],
                                           avoid=cur.get("avoid"), via=cur.get("via")))
    if res.get("ok"):
        res["origin"], res["destination"] = cur["origin"], cur["destination"]     # conserva las etiquetas
        viewer_state.set_route(viewer_state.route_view(res))
        return _json({"ok": True, "prefs": prefs, "recalculated": True, "distance_km": res["distance_km"],
                      "duration_text": res["duration_text"], "note": res.get("note")})
    return _json({"ok": False, "prefs": prefs, "recalculated": False, "error": res.get("error")}, 422)


async def api_route_adjust(request: Request) -> Response:
    """Arrastrar la ruta / «evitar esta calle»: el navegador manda las listas completas `avoid` y `via`."""
    b = await _body(request)
    cur = viewer_state.get_state().get("route")
    if not cur or not cur.get("origin") or not cur.get("destination"):
        return _json({"ok": False, "error": i18n.t("no_route_to_edit")}, 400)
    prefs = viewer_state.get_prefs()
    pt = lambda p: {"lat": p["lat"], "lon": p["lon"], "name": p.get("label")}
    res = await _run(lambda: routing.route(pt(cur["origin"]), pt(cur["destination"]), prefs["mode"],
                                           prefer_trails=prefs["prefer_trails"],
                                           avoid=b.get("avoid"), via=b.get("via")))
    if not res.get("ok"):
        return _json({"ok": False, "error": res.get("error", "No se pudo calcular")}, 422)
    res["origin"], res["destination"] = cur["origin"], cur["destination"]
    view = viewer_state.route_view(res)
    viewer_state.set_route(view)
    return _json({"ok": True, **view})


async def api_route_preview(request: Request) -> Response:
    """Vista previa mientras se arrastra: calcula igual que /adjust pero NO guarda nada ni avisa a otros visores."""
    b = await _body(request)
    cur = viewer_state.get_state().get("route")
    if not cur or not cur.get("origin") or not cur.get("destination"):
        return _json({"ok": False, "error": i18n.t("no_route_to_edit")}, 400)
    prefs = viewer_state.get_prefs()
    pt = lambda p: {"lat": p["lat"], "lon": p["lon"], "name": p.get("label")}
    res = await _run(lambda: routing.route(pt(cur["origin"]), pt(cur["destination"]), prefs["mode"],
                                           prefer_trails=prefs["prefer_trails"], max_steps=2,
                                           avoid=b.get("avoid"), via=b.get("via")))
    if not res.get("ok"):
        return _json({"ok": False, "error": res.get("error", "Sin ruta")}, 422)
    shape = res["shape"]
    if len(shape) > 1500:
        k = len(shape) // 1500 + 1
        shape = shape[::k] + [shape[-1]]
    return _json({"ok": True, "shape": shape, "distance_km": res["distance_km"], "duration_text": res["duration_text"]})


async def api_route_clear(request: Request) -> Response:
    viewer_state.set_route(None)
    return _json({"ok": True})


async def api_reset(request: Request) -> Response:
    viewer_state.reset()
    return _json({"ok": True})


async def api_gps(request: Request) -> Response:
    return _json(gps.snapshot())


async def api_gps_rescan(request: Request) -> Response:
    gps.rescan()
    return _json({"ok": True})


async def api_maps_status(request: Request) -> Response:
    return _json(map_manager.get_download_status(request.rel_url.query.get("id")))


async def api_geofabrik_tree(request: Request) -> Response:
    parent = request.rel_url.query.get("parent") or None
    try:
        items = await _run(map_manager.geofabrik_tree, parent)
    except RuntimeError as e:
        return _json({"ok": False, "error": str(e)}, 503)
    return _json({"parent": parent, "items": items})


async def api_geofabrik_refresh(request: Request) -> Response:
    try:
        n = await _run(map_manager.refresh_geofabrik_index)
    except Exception as e:
        return _json({"ok": False, "error": i18n.t("geofabrik_offline", err=e)}, 503)
    return _json({"ok": True, "regions": n})


# --------------------------------------------------------------------------
# Teselas (MBTiles local)
# --------------------------------------------------------------------------
_mb_conns: dict[str, sqlite3.Connection] = {}
_mb_lock = threading.Lock()


def _read_tile(map_id: str, z: int, x: int, y: int) -> bytes | None:
    m = map_manager.get_map(map_id)
    if not m or not m.get("has_tiles"):
        return None
    with _mb_lock:
        conn = _mb_conns.get(map_id)
        if conn is None:
            conn = sqlite3.connect(f"file:{m['tiles']}?mode=ro", uri=True, check_same_thread=False)
            _mb_conns[map_id] = conn
        row = conn.execute(
            "SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?",
            (z, x, (1 << z) - 1 - y)).fetchone()   # MBTiles usa TMS
    return bytes(row[0]) if row else None


async def tiles_handler(request: Request) -> Response:
    try:
        z, x, y = (int(request.match_info[k]) for k in ("z", "x", "y"))
    except ValueError:
        return web.Response(status=400)
    data = await _run(_read_tile, request.match_info["map_id"], z, x, y)
    if data is None:
        return web.Response(status=204)
    headers = {"Content-Type": "application/x-protobuf", "Cache-Control": "public, max-age=3600"}
    if data[:2] == b"\x1f\x8b":
        headers["Content-Encoding"] = "gzip"
    return web.Response(body=data, headers=headers)


# --------------------------------------------------------------------------
# Estáticos
# --------------------------------------------------------------------------
def _i18n_table() -> tuple[dict, int]:
    """Traducciones de i18n/{en,fr,it,de}.json → {frase española: {en, fr, it, de}} y su fecha (para versionar la caché)."""
    base = PROJECT_ROOT / "i18n"
    tab: dict[str, dict[str, str]] = {}
    stamp = int((WEBUI_DIR / "i18n.js").stat().st_mtime) if (WEBUI_DIR / "i18n.js").exists() else 0
    for l in ("en", "fr", "it", "de"):
        fp = base / f"{l}.json"
        try:
            for k, v in json.loads(fp.read_text(encoding="utf-8")).items():
                tab.setdefault(k, {})[l] = v
            stamp = max(stamp, int(fp.stat().st_mtime))
        except (OSError, ValueError):
            pass
    return tab, stamp


async def i18n_js(request: Request) -> Response:
    f = WEBUI_DIR / "i18n.js"
    if not f.exists():
        return web.Response(status=404)
    tab, _ = _i18n_table()
    js = f.read_text(encoding="utf-8").replace("/*__TR__*/{}", json.dumps(tab, ensure_ascii=False), 1)
    return web.Response(text=js, content_type="application/javascript", charset="utf-8")


async def index(request: Request) -> Response:
    f = WEBUI_DIR / "index.html"
    if not f.exists():
        return web.Response(text="WebUI no encontrada. Revisa la carpeta webui/", status=404)
    html = f.read_text(encoding="utf-8")
    html = html.replace('"/i18n.js"', f'"/i18n.js?v={_i18n_table()[1]}"')
    for name in ("app.js", "style.css"):   # versión por fecha del fichero: rompe cachés antiguas
        fp = WEBUI_DIR / name
        if fp.exists():
            html = html.replace(f'"/{name}"', f'"/{name}?v={int(fp.stat().st_mtime)}"')
    html = html.replace('<html lang="es">', f'<html lang="{i18n.lang()}">', 1)
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-cache"})


def create_webui_app(cfg: dict | None = None) -> web.Application:
    cfg = cfg or load_config()
    app = web.Application(middlewares=[security.origin_guard, lang_middleware])
    app[CFG_KEY] = cfg
    app.on_response_prepare.append(_add_cors)
    app.on_response_prepare.append(_no_cache)
    app.on_response_prepare.append(_embed_headers)
    setup_routes.register(app)
    r = app.router
    r.add_route("OPTIONS", "/{tail:.*}", options_handler)
    r.add_get("/api/health", api_health)
    r.add_get("/api/config", api_config)
    r.add_get("/api/state", api_state)
    r.add_get("/api/events", api_events)
    r.add_get("/api/layers", api_layers)
    r.add_get("/api/layer", api_layer)
    r.add_post("/api/view", api_view)
    r.add_post("/api/markers", api_markers_set)
    r.add_delete("/api/markers", api_markers_clear)
    r.add_get("/api/search", api_search)
    r.add_get("/api/labels", api_labels)
    r.add_get("/api/place/{osm_id}", api_place)
    r.add_post("/api/route", api_route)
    r.add_delete("/api/route", api_route_clear)
    r.add_post("/api/route/adjust", api_route_adjust)
    r.add_post("/api/route/preview", api_route_preview)
    r.add_get("/api/route/prefs", api_route_prefs_get)
    r.add_post("/api/route/prefs", api_route_prefs)
    r.add_post("/api/reset", api_reset)
    r.add_get("/api/gps", api_gps)
    r.add_post("/api/gps/rescan", api_gps_rescan)
    r.add_get("/api/maps", api_maps_list)
    r.add_post("/api/maps/download", api_maps_download)
    r.add_get("/api/maps/status", api_maps_status)
    r.add_post("/api/maps/{region_id}/activate", api_maps_activate)
    r.add_post("/api/maps/{region_id}/reprocess", api_maps_reprocess)
    r.add_delete("/api/maps/{region_id}", api_maps_delete)
    r.add_get("/api/geofabrik/tree", api_geofabrik_tree)
    r.add_post("/api/geofabrik/refresh", api_geofabrik_refresh)
    r.add_get("/tiles/{map_id}/{z}/{x}/{y}.pbf", tiles_handler)
    r.add_get("/", index)
    r.add_get("/i18n.js", i18n_js)
    r.add_static("/", WEBUI_DIR, follow_symlinks=False)
    return app

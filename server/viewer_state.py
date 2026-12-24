# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Estado compartido del visor de mapas + bus de eventos (SSE).

El servidor MCP y la WebUI (o Maple) corren en el mismo proceso: las tools MCP
modifican este estado y todos los visores conectados a /api/events lo reciben
al instante. Un visor que se conecta tarde obtiene el estado actual con /api/state.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import map_manager

_lock = threading.Lock()
_loop: asyncio.AbstractEventLoop | None = None
_subscribers: set[asyncio.Queue] = set()

_state: dict[str, Any] = {
    "view": None,        # {"lat","lon","zoom"} | {"bbox":[w,s,e,n]}; None = centro del mapa activo
    "markers": [],
    "route": None,       # {"shape": [[lat,lon],…], "origin":…, "destination":…, "distance_km":…, "duration_min":…}
    "gps": None,         # última posición GPS válida
    "layers": [],        # capas de otros servidores (solo metadatos; el GeoJSON se pide a /api/layer)
    "prefs": {"mode": "auto", "prefer_trails": False},   # opciones de ruta elegidas en el visor
    "version": 0,
    "updated_at": 0.0,
}


def attach_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


# -- suscripción SSE ---------------------------------------------------------
def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def _deliver(event: dict) -> None:
    for q in list(_subscribers):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            pass


def publish(event: str, data: dict) -> None:
    """Seguro para llamar desde cualquier hilo."""
    ev = {"event": event, "data": data}
    if _loop and _loop.is_running():
        _loop.call_soon_threadsafe(_deliver, ev)


def _bump() -> int:
    with _lock:
        _state["version"] += 1
        _state["updated_at"] = time.time()
        return _state["version"]


# -- acciones -----------------------------------------------------------------
def get_state() -> dict:
    active = map_manager.get_active_map()
    with _lock:
        st = {k: (list(v) if isinstance(v, list) else v) for k, v in _state.items()}
    st["active_map"] = active["id"] if active else None
    st["default_view"] = _center_view(active)
    return st


def _center_view(m: dict | None) -> dict:
    if m and m.get("center"):
        c = m["center"]
        return {"lat": c["lat"], "lon": c["lon"], "zoom": c.get("zoom", 8)}
    return {"lat": 0.0, "lon": 0.0, "zoom": 2}


def set_view(lat: float | None = None, lon: float | None = None, zoom: float | None = None,
             bbox: list[float] | None = None) -> dict:
    if bbox:
        if len(bbox) != 4:
            raise ValueError("bbox debe ser [oeste, sur, este, norte]")
        view = {"bbox": [float(x) for x in bbox]}
    else:
        if lat is None or lon is None:
            raise ValueError("Indica lat y lon, o bbox")
        if not (-90 <= float(lat) <= 90 and -180 <= float(lon) <= 180):
            raise ValueError("Coordenadas fuera de rango")
        view = {"lat": float(lat), "lon": float(lon), "zoom": float(zoom) if zoom is not None else 12.0}
    with _lock:
        _state["view"] = view
    v = _bump()
    publish("view", {"view": view, "version": v})
    return view


def set_markers(markers: list[dict], replace: bool = True, fit: bool = True) -> list[dict]:
    clean = []
    for m in markers:
        if "lat" not in m or "lon" not in m:
            raise ValueError("Cada marcador necesita lat y lon")
        clean.append({
            "id": str(m.get("id") or f"m{len(clean)}"),
            "name": str(m.get("name") or ""),
            "type": str(m.get("type") or ""),
            "lat": float(m["lat"]), "lon": float(m["lon"]),
            "description": str(m.get("description") or ""),
        })
    with _lock:
        _state["markers"] = clean if replace else _state["markers"] + clean
        current = list(_state["markers"])
    v = _bump()
    publish("markers", {"markers": current, "fit": fit, "version": v})
    return current


def clear_markers() -> None:
    with _lock:
        _state["markers"] = []
    v = _bump()
    publish("markers", {"markers": [], "fit": False, "version": v})


def set_route(route: dict | None) -> None:
    with _lock:
        _state["route"] = route
    v = _bump()
    publish("route", {"route": route, "version": v})


ROUTE_KEYS = ("shape", "origin", "destination", "distance_km", "duration_min", "duration_text", "mode",
              "prefer_trails", "steps", "steps_total", "avoid", "via")
MODES3 = ("auto", "pedestrian", "bicycle")


def route_view(res: dict) -> dict:
    return {k: res.get(k) for k in ROUTE_KEYS}


def get_prefs() -> dict:
    with _lock:
        return dict(_state["prefs"])


def set_prefs(mode: str | None = None, prefer_trails: bool | None = None) -> dict:
    with _lock:
        if mode in MODES3:
            _state["prefs"]["mode"] = mode
        if prefer_trails is not None:
            _state["prefs"]["prefer_trails"] = bool(prefer_trails)
        prefs = dict(_state["prefs"])
    v = _bump()
    publish("prefs", {"prefs": prefs, "version": v})
    return prefs


def set_layers(metas: list[dict]) -> None:
    with _lock:
        _state["layers"] = list(metas)
    publish("layers", {"layers": list(metas)})


def set_gps(snap: dict | None) -> None:
    """Posición GPS para el visor (se llama desde el hilo del GPS, ~1 Hz)."""
    pos = None
    if snap and snap.get("fix") and snap.get("lat") is not None:
        pos = {k: snap.get(k) for k in ("lat", "lon", "altitude_m", "speed_kmh", "course_deg", "hdop",
                                        "satellites_used")}
    with _lock:
        _state["gps"] = pos
    publish("gps", {"gps": pos})


def reset(markers: bool = True, route: bool = True) -> None:
    """Deja el visor limpio (lo que se pide antes de una búsqueda o ruta nueva)."""
    with _lock:
        if markers:
            _state["markers"] = []
        if route:
            _state["route"] = None
    v = _bump()
    publish("reset", {"markers": markers, "route": route, "version": v})


def notify_map_installed(entry: dict) -> None:
    publish("map_installed", {"id": entry["id"], "name": entry.get("name"),
                              "center": entry.get("center"), "bounds": entry.get("bounds")})

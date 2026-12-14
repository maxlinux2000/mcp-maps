# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rutas A→B 100 % offline con Valhalla (pyvalhalla, multiplataforma).

El grafo se construye una sola vez desde el mismo PBF (valhalla_build_admins + valhalla_build_tiles)
en data/routing/<mapa>/. Después route() no necesita Internet.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

import i18n
import osm_engine
from config import load_config, tool_env

logger = logging.getLogger("routing")
LAYER = "routing"
MODES = {"auto": "auto", "car": "auto", "coche": "auto", "driving": "auto",
         "pedestrian": "pedestrian", "walk": "pedestrian", "walking": "pedestrian", "a pie": "pedestrian",
         "bicycle": "bicycle", "bike": "bicycle", "bici": "bicycle", "cycling": "bicycle",
         "motorcycle": "motorcycle", "moto": "motorcycle",
         "voiture": "auto", "auto ": "auto", "macchina": "auto", "automobile": "auto",
         "à pied": "pedestrian", "a piedi": "pedestrian", "piedi": "pedestrian",
         "vélo": "bicycle", "velo": "bicycle", "bicicletta": "bicycle"}
_actors: dict[str, Any] = {}
_lock = threading.Lock()


def _import():
    try:
        import valhalla
        return valhalla
    except ImportError:
        return None


def available() -> bool:
    return _import() is not None


def routing_dir(cfg: dict, rid: str) -> Path:
    return Path(cfg["routing_dir"]) / rid


def dir_size(cfg: dict, rid: str) -> int:
    """Bytes que ocupa ahora el grafo (se usa para estimar el progreso: Valhalla no escribe log)."""
    total = 0
    for root, _dirs, files in os.walk(routing_dir(cfg, rid)):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def is_ready(cfg: dict, rid: str) -> bool:
    return (routing_dir(cfg, rid) / "valhalla.json").is_file()


def _binary(valhalla, name: str) -> str:
    exe = Path(valhalla.__file__).parent / "bin" / (name + (".exe" if sys.platform.startswith("win") else ""))
    if exe.is_file():
        return str(exe)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"No se encuentra {name} (pip install pyvalhalla)")
    return found


# --------------------------------------------------------------------------
# Construcción del grafo
# --------------------------------------------------------------------------
def build_routing(pbf: Path, rid: str, cfg: dict | None = None,
                  note: Callable[[str], None] | None = None) -> int:
    cfg = cfg or load_config()
    note = note or (lambda m: None)
    valhalla = _import()
    if valhalla is None:
        raise RuntimeError(i18n.t("rt_unavailable"))
    d = routing_dir(cfg, rid)
    with _lock:
        _actors.pop(rid, None)
    shutil.rmtree(d, ignore_errors=True)
    tiles = d / "tiles"
    tiles.mkdir(parents=True, exist_ok=True)
    conf = valhalla.get_config(tile_extract="", tile_dir=str(tiles))
    conf["mjolnir"]["admin"] = str(d / "admins.sqlite")
    conf["mjolnir"]["timezone"] = str(d / "tz.sqlite")
    build_conf = d / "build.json"
    build_conf.write_text(json.dumps(conf, indent=1), encoding="utf-8")
    try:
        for label, tool in ((i18n.t("rt_build_admins"), "valhalla_build_admins"),
                            (i18n.t("rt_build_graph"), "valhalla_build_tiles")):
            note(label)
            r = subprocess.run([_binary(valhalla, tool), "-c", str(build_conf), str(pbf)],
                               capture_output=True, text=True, cwd=str(d), env=tool_env(),
                               stdin=subprocess.DEVNULL)
            if r.returncode != 0:
                raise RuntimeError(f"{tool} falló: {(r.stderr or r.stdout).strip()[-400:]}")
        n = sum(1 for _ in tiles.rglob("*.gph"))
        if n == 0:
            raise RuntimeError("Valhalla no generó teselas de rutas (¿el mapa no tiene carreteras?)")
        shutil.copy2(build_conf, d / "valhalla.json")      # marca de «listo»
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise
    conn = osm_engine._connect(cfg)
    osm_engine.mark_layer(conn, rid, pbf, LAYER, n)
    conn.commit()
    conn.close()
    logger.info("Grafo de rutas listo: %d teselas", n)
    return n


# --------------------------------------------------------------------------
# Cálculo
# --------------------------------------------------------------------------
def _actor(cfg: dict, rid: str):
    with _lock:
        a = _actors.get(rid)
        if a is None:
            valhalla = _import()
            a = valhalla.Actor(str(routing_dir(cfg, rid) / "valhalla.json"))
            _actors[rid] = a
        return a


def decode_polyline6(s: str) -> list[list[float]]:
    out, i, lat, lon = [], 0, 0, 0
    while i < len(s):
        for axis in (0, 1):
            shift = result = 0
            while True:
                b = ord(s[i]) - 63
                i += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        out.append([lat / 1e6, lon / 1e6])
    return out


def _pick_map(cfg: dict, pts: list[dict]) -> str | None:
    import map_manager
    ready = [m for m in map_manager.list_maps(cfg) if is_ready(cfg, m["id"])]
    if not ready:
        return None

    def covers(m):
        b = m.get("bounds")
        if not b:
            return True
        w, s, e, n = b
        return all(s <= p["lat"] <= n and w <= p["lon"] <= e for p in pts)
    ready.sort(key=lambda m: (not covers(m), not m.get("active")))
    return ready[0]["id"] if covers(ready[0]) else None


_LL = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*$")
_HERE = {"gps", "here", "aqui", "aquí", "mi posicion", "mi posición", "my location", "current location",
         "ubicacion actual", "ubicación actual", "posicion actual", "posición actual",
         "ma position", "position actuelle", "ici", "la mia posizione", "posizione attuale", "qui"}


def resolve_point(spec: Any, cfg: dict | None = None) -> dict:
    """lat/lon, 'lat,lon', id de lugar, nombre ('farmacia, Tielmes') o 'gps' → {'lat','lon','label','source'}."""
    cfg = cfg or load_config()
    if isinstance(spec, dict) and "lat" in spec and "lon" in spec:
        return {"lat": float(spec["lat"]), "lon": float(spec["lon"]),
                "label": str(spec.get("name") or f"{spec['lat']},{spec['lon']}"), "source": "coordinates"}
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError(i18n.t("empty_point"))
    s = spec.strip()
    m = _LL.match(s)
    if m:
        return {"lat": float(m.group(1)), "lon": float(m.group(2)), "label": s, "source": "coordinates"}
    if s.lower() in _HERE:
        import gps
        fix = gps.current_fix()
        if not fix:
            raise ValueError(i18n.t("gps_nofix"))
        return {"lat": fix["lat"], "lon": fix["lon"], "label": i18n.t("gps_label"), "source": "gps"}
    p = osm_engine.get_place_details(s, cfg) if re.match(r"^[\w-]+:[nwr]?\d+$", s) else None
    if p:
        return {"lat": p["lat"], "lon": p["lon"], "label": p["name"], "source": "place_id"}
    res = osm_engine.search(s, limit=5, cfg=cfg)
    if not res["results"]:
        raise ValueError(i18n.t("place_not_found", q=s))
    r = res["results"][0]
    out = {"lat": r["lat"], "lon": r["lon"], "label": r["name"], "source": "search",
           "municipality": r.get("municipality")}
    if res["count"] > 1:
        out["ambiguous"] = [f"{x['name']} ({x.get('municipality')})" for x in res["results"][1:4]]
    return out


def _pts(lst: Any) -> list[dict]:
    out = []
    for p in (lst or []):
        try:
            out.append({"lat": round(float(p["lat"]), 6), "lon": round(float(p["lon"]), 6)})
        except (KeyError, TypeError, ValueError):
            continue
    return out[:20]


def route(origin: Any, destination: Any, mode: str = "auto", cfg: dict | None = None,
          max_steps: int = 30, prefer_trails: bool = False,
          avoid: list | None = None, via: list | None = None) -> dict:
    """avoid: puntos cuya vía hay que evitar (Valhalla exclude_locations); via: puntos por los que debe pasar, en orden."""
    cfg = cfg or load_config()
    if not available():
        return {"error": i18n.t("rt_unavailable")}
    try:
        a, b = resolve_point(origin, cfg), resolve_point(destination, cfg)
    except ValueError as e:
        return {"error": str(e)}
    costing = MODES.get(str(mode or "auto").lower().strip(), "auto")
    rid = _pick_map(cfg, [a, b])
    if not rid:
        return {"error": i18n.t("no_graph"),
                "origin": a, "destination": b}
    avoid, via = _pts(avoid), _pts(via)
    req = {"locations": [{"lat": a["lat"], "lon": a["lon"]}]
                        + [{"lat": v["lat"], "lon": v["lon"], "type": "through"} for v in via]
                        + [{"lat": b["lat"], "lon": b["lon"]}],
           "costing": costing, "directions_options": {"language": {"es": "es-ES", "en": "en-US", "fr": "fr-FR", "it": "it-IT"}[i18n.lang()], "units": "kilometers"}}
    if avoid:
        req["exclude_locations"] = [{"lat": x["lat"], "lon": x["lon"]} for x in avoid]
    trail_note = None
    if prefer_trails:
        if costing == "pedestrian":
            req["costing_options"] = {"pedestrian": {"use_trails": 1.0}}
        elif costing == "bicycle":
            req["costing_options"] = {"bicycle": {"bicycle_type": "Mountain", "use_roads": 0.0,
                                                  "avoid_bad_surfaces": 0.0}}
        else:
            trail_note = i18n.t("note_trails_car")
    try:
        with _lock_for(rid):
            raw = _actor(cfg, rid).route(req)
        res = json.loads(raw) if isinstance(raw, str) else raw
    except Exception as e:
        msg = str(e)
        if "No suitable edges" in msg:
            msg = i18n.t("too_far", mode=costing)
        elif "No path could be found" in msg:
            msg = i18n.t("no_path_adjust") if (avoid or via) else i18n.t("no_path")
        return {"error": msg, "origin": a, "destination": b}

    trip = res["trip"]
    summ = trip["summary"]
    steps = [{"text": m["instruction"], "km": round(m.get("length", 0), 2)}
             for leg in trip["legs"] for m in leg["maneuvers"]]
    total_steps = len(steps)
    if total_steps > max_steps:
        h = max_steps // 2
        steps = steps[:h] + [{"text": f"… {total_steps - 2 * h} … ", "km": None}] + steps[-h:]
    shape: list[list[float]] = []
    for leg in trip["legs"]:
        shape += decode_polyline6(leg["shape"])
    if len(shape) > 4000:
        stride = len(shape) // 4000 + 1
        shape = shape[::stride] + [shape[-1]]
    mins = round(summ["time"] / 60)
    return {
        "ok": True, "mode": costing, "map": rid,
        "prefer_trails": bool(prefer_trails and not trail_note),
        "origin": a, "destination": b, "avoid": avoid, "via": via,
        "distance_km": round(summ["length"], 1),
        "duration_min": mins,
        "duration_text": f"{mins // 60} h {mins % 60} min" if mins >= 60 else f"{mins} min",
        "steps_total": total_steps, "steps": steps,
        "shape": shape,
        "note": i18n.t("note_offline")
                + (" " + trail_note if trail_note else "")
                + (" " + i18n.t("note_avoid") if avoid else "")
                + (" " + i18n.t("note_trails") if prefer_trails and not trail_note else ""),
    }


_rid_locks: dict[str, threading.Lock] = {}


def _lock_for(rid: str) -> threading.Lock:
    with _lock:
        return _rid_locks.setdefault(rid, threading.Lock())

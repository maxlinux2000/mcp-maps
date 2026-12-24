# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Capas que otros servidores MCP de este equipo ofrecen para dibujarse en el mapa (p. ej. los avisos de mcp-meteo).

Descubrimiento automático, sin configurar puertos: cada servidor de `~/IA/MCP/<carpeta>/` escribe su `mcp.json` con el
puerto real en cada arranque (contrato de KASAII). Un servidor que quiera una capa añade ahí:

    "layers": [{"id": "meteo-alerts", "url": "http://127.0.0.1:10090/avisos.geojson", "kind": "alerts",
                "title": {"es": "Avisos meteorológicos", "en": "Weather alerts"}, "refresh_s": 60}]

MCP-Maps descarga el GeoJSON (el navegador nunca habla con el otro servidor), lo valida y lo reparte al visor. Reglas:
- Solo direcciones de ESTE equipo (127.0.0.1 / localhost / ::1), solo GET, con límites de tamaño.
- Si el otro servidor está apagado la capa desaparece; nunca se inventa nada.
- `warnings_at` NUNCA dice «no hay avisos» con datos ausentes, antiguos o sin cobertura declarada.
Formato completo para quien publica una capa: docs/capas.md.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import config
import viewer_state

logger = logging.getLogger("layers")

SCAN_S = 60                       # cada cuánto se vuelven a leer los mcp.json de las demás carpetas
MAX_MCP_JSON = 64_000
MAX_BYTES = 5_000_000
MAX_FEATURES = 5000
MAX_COORDS = 400_000
KINDS = ("alerts", "geojson")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,47}$")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
GEOMS = {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}
LEVELS = {"yellow": 1, "amarillo": 1, "1": 1, "moderate": 1, "orange": 2, "naranja": 2, "2": 2, "severe": 2,
          "red": 3, "rojo": 3, "3": 3, "extreme": 3}
LEVEL_NAME = {1: "yellow", 2: "orange", 3: "red"}
EDGE_DEG = 0.02                   # ≈ 2 km

_lock = threading.RLock()
_layers: dict[str, dict] = {}     # clave "carpeta/id" → capa
_stop = threading.Event()
_thread: threading.Thread | None = None
_roots: list[Path] = []


# --------------------------------------------------------------------------
# Validación
# --------------------------------------------------------------------------
def valid_url(url: Any) -> bool:
    try:
        u = urllib.parse.urlparse(str(url))
        return (u.scheme in ("http", "https") and (u.hostname or "").lower() in LOOPBACK and bool(u.port)
                and not u.username and not u.password)
    except ValueError:
        return False


def _title(t: Any, fallback: str) -> dict:
    if isinstance(t, str) and t.strip():
        return {"es": t.strip()[:80]}
    if isinstance(t, dict):
        out = {str(k)[:5]: str(v).strip()[:80] for k, v in t.items() if isinstance(v, str) and v.strip()}
        if out:
            return out
    return {"es": fallback}


def _decl(folder: str, d: Any) -> dict | None:
    """Una entrada de `layers` de un mcp.json ajeno → declaración limpia, o None si no es válida."""
    if not isinstance(d, dict) or not ID_RE.match(str(d.get("id", ""))) or d.get("kind") not in KINDS:
        return None
    if not valid_url(d.get("url")):
        return None
    try:
        refresh = int(d.get("refresh_s", 60))
    except (TypeError, ValueError):
        refresh = 60
    return {"key": f"{folder}/{d['id']}", "id": d["id"], "folder": folder, "url": str(d["url"]), "kind": d["kind"],
            "title": _title(d.get("title"), d["id"]), "refresh_s": max(15, min(3600, refresh))}


def _num(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _coords(c: Any, depth: int, count: list[int]) -> None:
    if depth == 0:
        if not (isinstance(c, list) and len(c) >= 2 and _num(c[0]) and _num(c[1])
                and -180 <= c[0] <= 180 and -90 <= c[1] <= 90):
            raise ValueError("coordenada inválida")
        count[0] += 1
        if count[0] > MAX_COORDS:
            raise ValueError("demasiados puntos")
        return
    if not isinstance(c, list):
        raise ValueError("geometría inválida")
    for x in c:
        _coords(x, depth - 1, count)


_DEPTH = {"Point": 0, "MultiPoint": 1, "LineString": 1, "MultiLineString": 2, "Polygon": 2, "MultiPolygon": 3}


def _props(p: Any) -> dict:
    out: dict[str, Any] = {}
    if isinstance(p, dict):
        for k, v in list(p.items())[:40]:
            k = str(k)[:40]
            if isinstance(v, str):
                out[k] = v[:1000]
            elif isinstance(v, bool) or _num(v):
                out[k] = v
            elif isinstance(v, list) and all(isinstance(i, str) for i in v):
                out[k] = [i[:200] for i in v[:20]]
    return out


def _bboxes(c: Any) -> list[list[float]]:
    out = []
    if isinstance(c, list):
        for b in c[:50]:
            if isinstance(b, list) and len(b) == 4 and all(_num(x) for x in b):
                out.append([float(x) for x in b])
    return out


def sanitize(obj: Any, kind: str) -> dict:
    """GeoJSON de otro servidor → versión limpia (o ValueError). Nada del original llega al visor sin pasar por aquí."""
    if not isinstance(obj, dict) or obj.get("type") != "FeatureCollection" or not isinstance(obj.get("features"), list):
        raise ValueError("no es un FeatureCollection")
    if len(obj["features"]) > MAX_FEATURES:
        raise ValueError("demasiados elementos")
    count, feats = [0], []
    for f in obj["features"]:
        g = f.get("geometry") if isinstance(f, dict) else None
        if not isinstance(g, dict) or g.get("type") not in GEOMS:
            continue
        _coords(g.get("coordinates"), _DEPTH[g["type"]], count)
        pr = _props(f.get("properties"))
        if kind == "alerts":
            lv = LEVELS.get(str(pr.get("level", "")).strip().lower())
            if lv is None:
                continue                              # sin nivel conocido no es un aviso
            pr["_level"] = lv
        feats.append({"type": "Feature", "properties": pr, "geometry": {"type": g["type"], "coordinates": g["coordinates"]}})
    if kind == "alerts":
        feats.sort(key=lambda f: f["properties"]["_level"])      # el más grave se dibuja encima
    s = lambda k: str(obj.get(k) or "")[:200] or None
    try:
        max_age = max(1, min(1440, int(obj.get("max_age_min", 60))))
    except (TypeError, ValueError):
        max_age = 60
    return {"type": "FeatureCollection", "features": feats, "attribution": s("attribution"), "source": s("source"),
            "updated": s("updated"), "checked": s("checked"), "max_age_min": max_age,
            "coverage": _bboxes(obj.get("coverage"))}


# --------------------------------------------------------------------------
# Descubrimiento y descarga
# --------------------------------------------------------------------------
def _scan_roots() -> list[Path]:
    roots: list[Path] = []
    for r in (config.PROJECT_ROOT.parent, Path(os.environ["IA_DIR"]) / "MCP" if os.environ.get("IA_DIR") else None):
        if r and r.is_dir() and r not in roots:
            roots.append(r)
    return roots


def discover() -> dict[str, dict]:
    found: dict[str, dict] = {}
    me = config.PROJECT_ROOT.resolve()
    for root in _roots or _scan_roots():
        try:
            dirs = sorted(p for p in root.iterdir() if p.is_dir())
        except OSError:
            continue
        for d in dirs:
            if d.name.startswith(".") or d.resolve() == me:
                continue
            f = d / "mcp.json"
            try:
                if not f.is_file() or f.stat().st_size > MAX_MCP_JSON:
                    continue
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(data, dict) or data.get("enabled") is False or not isinstance(data.get("layers"), list):
                continue
            for raw in data["layers"][:10]:
                decl = _decl(d.name, raw)
                if decl:
                    found.setdefault(decl["key"], decl)
    return found


class _Loopback(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not valid_url(newurl):
            raise urllib.error.URLError("redirección fuera de este equipo")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url: str) -> bytes:
    if not valid_url(url):
        raise ValueError("URL no permitida")
    opener = urllib.request.build_opener(_Loopback)
    req = urllib.request.Request(url, headers={"Accept": "application/geo+json, application/json", "User-Agent": "mcp-maps"})
    with opener.open(req, timeout=5) as r:
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("respuesta demasiado grande")
    return data


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _meta(L: dict) -> dict:
    return {"id": L["key"], "title": L["title"], "kind": L["kind"], "status": L["status"], "version": L["version"],
            "checked_at": L.get("checked_at"), "source_checked": (L.get("data") or {}).get("checked"),
            "attribution": (L.get("data") or {}).get("attribution"), "count": len((L.get("data") or {}).get("features", []))}


def _publish() -> None:
    with _lock:
        metas = [_meta(L) for L in _layers.values()]
    viewer_state.set_layers(metas)


def refresh_one(L: dict) -> None:
    """Una descarga. Si falla: se conserva el dato anterior un rato («stale») y después desaparece."""
    now = time.time()
    try:
        raw = _fetch(L["url"])
        data = sanitize(json.loads(raw.decode("utf-8")), L["kind"])
        sig = json.dumps(data["features"], sort_keys=True, separators=(",", ":"))   # la hora de consulta no repinta
        with _lock:
            if sig != L.get("sig"):
                L["version"] += 1
                L["sig"] = sig
            L.update(data=data, status="ok", error=None, fails=0, last_ok=now, checked_at=_now_iso())
    except Exception as e:                                     # apagado, formato nuevo, demasiado grande…
        with _lock:
            L["fails"] = L.get("fails", 0) + 1
            L["error"] = str(e)[:200]
            grace = max(3 * L["refresh_s"], 120)
            if L.get("data") and now - L.get("last_ok", 0) <= grace:
                L["status"] = "stale"
            elif L.get("data") is not None or L["status"] != "unavailable":
                L.update(data=None, sig=None, status="unavailable", version=L["version"] + 1)
        logger.info("Capa %s no disponible: %s", L["key"], e)


def _sync() -> None:
    found = discover()
    with _lock:
        for k in [k for k in _layers if k not in found]:
            del _layers[k]
        for k, decl in found.items():
            if k in _layers:
                _layers[k].update({x: decl[x] for x in ("url", "kind", "title", "refresh_s")})
            else:
                _layers[k] = {**decl, "status": "unavailable", "version": 0, "data": None, "next": 0.0, "fails": 0}


def tick() -> None:
    """Un paso del actualizador: revisa carpetas y descarga las capas que toquen."""
    _sync()
    with _lock:
        due = [L for L in _layers.values() if L["next"] <= time.time()]
    before = json.dumps([_meta(L) for L in _layers.values()], sort_keys=True)
    for L in due:
        refresh_one(L)
        L["next"] = time.time() + L["refresh_s"]
    if json.dumps([_meta(L) for L in _layers.values()], sort_keys=True) != before or not due:
        _publish()


def _loop() -> None:
    last_scan = 0.0
    while not _stop.is_set():
        try:
            if time.time() - last_scan >= SCAN_S or any(L["next"] <= time.time() for L in list(_layers.values())):
                last_scan = time.time() if time.time() - last_scan >= SCAN_S else last_scan
                tick()
        except Exception:
            logger.exception("Error al actualizar las capas")
        _stop.wait(2)


def start(cfg: dict | None = None) -> None:
    global _thread
    with _lock:
        if _thread and _thread.is_alive():
            return
        _stop.clear()
        _thread = threading.Thread(target=_loop, name="layers", daemon=True)
        _thread.start()


def stop() -> None:
    global _thread
    _stop.set()
    t, _thread = _thread, None
    if t and t.is_alive():
        t.join(timeout=3)


def list_meta() -> list[dict]:
    with _lock:
        return [_meta(L) for L in _layers.values()]


def get_data(key: str) -> dict | None:
    with _lock:
        L = _layers.get(key)
        return L["data"] if L and L.get("data") is not None else None


# --------------------------------------------------------------------------
# warnings_at: ¿hay avisos en este punto? (solo lee las capas «alerts»)
# --------------------------------------------------------------------------
_geo_cache: dict[tuple[str, int], list] = {}


def _geoms(key: str, version: int, data: dict) -> list:
    from shapely.geometry import shape
    from shapely.prepared import prep
    ck = (key, version)
    if ck not in _geo_cache:
        for old in [k for k in _geo_cache if k[0] == key]:
            del _geo_cache[old]
        out = []
        for f in data["features"]:
            g = shape(f["geometry"])
            out.append((f["properties"], g, prep(g)))
        _geo_cache[ck] = out
    return _geo_cache[ck]


def _iso(s: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).strip().replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _when(p: dict) -> str | None:
    a, b = _iso(p.get("onset")), _iso(p.get("expires"))
    if not a or not b:
        return None
    off = a.strftime("%z")
    end = b.strftime("%H:%M") if a.date() == b.date() else b.strftime("%Y-%m-%d %H:%M")
    return f"{a:%Y-%m-%d %H:%M} – {end}" + (f" (UTC{off[:3]}:{off[3:]})" if off else "")


def _view(p: dict, source: str, near: bool = False) -> dict:
    out = {"level": LEVEL_NAME[p["_level"]], "phenomenon": p.get("phenomenon_name") or p.get("phenomenon"),
           "zone": p.get("zone") or ", ".join((p.get("areas") or [])[:3]), "when": _when(p), "from": p.get("onset"),
           "until": p.get("expires"), "title": p.get("title") or p.get("headline"), "measure": p.get("measure"),
           "probability": p.get("probability"), "details": p.get("description"), "coastal": p.get("coastal"),
           "source": p.get("source") or source}
    out = {k: v for k, v in out.items() if v not in (None, "")}
    if near:
        out["note"] = ("The point is OUTSIDE this warning zone but within ~2 km of its edge; zone borders are only "
                       "approximate.")
    return out


def at_point(lat: float, lon: float, since: str | None = None, until: str | None = None,
             now: datetime | None = None) -> dict:
    from shapely.geometry import Point
    now = now or datetime.now().astimezone()
    try:
        a = _iso(since) or now
        b = _iso(until) or (a + timedelta(hours=24))
        if a.tzinfo is None:
            a = a.astimezone()
        if b.tzinfo is None:
            b = b.astimezone()
    except Exception:
        return {"status": "error", "warnings": [], "message": "since/until must be ISO 8601 date-times."}
    base = {"point": {"lat": round(lat, 5), "lon": round(lon, 5)}}
    with _lock:
        alerts = [L for L in _layers.values() if L["kind"] == "alerts"]
    live = [L for L in alerts if L.get("data") is not None]
    if not live:
        why = ("the weather server (mcp-meteo) does not publish alerts or is not running" if not alerts else
               "the weather server did not answer: " + str(alerts[0].get("error") or "unavailable"))
        return {**base, "status": "no_data", "warnings": [], "message":
                f"I cannot confirm: {why}. Tell the user to start the weather server (mcp-meteo) and use ITS tools "
                "for weather. Do NOT say there are no warnings."}
    pt = Point(lon, lat)
    hits, near, covered_fresh, covered_stale, any_cov, sources = [], [], False, False, False, []
    for L in live:
        d = L["data"]
        name = d.get("source") or L["folder"]
        sources.append({"source": name, "attribution": d.get("attribution"), "checked": d.get("checked"),
                        "updated": d.get("updated")})
        chk = _iso(d.get("checked"))
        fresh = bool(chk) and L["status"] == "ok" and (now - (chk if chk.tzinfo else chk.astimezone())).total_seconds() <= d["max_age_min"] * 60
        cov = d.get("coverage") or []
        any_cov = any_cov or bool(cov)
        inside = any(w <= lon <= e and s <= lat <= n for w, s, e, n in cov)
        got = False
        for p, g, pg in _geoms(L["key"], L["version"], d):
            on, ex = _iso(p.get("onset")), _iso(p.get("expires"))
            if (on and on > b) or (ex and ex < a):
                continue
            if pg.intersects(pt):
                hits.append((p, name, fresh)); got = True
            elif g.distance(pt) < EDGE_DEG:
                near.append((p, name, fresh))
        if inside or got:
            covered_fresh |= fresh
            covered_stale |= not fresh
    srt = lambda t: (-t[0]["_level"], str(t[0].get("onset", "")))
    res: dict[str, Any] = {**base, "window": {"from": a.isoformat(timespec="minutes"), "to": b.isoformat(timespec="minutes")},
                           "warnings": [_view(p, n) for p, n, _ in sorted(hits, key=srt)], "sources": sources}
    if near:
        res["nearby_zones"] = [_view(p, n, True) for p, n, _ in sorted(near, key=srt)]
    if covered_fresh:
        res["status"] = "ok"
        res["message"] = (f"{len(res['warnings'])} warning(s) apply to this point in the window. Report level, phenomenon, "
                          "zone and when exactly as given and name the source. Levels: yellow < orange < red."
                          if res["warnings"] else
                          "No warning (yellow, orange or red) covers this point in the window, according to the sources "
                          "listed (with the check time given). Zone borders are approximate. Name the source.")
    elif covered_stale:
        res["status"] = "stale"
        res["message"] = ("WARNING: the weather data may be outdated. Report the warnings below as of their check time and "
                          "say plainly that you CANNOT confirm there are no others.")
    elif any_cov:
        res["status"] = "outside_coverage"
        res["warnings"] = []
        res["message"] = ("This point is outside the area the connected weather sources cover. I cannot say whether there "
                          "are warnings there. Do NOT say there are none.")
    else:
        res["status"] = "unknown_coverage"
        res["message"] = ("The weather source did not say which area it covers, so I cannot confirm the absence of warnings "
                          "here. Do NOT say there are none.")
    return res

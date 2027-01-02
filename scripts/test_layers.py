#!/usr/bin/env python3
# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de las capas de otros servidores (descubrimiento por mcp.json, validación, descarga, warnings_at).
Usa un servidor HTTP falso en 127.0.0.1 y avisos reales de AEMET guardados (scripts/fixtures/capas, © AEMET).
Sin Internet. Uso: python scripts/test_layers.py   (necesita `shapely`: el entorno del servidor)."""
from __future__ import annotations

import copy
import http.server
import json
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
import layers  # noqa: E402

# La consola de Windows usa cp1252 y no sabe imprimir «→», «✓»…: salida siempre en UTF-8
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

NOW = datetime.fromisoformat("2026-12-20T09:58:00+01:00")
DOC = json.loads((ROOT / "scripts/fixtures/capas/alertas-aemet-real.geojson").read_text(encoding="utf-8"))
fails: list[str] = []


def check(name: str, ok: bool, extra: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {extra}"))
    if not ok:
        fails.append(name)


# ---- servidor falso de mcp-meteo -----------------------------------------------------------------------------
BODY: dict = {"doc": None, "raw": None, "redirect": None}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if BODY["redirect"]:
            self.send_response(302)
            self.send_header("Location", BODY["redirect"])
            self.end_headers()
            return
        raw = BODY["raw"] if BODY["raw"] is not None else json.dumps(BODY["doc"]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/geo+json")
        self.end_headers()
        self.wfile.write(raw)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()


def doc(checked_min_ago: float = 5, **kw) -> dict:
    d = copy.deepcopy(DOC)
    d["checked"] = (NOW - timedelta(minutes=checked_min_ago)).isoformat()
    d.update(kw)
    return d


def reset(layer: dict) -> None:
    layers._geo_cache.clear()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    url = f"http://127.0.0.1:{PORT}/avisos.geojson"

    def mk(folder: str, mcp: dict) -> None:
        (root / folder).mkdir(exist_ok=True)
        (root / folder / "mcp.json").write_text(json.dumps(mcp))
    mk("meteo", {"enabled": True, "port": 1, "layers": [
        {"id": "meteo-alerts", "url": url, "kind": "alerts", "title": {"es": "Avisos", "en": "Alerts"}, "refresh_s": 5},
        {"id": "externa", "url": "http://example.com/x.geojson", "kind": "alerts"},          # no es de este equipo
        {"id": "sin-puerto", "url": "http://127.0.0.1/x", "kind": "alerts"},
        {"id": "MAL ID", "url": url, "kind": "alerts"},
        {"id": "raro", "url": url, "kind": "script"},
        "basura", 7]})
    mk("apagado", {"enabled": False, "layers": [{"id": "x", "url": url, "kind": "alerts"}]})
    mk(".oculta", {"layers": [{"id": "x", "url": url, "kind": "alerts"}]})
    mk("sinlayers", {"port": 5})
    (root / "roto").mkdir()
    (root / "roto" / "mcp.json").write_text("{no es json")
    layers._roots[:] = [root]

    found = layers.discover()
    check("descubre solo la capa válida de mcp-meteo (ignora URL ajena, sin puerto, id/kind inválidos, enabled=false, .ocultas, JSON roto)",
          list(found) == ["meteo/meteo-alerts"], str(list(found)))
    check("refresh_s se limita a ≥ 15 s", found["meteo/meteo-alerts"]["refresh_s"] == 15)

    # ---- validación (sanitize) ----------------------------------------------------------------------------
    clean = layers.sanitize(doc(), "alerts")
    check("sanitize: 6 avisos, ordenados de menos a más grave (el rojo se pinta encima)",
          len(clean["features"]) == 6 and [f["properties"]["_level"] for f in clean["features"]] == sorted(f["properties"]["_level"] for f in clean["features"])
          and clean["features"][-1]["properties"]["_level"] == 3)
    bad = doc()
    bad["features"].append({"type": "Feature", "properties": {"level": "azul", "x": {"a": 1}}, "geometry": bad["features"][0]["geometry"]})
    bad["features"].append({"type": "Feature", "properties": {"level": "rojo"}, "geometry": {"type": "GeometryCollection", "geometries": []}})
    check("sanitize: descarta lo que no tiene nivel conocido o geometría permitida", len(layers.sanitize(bad, "alerts")["features"]) == 6)
    p = copy.deepcopy(DOC["features"][0])
    p["properties"].update(nested={"a": 1}, big="x" * 5000, fn=[1, 2])
    c = layers.sanitize({"type": "FeatureCollection", "features": [p]}, "alerts")["features"][0]["properties"]
    check("sanitize: propiedades anidadas fuera y textos largos recortados", "nested" not in c and "fn" not in c and len(c["big"]) == 1000)
    for name, obj in (("no FeatureCollection", {"type": "Feature"}), ("coordenada fuera de rango",
                       {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"level": "rojo"},
                        "geometry": {"type": "Point", "coordinates": [500, 0]}}]}),
                      ("demasiados elementos", {"type": "FeatureCollection", "features": [{}] * (layers.MAX_FEATURES + 1)}),
                      ("coordenada NaN", {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                        "geometry": {"type": "Point", "coordinates": [float("nan"), 0]}}]})):
        try:
            layers.sanitize(obj, "geojson")
            check(f"sanitize rechaza: {name}", False)
        except ValueError:
            check(f"sanitize rechaza: {name}", True)

    for u, ok in ((url, True), ("http://localhost:9/x", True), ("http://[::1]:9/x", True), ("https://127.0.0.1:9/x", True),
                  ("http://example.com:80/x", False), ("http://127.0.0.1/x", False), ("http://127.0.0.1.evil.com:9/x", False),
                  ("http://user:pw@127.0.0.1:9/x", False), ("file:///etc/passwd", False), ("ftp://127.0.0.1:9/x", False)):
        check(f"URL {'permitida' if ok else 'rechazada'}: {u}", layers.valid_url(u) is ok)

    # ---- descarga ----------------------------------------------------------------------------------------------
    BODY["doc"] = doc()
    layers.tick()
    L = layers._layers["meteo/meteo-alerts"]
    check("descarga: status ok, 6 avisos, versión 1", L["status"] == "ok" and len(L["data"]["features"]) == 6 and L["version"] == 1, str(L["status"]) + str(L.get("error")))
    m = layers.list_meta()[0]
    check("metadatos para el visor: título por idioma y sin el GeoJSON", m["title"]["en"] == "Alerts" and "data" not in m and m["count"] == 6)
    L["next"] = 0
    layers.tick()
    check("mismo contenido: la versión no cambia (el visor no repinta)", L["version"] == 1)
    d2 = doc()
    d2["features"] = d2["features"][:3]
    BODY["doc"] = d2
    L["next"] = 0
    layers.tick()
    check("contenido nuevo: la versión sube", L["version"] == 2 and len(L["data"]["features"]) == 3)
    BODY["doc"] = doc()
    L["next"] = 0
    layers.tick()

    # ---- límites y seguridad de la descarga -------------------------------------------------------------------------
    for name, mut in (("respuesta de más de 5 MB", lambda: BODY.update(raw=b"x" * (layers.MAX_BYTES + 10))),
                      ("no es JSON", lambda: BODY.update(raw=b"<html>hola</html>")),
                      ("redirección fuera de este equipo", lambda: BODY.update(raw=None, redirect="http://example.com/x"))):
        mut()
        try:
            layers._fetch(url) if name != "no es JSON" else json.loads(layers._fetch(url).decode())
            check(f"rechaza: {name}", False)
        except Exception:
            check(f"rechaza: {name}", True)
        BODY.update(raw=None, redirect=None)

    # ---- warnings_at ---------------------------------------------------------------------------------------------
    from shapely.geometry import shape
    BODY["doc"] = doc()
    L["next"] = 0
    layers.tick()
    feats = [f for f in L["data"]["features"] if f["properties"]["phenomenon"] == "VI" and not f["properties"]["coastal"]
             and f["properties"]["_level"] == 2]
    g = shape(feats[0]["geometry"])
    pt = g.representative_point()
    r = layers.at_point(pt.y, pt.x, now=NOW)
    check("punto dentro de una zona real → ok y aviso naranja de viento con su fuente",
          r["status"] == "ok" and any(w["level"] == "orange" and w.get("source") == "AEMET" for w in r["warnings"]), json.dumps(r)[:300])
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("punto en la cobertura sin avisos → ok y sin avisos, con aviso de precisión", r["status"] == "ok" and r["warnings"] == [] and "approximate" in r["message"])
    r = layers.at_point(48.85, 2.35, now=NOW)
    check("fuera de la cobertura declarada → NUNCA «no hay avisos»", r["status"] == "outside_coverage" and "Do NOT say there are none" in r["message"])
    r = layers.at_point(pt.y, g.bounds[0] - 0.012 - 0.0, now=NOW) if False else layers.at_point(pt.y, g.bounds[0] - 0.012, now=NOW)
    check("justo fuera del borde: lo anota como zona cercana", any("edge" in x.get("note", "") for x in r.get("nearby_zones", [])), json.dumps(r)[:300])

    BODY["doc"] = doc(checked_min_ago=180)
    L["next"] = 0
    layers.tick()
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("datos de la fuente de hace 3 h → stale: no se puede confirmar la ausencia", r["status"] == "stale" and "CANNOT confirm" in r["message"], r["status"])
    BODY["doc"] = doc(checked=None)
    L["next"] = 0
    layers.tick()
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("la fuente no dice cuándo comprobó → no se da por fresco", r["status"] == "stale")
    BODY["doc"] = doc(coverage=[])
    L["next"] = 0
    layers.tick()
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("sin cobertura declarada → unknown_coverage (no se puede confirmar)", r["status"] == "unknown_coverage" and "Do NOT say there are none" in r["message"])

    BODY["doc"] = doc()
    L["next"] = 0
    layers.tick()
    ceuta = [f for f in L["data"]["features"] if "Ceuta" in f["properties"]["areas"]][0]
    cp = shape(ceuta["geometry"]).representative_point()
    check("aviso caducado: no aparece ahora", layers.at_point(cp.y, cp.x, now=NOW)["warnings"] == [])
    check("aviso caducado: aparece si se pregunta por su periodo",
          len(layers.at_point(cp.y, cp.x, since="2026-12-19T13:00:00+01:00", until="2026-12-19T14:00:00+01:00", now=NOW)["warnings"]) == 1)
    lp = [f for f in L["data"]["features"] if f["properties"]["onset"].endswith("+00:00")][0]
    pp = shape(lp["geometry"]).representative_point()
    r = layers.at_point(pp.y, pp.x, since="2026-12-21T01:00:00+00:00", until="2026-12-21T02:00:00+00:00", now=NOW)
    check("Canarias (+00:00) en su ventana → aviso costero", r["status"] == "ok" and len(r["warnings"]) == 1 and r["warnings"][0]["coastal"])

    # ---- mcp-meteo apagado ---------------------------------------------------------------------------------------
    srv.shutdown(); srv.server_close()
    L["next"] = 0
    layers.tick()
    check("servidor apagado: se conserva un rato el dato (stale) y la capa sigue", L["status"] == "stale" and L["data"] is not None)
    r = layers.at_point(40.4168, -3.7038, now=datetime.now().astimezone())
    check("con la fuente apagada y su dato ya viejo, NO afirma «sin avisos»", r["status"] != "ok", r["status"])
    L["last_ok"] = time.time() - 10_000
    L["next"] = 0
    layers.tick()
    check("pasado el margen la capa desaparece (unavailable) y la versión cambia", L["status"] == "unavailable" and L["data"] is None)
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("sin datos → no_data («No puedo confirmarlo») y manda a usar mcp-meteo", r["status"] == "no_data" and "mcp-meteo" in r["message"])
    (root / "meteo" / "mcp.json").unlink()
    layers.tick()
    check("al desaparecer el servidor (sin mcp.json) la capa se quita", layers.list_meta() == [])
    r = layers.at_point(40.4168, -3.7038, now=NOW)
    check("sin ninguna capa de avisos → no_data", r["status"] == "no_data")

print()
if fails:
    print(f"{len(fails)} comprobaciones fallidas")
    sys.exit(1)
print("Todas las comprobaciones de capas son correctas")

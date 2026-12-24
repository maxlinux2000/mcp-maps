# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Búsqueda sobre datos OSM locales (SQLite construido a partir del PBF descargado)."""
from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Callable

import i18n
from config import load_config, ensure_dirs, tmp_dir, find_tool, tool_env

logger = logging.getLogger("osm_engine")

# Nodos con nombre que interesa indexar
TAG_FILTERS = [
    "n/place", "n/amenity", "n/tourism", "n/shop", "n/historic", "n/natural",
    "n/leisure", "n/railway=station", "n/aeroway=aerodrome", "n/public_transport=station",
]
TYPE_KEYS = ["place", "amenity", "tourism", "shop", "historic", "natural", "leisure",
             "railway", "aeroway", "public_transport"]

# Qué tipos de place se muestran como etiqueta según el zoom
LABEL_CLASSES = [
    (0, {"city"}),
    (7, {"city", "town"}),
    (10, {"city", "town", "village"}),
    (12, {"city", "town", "village", "suburb", "hamlet"}),
    (14, {"city", "town", "village", "suburb", "hamlet", "neighbourhood", "quarter"}),
]


INSERT_SQL = ("INSERT OR REPLACE INTO places "
              "(id,name,name_norm,type,lat,lon,population,capital,tags_json,region_id) "
              "VALUES (?,?,?,?,?,?,?,?,?,?)")


def _db_path(cfg: dict | None = None) -> Path:
    cfg = cfg or load_config()
    return Path(cfg["db_dir"]) / "places.db"


def _connect(cfg: dict | None = None) -> sqlite3.Connection:
    cfg = cfg or load_config()
    ensure_dirs(cfg)
    conn = sqlite3.connect(str(_db_path(cfg)))
    conn.row_factory = sqlite3.Row
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    # Migración: la versión anterior creaba otra tabla (con datos de ejemplo). Se descarta.
    cols = [r[1] for r in conn.execute("PRAGMA table_info(places)")]
    if cols and "population" not in cols:
        conn.execute("DROP TABLE places")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS places (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            name_norm TEXT,
            type TEXT,
            lat REAL,
            lon REAL,
            population INTEGER,
            capital INTEGER DEFAULT 0,
            tags_json TEXT,
            region_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS regions (
            region_id TEXT PRIMARY KEY, pbf_size INTEGER, pbf_mtime INTEGER,
            places INTEGER, indexed_at TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS region_layers (
            region_id TEXT, layer TEXT, pbf_size INTEGER, pbf_mtime INTEGER,
            count INTEGER, indexed_at TEXT, PRIMARY KEY (region_id, layer)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS streets (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, name_norm TEXT, class TEXT,
            lat REAL, lon REAL, minlat REAL, minlon REAL, maxlat REAL, maxlon REAL, region_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            id TEXT PRIMARY KEY, kind TEXT, level INTEGER, name TEXT, name_norm TEXT,
            minlat REAL, maxlat REAL, minlon REAL, maxlon REAL, geom BLOB, region_id TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS postcodes (
            code TEXT, lat REAL, lon REAL, ilat INTEGER, ilon INTEGER, region_id TEXT
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_streets_name ON streets(name_norm)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_streets_region ON streets(region_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_name ON admin(name_norm)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_region ON admin(region_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pc_cell ON postcodes(ilat, ilon)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pc_region ON postcodes(region_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_places_name_norm ON places(name_norm)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_places_type ON places(type)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_places_region ON places(region_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_places_latlon ON places(lat, lon)")
    conn.commit()


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower().strip())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text)


# --------------------------------------------------------------------------
# ¿Ya está indexado este PBF?  (evita ~15 min de reindexado en España)
# --------------------------------------------------------------------------
def _fingerprint(pbf: Path) -> tuple[int, int]:
    st = pbf.stat()
    return st.st_size, int(st.st_mtime)


def is_indexed(pbf: Path, region_id: str, cfg: dict | None = None) -> int | None:
    """Nº de lugares si el índice de esa región corresponde a este mismo PBF; si no, None."""
    conn = _connect(cfg)
    try:
        size, mtime = _fingerprint(pbf)
        row = conn.execute("SELECT * FROM regions WHERE region_id=?", (region_id,)).fetchone()
        if row:
            same = row["pbf_size"] == size and abs((row["pbf_mtime"] or 0) - mtime) <= 2
            return row["places"] if same and row["places"] else None
        # Índice creado por una versión anterior (sin registro): se da por válido y se registra.
        n = conn.execute("SELECT COUNT(*) FROM places WHERE region_id=?", (region_id,)).fetchone()[0]
        if n > 0:
            _mark_indexed(conn, region_id, pbf, n)
            conn.commit()
            return n
        return None
    finally:
        conn.close()


def layer_indexed(pbf: Path, region_id: str, layer: str, cfg: dict | None = None) -> int | None:
    """Nº de filas de una capa (streets/admin/postcodes) si corresponde a este mismo PBF; si no, None."""
    conn = _connect(cfg)
    try:
        size, mtime = _fingerprint(pbf)
        row = conn.execute("SELECT * FROM region_layers WHERE region_id=? AND layer=?",
                           (region_id, layer)).fetchone()
        if row and row["pbf_size"] == size and abs((row["pbf_mtime"] or 0) - mtime) <= 2:
            return row["count"] or 0
        return None
    finally:
        conn.close()


def mark_layer(conn: sqlite3.Connection, region_id: str, pbf: Path, layer: str, n: int) -> None:
    size, mtime = _fingerprint(pbf)
    conn.execute("INSERT OR REPLACE INTO region_layers VALUES (?,?,?,?,?,datetime('now'))",
                 (region_id, layer, size, mtime, n))


def _mark_indexed(conn: sqlite3.Connection, region_id: str, pbf: Path, n: int) -> None:
    size, mtime = _fingerprint(pbf)
    conn.execute("INSERT OR REPLACE INTO regions VALUES (?,?,?,?,datetime('now'))",
                 (region_id, size, mtime, n))


# --------------------------------------------------------------------------
# Construcción desde PBF
# --------------------------------------------------------------------------
def _run(cmd: list[str]) -> None:
    exe = find_tool(cmd[0])
    if not exe:
        raise RuntimeError(i18n.t("osmium_missing") if cmd[0] == "osmium" else cmd[0])
    r = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, env=tool_env())
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} falló: {r.stderr.strip()[:500]}")


def build_places_from_pbf(pbf: Path, region_id: str, cfg: dict | None = None,
                          on_progress: Callable[[str], None] | None = None) -> int:
    """Extrae los nodos con nombre del PBF con osmium y los guarda en SQLite."""
    cfg = cfg or load_config()
    note = on_progress or (lambda m: None)
    with tempfile.TemporaryDirectory(prefix="mcpmaps_", dir=tmp_dir(cfg)) as tmp:
        filtered = Path(tmp) / "filtered.osm.pbf"
        seq = Path(tmp) / "places.geojsonseq"
        note("Filtrando nodos con osmium…")
        _run(["osmium", "tags-filter", str(pbf), *TAG_FILTERS, "-o", str(filtered), "--overwrite"])
        note("Exportando a GeoJSON…")
        _run(["osmium", "export", str(filtered), "-f", "geojsonseq",
              "--add-unique-id=type_id", "-o", str(seq), "--overwrite"])

        note("Indexando lugares…")
        conn = _connect(cfg)
        conn.execute("DELETE FROM places WHERE region_id = ?", (region_id,))
        rows = []
        count = 0
        with open(seq, encoding="utf-8") as f:
            for line in f:
                line = line.lstrip("\x1e").strip()
                if not line:
                    continue
                try:
                    feat = json.loads(line)
                except json.JSONDecodeError:
                    continue
                geom = feat.get("geometry") or {}
                tags = feat.get("properties") or {}
                name = tags.get("name")
                if geom.get("type") != "Point" or not name:
                    continue
                lon, lat = geom["coordinates"][:2]
                ptype = next((tags[k] for k in TYPE_KEYS if k in tags), "")
                try:
                    pop = int(str(tags.get("population", "")).replace(".", "").replace(",", ""))
                except ValueError:
                    pop = None
                fid = str(feat.get("id") or f"{region_id}:{count}")
                rows.append((
                    f"{region_id}:{fid}", name, normalize(name), ptype, lat, lon, pop,
                    1 if tags.get("capital") == "yes" else 0,
                    json.dumps(tags, ensure_ascii=False), region_id,
                ))
                count += 1
                if len(rows) >= 5000:
                    conn.executemany(INSERT_SQL, rows)
                    rows.clear()
        if rows:
            conn.executemany(INSERT_SQL, rows)
        _mark_indexed(conn, region_id, pbf, count)
        conn.commit()
        conn.close()
    logger.info("Indexados %d lugares para %s", count, region_id)
    return count


def delete_region(region_id: str, cfg: dict | None = None) -> None:
    conn = _connect(cfg)
    for t in ("places", "streets", "admin", "postcodes", "region_layers", "regions"):
        conn.execute(f"DELETE FROM {t} WHERE region_id = ?", (region_id,))
    conn.commit()
    conn.close()


def pbf_bounds(pbf: Path) -> list[float] | None:
    """BBox [w,s,e,n] de la cabecera del PBF (Geofabrik la incluye)."""
    try:
        r = subprocess.run([find_tool("osmium") or "osmium", "fileinfo", "-g", "header.boxes", str(pbf)],
                           capture_output=True, text=True, timeout=60, env=tool_env())
        m = re.search(r"\(([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)\)", r.stdout)
        if m:
            return [float(x) for x in m.groups()]
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------
# Centro inicial del mapa
# --------------------------------------------------------------------------
def _best_match(conn, term: str, types: tuple[str, ...], region_id: str,
                near: tuple[float, float] | None = None) -> sqlite3.Row | None:
    n = normalize(term)
    if not n:
        return None
    ph = ",".join("?" * len(types))
    rows = conn.execute(
        f"""SELECT * FROM places WHERE region_id=? AND type IN ({ph})
            AND (name_norm = ? OR name_norm LIKE ?)""",
        (region_id, *types, n, f"%{n}%"),
    ).fetchall()
    if not rows:
        return None

    def key(r):
        exact = 0 if r["name_norm"] == n else 1
        dist = math.hypot(r["lat"] - near[0], r["lon"] - near[1]) if near else 0
        return (exact, dist, -(r["population"] or 0))

    return sorted(rows, key=key)[0]


def compute_center(region_id: str, province: str = "", city: str = "",
                   bounds: list[float] | None = None, cfg: dict | None = None) -> dict:
    """ciudad > provincia > capital de la nación > centro del bbox."""
    conn = _connect(cfg)
    try:
        prov_row = None
        if province:   # primero tipos administrativos reales; después, municipios con ese nombre
            for tier in (("province", "state", "region", "county", "district"),
                         ("municipality", "city", "town")):
                prov_row = _best_match(conn, province, tier, region_id)
                if prov_row:
                    break
        near = (prov_row["lat"], prov_row["lon"]) if prov_row else None

        if city:
            c = _best_match(conn, city, ("city", "town", "village", "hamlet", "suburb"),
                            region_id, near)
            if c:
                z = {"city": 11, "town": 12}.get(c["type"], 13)
                return {"lat": c["lat"], "lon": c["lon"], "zoom": z, "source": "city",
                        "label": c["name"]}
        if prov_row:
            return {"lat": prov_row["lat"], "lon": prov_row["lon"], "zoom": 9,
                    "source": "province", "label": prov_row["name"]}

        cap = conn.execute(
            """SELECT * FROM places WHERE region_id=? AND capital=1
               AND type IN ('city','town') ORDER BY population DESC LIMIT 1""",
            (region_id,)).fetchone()
        if cap:
            return {"lat": cap["lat"], "lon": cap["lon"], "zoom": 10, "source": "capital",
                    "label": cap["name"]}

        big = conn.execute(
            """SELECT * FROM places WHERE region_id=? AND type='city'
               ORDER BY population DESC LIMIT 1""", (region_id,)).fetchone()
        if big:
            return {"lat": big["lat"], "lon": big["lon"], "zoom": 10, "source": "largest_city",
                    "label": big["name"]}
    finally:
        conn.close()

    if bounds:
        w, s, e, n = bounds
        return {"lat": (s + n) / 2, "lon": (w + e) / 2, "zoom": 6, "source": "bbox",
                "label": ""}
    return {"lat": 0.0, "lon": 0.0, "zoom": 2, "source": "default", "label": ""}


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------
SETTLEMENT_TYPES = ("city", "town", "village", "hamlet", "suburb", "neighbourhood", "quarter",
                    "locality", "isolated_dwelling", "municipality", "borough", "district",
                    "province", "state", "region", "county")
NOISE = {"pueblo", "ciudad", "villa", "numero", "número", "num", "nº", "n°", "no", "en", "localidad",
         "municipio", "town", "village", "number", "street"}
CONNECTORS = {"de", "del", "la", "el", "los", "las", "en", "a", "d", "of", "in", "at"}
NA = "not available"
_NUM_RE = re.compile(r"\b(?:n[uú]mero|n[º°o]\.?|num\.?|number)\s*(\d+\s?[a-zA-Z]?)\b", re.I)


def _clean(query: str) -> tuple[str, str | None]:
    """Quita ruido ('numero 1', 'del pueblo de') y devuelve (texto, nº de portal pedido)."""
    number = None
    m = _NUM_RE.search(query)
    if m:
        number = m.group(1).replace(" ", "")
        query = query[:m.start()] + " " + query[m.end():]
    return query, number


def _tokens(text: str) -> list[str]:
    return [t for t in normalize(text).replace(",", " ").split() if t not in NOISE]


def _where_tokens(tokens: list[str]) -> tuple[str, list]:
    return " AND ".join(["name_norm LIKE ?"] * len(tokens)), [f"%{t}%" for t in tokens]


def _candidates(conn, tokens, kind, loc, fetch=400) -> list[dict]:
    """Filas candidatas (lugares y/o calles) que contienen todas las palabras."""
    if not tokens:
        return []
    where, args = _where_tokens(tokens)
    full = " ".join(tokens)
    out: list[dict] = []
    bbox_sql, bbox_args = "", []
    if loc:
        la0, la1, lo0, lo1 = loc["bbox"]
        bbox_sql, bbox_args = " AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?", [la0, la1, lo0, lo1]
    order = ("ORDER BY CASE WHEN name_norm=? THEN 0 WHEN name_norm LIKE ? THEN 1 ELSE 2 END, "
             "{pop} length(name) LIMIT ?")
    if kind in ("any", "place", "poi"):
        types = ",".join("?" * len(SETTLEMENT_TYPES))
        extra = ""
        if kind == "place":
            extra = f" AND type IN ({types})"
        elif kind == "poi":
            extra = f" AND type NOT IN ({types})"
        qargs = args + bbox_args + (list(SETTLEMENT_TYPES) if kind in ("place", "poi") else [])
        for r in conn.execute(
                f"SELECT * FROM places WHERE {where}{bbox_sql}{extra} " + order.format(pop="COALESCE(population,0) DESC,"),
                qargs + [full, f"{full}%", fetch]):
            out.append({"row": r, "table": "places"})
    if kind in ("any", "street"):
        for r in conn.execute(
                f"SELECT * FROM streets WHERE {where}{bbox_sql} " + order.format(pop=""),
                args + bbox_args + [full, f"{full}%", fetch]):
            out.append({"row": r, "table": "streets"})
    return out


def _build_result(conn, c: dict) -> dict:
    from geo_layers import describe
    r = c["row"]
    tags = json.loads(r["tags_json"] or "{}") if c["table"] == "places" else {}
    d = describe(conn, r["lat"], r["lon"], tags)
    is_street = c["table"] == "streets"
    res = {
        "id": r["id"], "name": r["name"],
        "category": "street" if is_street else ("place" if r["type"] in SETTLEMENT_TYPES else "poi"),
        "type": ("street:" + (r["class"] or "")).rstrip(":") if is_street else r["type"],
        "lat": round(r["lat"], 6), "lon": round(r["lon"], 6),
        "municipality": d["municipality"], "province": d["province"], "region": d["region"],
        "postcode": d["postcode"], "postcode_source": d["postcode_source"],
        "housenumber": tags.get("addr:housenumber") or NA,
        "region_map": r["region_id"],
    }
    if is_street:
        res["road_kind"] = ROAD_KIND.get(r["class"] or "", "road")
        res["bbox"] = [r["minlon"], r["minlat"], r["maxlon"], r["maxlat"]]
        res["position_note"] = "approximate point on the street (not a house number)"
    return res


# Lo que el índice SÍ sabe del tipo de vía (OpenStreetMap `highway`); el firme (asfalto/tierra) NO se guarda.
ROAD_KIND = {
    "motorway": "road (paved, motorway)", "trunk": "road (paved, main)", "primary": "road (paved, main)",
    "secondary": "road (paved)", "tertiary": "road (paved)", "unclassified": "minor road (usually paved, can be unpaved)",
    "residential": "street (paved)", "living_street": "street (paved)", "pedestrian": "pedestrian street",
    "track": "TRACK / dirt or gravel road (camino de tierra / pista agrícola o forestal; surface not stored)",
    "path": "PATH / trail (sendero)", "footway": "footpath (camino peatonal)", "cycleway": "cycle path (carril bici)",
    "bridleway": "bridleway (camino de herradura)",
}


def _exact_name_first(run, results: list[dict], split: tuple[list[str], str], limit: int) -> list[dict]:
    """Si el nombre buscado existe tal cual (p. ej. el pueblo «Requena») en otro municipio de la provincia/región
    que se escribió como «localidad», va el primero; los resultados de la interpretación por municipio siguen detrás."""
    name_tokens, loc_text = split
    want, loc_n = normalize(" ".join(name_tokens)), normalize(loc_text)
    extra = [r for r in run(name_tokens, None)
             if normalize(r["name"]) == want
             and any(loc_n in normalize(r.get(f) or "") for f in ("municipality", "province", "region"))]
    extra.sort(key=lambda r: 0 if r["category"] == "place" else 1)
    seen, merged = set(), []
    for r in extra + results:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        merged.append(r)
    return merged[:limit]


def search(query: str, limit: int = 10, kind: str = "any", cfg: dict | None = None) -> dict:
    """Busca lugares/POIs/calles. Sintaxis: 'nombre' | 'nombre, localidad' | 'nombre localidad'."""
    cfg = cfg or load_config()
    limit = max(1, min(int(limit), int(cfg.get("max_search_results", 20))))
    kind = kind if kind in ("any", "place", "poi", "street") else "any"
    from geo_layers import resolve_locality, inside

    text, number = _clean(query)
    parts = [p.strip() for p in re.split(r"[,;]", text) if p.strip()]
    notes: list[str] = []
    interpreted = None
    conn = _connect(cfg)
    try:
        def run(tokens: list[str], loc: dict | None) -> list[dict]:
            seen, results = set(), []
            for c in _candidates(conn, tokens, kind, loc):
                r = c["row"]
                if loc and not inside(conn, loc, r["lat"], r["lon"]):
                    continue
                res = _build_result(conn, c)
                key = (res["category"], normalize(res["name"]), res["municipality"]) \
                    if res["category"] == "street" else (res["id"],)
                if key in seen:
                    continue
                seen.add(key)
                results.append(res)
                if len(results) >= limit:
                    break
            return results

        results: list[dict] = []
        split: tuple[list[str], str] | None = None      # (palabras del nombre, texto de la localidad)
        if len(parts) >= 2:                       # "nombre, localidad"
            loc = resolve_locality(conn, parts[-1])
            tokens = _tokens(", ".join(parts[:-1]))
            if loc:
                results = run(tokens, loc)
                interpreted = {"name": " ".join(tokens), "locality": loc["name"]}
                split = (tokens, parts[-1])
            else:
                notes.append(f"Locality '{parts[-1]}' was not found in the local data; "
                             "check the spelling or search without a locality.")
        elif parts:
            tokens = _tokens(parts[0])
            results = run(tokens, None)
            if not results and len(tokens) >= 2:       # "calle real tielmes": última(s) palabra(s) = localidad
                for k in (1, 2, 3):
                    if len(tokens) - k < 1:
                        break
                    loc = resolve_locality(conn, " ".join(tokens[-k:]))
                    if loc:
                        name_tokens = tokens[:-k]
                        while name_tokens and name_tokens[-1] in CONNECTORS:   # "calle real DEL (pueblo de) tielmes"
                            name_tokens.pop()
                        if not name_tokens:
                            continue
                        results = run(name_tokens, loc)
                        if results:
                            interpreted = {"name": " ".join(name_tokens), "locality": loc["name"]}
                            split = (name_tokens, " ".join(tokens[-k:]))
                            break
        if split:       # «Requena Valencia»: «Valencia» puede ser la provincia, no el municipio → coincidencia exacta del nombre
            results = _exact_name_first(run, results, split, limit)
    finally:
        conn.close()

    if number:
        notes.append(f"House number '{number}' was requested but house numbers are NOT available in this "
                     "server: results give the street/place only (housenumber = 'not available'). "
                     "Exact positions and routes must be obtained with another tool.")
    if not results:
        notes.append("No results. The index contains named places, points of interest and street names "
                     "(no house numbers). Do not invent a location; tell the user nothing was found.")
    out = {"query": query, "count": len(results), "results": results}
    if interpreted:
        out["interpreted_as"] = interpreted
    if number:
        out["requested_number"] = number
    if notes:
        out["notes"] = notes
    return out


def search_places(query: str, limit: int = 10, cfg: dict | None = None, kind: str = "any") -> list[dict]:
    """Compatibilidad (WebUI): solo la lista de resultados."""
    res = search(query, limit, kind, cfg)["results"]
    for r in res:                         # el visor espera 'bbox' y 'tags' como antes
        r.setdefault("bbox", [r["lon"] - 0.01, r["lat"] - 0.01, r["lon"] + 0.01, r["lat"] + 0.01])
    return res


def search_nearest(lat: float, lon: float, cfg: dict | None = None) -> dict:
    """Poblaciones/calles más cercanas + municipio, provincia y CP de unas coordenadas (p. ej. del GPS)."""
    from geo_layers import describe
    conn = _connect(cfg)
    try:
        d = describe(conn, lat, lon, {})
        k = math.cos(math.radians(lat))
        out = {"municipality": d["municipality"], "province": d["province"], "region": d["region"],
               "postcode": d["postcode"], "postcode_source": d["postcode_source"]}
        box = 0.01
        for table, key in (("streets", "nearest_street"), ("places", "nearest_place")):
            where = "" if table == "streets" else f" AND type IN ({','.join('?' * len(SETTLEMENT_TYPES))})"
            args = [lat - box, lat + box, lon - box, lon + box] + ([] if table == "streets" else list(SETTLEMENT_TYPES))
            rows = conn.execute(f"SELECT name, lat, lon{', class' if table == 'streets' else ''} FROM {table} WHERE lat BETWEEN ? AND ? "
                                f"AND lon BETWEEN ? AND ?{where} LIMIT 300", args).fetchall()
            if rows:
                r = min(rows, key=lambda r: math.hypot((r["lat"] - lat) * 111000, (r["lon"] - lon) * 111000 * k))
                dm = round(math.hypot((r["lat"] - lat) * 111000, (r["lon"] - lon) * 111000 * k))
                out[key] = {"name": r["name"], **({"road_kind": ROAD_KIND.get(r["class"] or "", "road")} if table == "streets" else {}),
                            "distance_m": dm,
                            "distance_text": f"{dm} m" if dm < 1000 else f"{i18n.num(dm / 1000, 1)} km"}
        return out
    finally:
        conn.close()


def get_place_details(place_id: str, cfg: dict | None = None) -> dict | None:
    from geo_layers import describe, admin_at
    conn = _connect(cfg)
    try:
        for table in ("places", "streets"):
            r = conn.execute(f"SELECT * FROM {table} WHERE id = ? OR id LIKE ? LIMIT 1",
                             (place_id, f"%:{place_id}")).fetchone()
            if r:
                c = {"row": r, "table": table}
                d = _build_result(conn, c)
                if table == "places":
                    d["tags"] = json.loads(r["tags_json"] or "{}")
                d["admin_levels"] = admin_at(conn, r["lat"], r["lon"]).get("levels", {})
                d["geometry"] = {"type": "Point", "coordinates": [r["lon"], r["lat"]]}
                return d
    finally:
        conn.close()
    return None


def labels_in_bbox(w: float, s: float, e: float, n: float, zoom: float,
                   limit: int = 80, cfg: dict | None = None) -> list[dict]:
    """Nombres de poblaciones visibles (el mapa vectorial no lleva texto)."""
    classes: set[str] = set()
    for z, c in LABEL_CLASSES:
        if zoom >= z:
            classes = c
    ph = ",".join("?" * len(classes))
    conn = _connect(cfg)
    try:
        rows = conn.execute(
            f"""SELECT id,name,type,lat,lon,capital FROM places
                WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? AND type IN ({ph})
                ORDER BY capital DESC, COALESCE(population,0) DESC LIMIT ?""",
            (s, n, w, e, *classes, limit)).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def list_regions(cfg: dict | None = None) -> list[str]:
    conn = _connect(cfg)
    try:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT region_id FROM places WHERE region_id IS NOT NULL")]
    finally:
        conn.close()

# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Capas geográficas extra, 100 % offline, construidas desde el PBF:
  - streets   : calles con nombre (sin números de portal)
  - admin     : límites administrativos (nivel 3-8) y áreas de código postal -> municipio / provincia / región
  - postcodes : puntos con addr:postcode -> código postal aproximado por vecindad
"""
from __future__ import annotations

import json
import logging
import math
import sqlite3
import tempfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterator

import osm_engine
from config import tmp_dir
from osm_engine import _connect, _run, normalize, mark_layer

logger = logging.getLogger("geo_layers")
NOT_AVAILABLE = "not available"

STREET_CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
                  "residential", "living_street", "pedestrian",
                  "track", "path", "footway", "cycleway", "bridleway"]      # solo los que tienen nombre
STREET_CELL = 0.02          # ~2 km: segmentos con el mismo nombre dentro de la celda = una calle
PC_CELL = 200               # celdas de 1/200° (~550 x 420 m) para el vecindario postal
ADMIN_MIN, ADMIN_MAX = 3, 8


def _features(path: Path) -> Iterator[dict]:
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.lstrip("\x1e").strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _delete(conn: sqlite3.Connection, table: str, rid: str) -> None:
    conn.execute(f"DELETE FROM {table} WHERE region_id = ?", (rid,))


# --------------------------------------------------------------------------
# Calles
# --------------------------------------------------------------------------
def build_streets(pbf: Path, rid: str, cfg: dict | None = None,
                  note: Callable[[str], None] | None = None) -> int:
    note = note or (lambda m: None)
    with tempfile.TemporaryDirectory(prefix="mcpmaps_st_", dir=tmp_dir(cfg)) as tmp:
        a, b, seq = Path(tmp) / "a.osm.pbf", Path(tmp) / "b.osm.pbf", Path(tmp) / "streets.seq"
        note("Calles: filtrando vías con nombre…")
        _run(["osmium", "tags-filter", str(pbf), "w/name", "-o", str(a), "--overwrite"])
        _run(["osmium", "tags-filter", str(a), "w/highway=" + ",".join(STREET_CLASSES),
              "-o", str(b), "--overwrite"])
        note("Calles: exportando geometrías…")
        _run(["osmium", "export", str(b), "-f", "geojsonseq", "--geometry-types=linestring",
              "--add-unique-id=type_id", "-o", str(seq), "--overwrite"])

        note("Calles: agrupando segmentos…")
        merged: dict[tuple, list] = {}
        rank = {c: i for i, c in enumerate(STREET_CLASSES)}
        for feat in _features(seq):
            geom, tags = feat.get("geometry") or {}, feat.get("properties") or {}
            name, coords = tags.get("name"), geom.get("coordinates") or []
            if not name or geom.get("type") != "LineString" or len(coords) < 2:
                continue
            lons = [c[0] for c in coords]
            lats = [c[1] for c in coords]
            mlon, mlat = coords[len(coords) // 2][:2]
            key = (normalize(name), int(mlat // STREET_CELL), int(mlon // STREET_CELL))
            cls = tags.get("highway", "")
            cur = merged.get(key)
            if cur is None:
                merged[key] = [name, cls, mlat, mlon, min(lats), min(lons), max(lats), max(lons),
                               str(feat.get("id") or f"{len(merged)}")]
            else:
                cur[4], cur[5] = min(cur[4], min(lats)), min(cur[5], min(lons))
                cur[6], cur[7] = max(cur[6], max(lats)), max(cur[7], max(lons))
                if rank.get(cls, 99) < rank.get(cur[1], 99):
                    cur[1] = cls

        note(f"Calles: guardando {len(merged)}…")
        conn = _connect(cfg)
        _delete(conn, "streets", rid)
        batch = []
        for (nn, _, _), v in merged.items():
            batch.append((f"{rid}:{v[8]}", v[0], nn, v[1], v[2], v[3], v[4], v[5], v[6], v[7], rid))
            if len(batch) >= 20000:
                conn.executemany("INSERT OR REPLACE INTO streets VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
                batch.clear()
        if batch:
            conn.executemany("INSERT OR REPLACE INTO streets VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
        mark_layer(conn, rid, pbf, "streets2", len(merged))   # v2: incluye caminos con nombre
        conn.commit()
        conn.close()
    logger.info("Calles indexadas: %d", len(merged))
    return len(merged)


# --------------------------------------------------------------------------
# Límites administrativos y áreas postales
# --------------------------------------------------------------------------
def build_admin(pbf: Path, rid: str, cfg: dict | None = None,
                note: Callable[[str], None] | None = None) -> int:
    note = note or (lambda m: None)
    try:
        from shapely.geometry import shape
        from shapely.validation import make_valid
    except ImportError:
        raise RuntimeError("falta la librería shapely (pip install shapely)")

    with tempfile.TemporaryDirectory(prefix="mcpmaps_ad_", dir=tmp_dir(cfg)) as tmp:
        a, seq = Path(tmp) / "a.osm.pbf", Path(tmp) / "admin.seq"
        note("Límites: filtrando relaciones…")
        _run(["osmium", "tags-filter", str(pbf), "r/boundary=administrative,postal_code",
              "-o", str(a), "--overwrite"])
        note("Límites: construyendo polígonos…")
        _run(["osmium", "export", str(a), "-f", "geojsonseq", "--geometry-types=polygon",
              "--add-unique-id=type_id", "-o", str(seq), "--overwrite"])

        conn = _connect(cfg)
        _delete(conn, "admin", rid)
        n, batch = 0, []
        for feat in _features(seq):
            tags = feat.get("properties") or {}
            if tags.get("boundary") == "postal_code":
                kind, level = "postal", 99
                name = tags.get("postal_code") or tags.get("ref") or tags.get("name")
            elif tags.get("boundary") == "administrative":
                try:
                    level = int(str(tags.get("admin_level", "")).split(";")[0])
                except ValueError:
                    continue
                if not (ADMIN_MIN <= level <= ADMIN_MAX):
                    continue
                kind, name = "admin", tags.get("name")
            else:
                continue
            if not name:
                continue
            try:
                g = shape(feat["geometry"])
                if not g.is_valid:
                    g = make_valid(g)
                g = g.simplify(0.0001, preserve_topology=True)   # ~10 m
                if g.is_empty:
                    continue
                minx, miny, maxx, maxy = g.bounds
            except Exception:
                continue
            batch.append((f"{rid}:{feat.get('id') or n}", kind, level, name, normalize(name),
                          miny, maxy, minx, maxx, g.wkb, rid))
            n += 1
            if len(batch) >= 500:
                conn.executemany("INSERT OR REPLACE INTO admin VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
                batch.clear()
        if batch:
            conn.executemany("INSERT OR REPLACE INTO admin VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
        mark_layer(conn, rid, pbf, "admin", n)
        conn.commit()
        conn.close()
    _prepared.cache_clear()
    logger.info("Límites indexados: %d", n)
    return n


# --------------------------------------------------------------------------
# Códigos postales (puntos de dirección)
# --------------------------------------------------------------------------
def build_postcodes(pbf: Path, rid: str, cfg: dict | None = None,
                    note: Callable[[str], None] | None = None) -> int:
    note = note or (lambda m: None)
    with tempfile.TemporaryDirectory(prefix="mcpmaps_pc_", dir=tmp_dir(cfg)) as tmp:
        a, seq = Path(tmp) / "a.osm.pbf", Path(tmp) / "pc.seq"
        note("Códigos postales: filtrando direcciones…")
        _run(["osmium", "tags-filter", str(pbf), "n/addr:postcode", "w/addr:postcode",
              "-o", str(a), "--overwrite"])
        _run(["osmium", "export", str(a), "-f", "geojsonseq",
              "--geometry-types=point,linestring,polygon", "-o", str(seq), "--overwrite"])
        conn = _connect(cfg)
        _delete(conn, "postcodes", rid)
        n, batch = 0, []
        for feat in _features(seq):
            tags, geom = feat.get("properties") or {}, feat.get("geometry") or {}
            code = str(tags.get("addr:postcode", "")).strip().split(";")[0].strip()
            if not code or len(code) > 10:
                continue
            gt, co = geom.get("type"), geom.get("coordinates")
            try:
                if gt == "Point":
                    lon, lat = co[:2]
                elif gt == "LineString":
                    lon = sum(c[0] for c in co) / len(co); lat = sum(c[1] for c in co) / len(co)
                elif gt == "Polygon":
                    ring = co[0]; lon = sum(c[0] for c in ring) / len(ring); lat = sum(c[1] for c in ring) / len(ring)
                else:
                    continue
            except (TypeError, ZeroDivisionError):
                continue
            batch.append((code, lat, lon, math.floor(lat * PC_CELL), math.floor(lon * PC_CELL), rid))
            n += 1
            if len(batch) >= 50000:
                conn.executemany("INSERT INTO postcodes VALUES (?,?,?,?,?,?)", batch)
                batch.clear()
        if batch:
            conn.executemany("INSERT INTO postcodes VALUES (?,?,?,?,?,?)", batch)
        mark_layer(conn, rid, pbf, "postcodes", n)
        conn.commit()
        conn.close()
    logger.info("Puntos con código postal: %d", n)
    return n


# --------------------------------------------------------------------------
# Consultas
# --------------------------------------------------------------------------
@lru_cache(maxsize=512)
def _prepared(db_path: str, aid: str):
    """Geometría preparada (contains rápido) de un límite; None si falta shapely."""
    try:
        from shapely import wkb
        from shapely.prepared import prep
    except ImportError:
        return None
    c = sqlite3.connect(db_path)
    try:
        row = c.execute("SELECT geom FROM admin WHERE id=?", (aid,)).fetchone()
    finally:
        c.close()
    return prep(wkb.loads(bytes(row[0]))) if row else None


def _db_file(conn: sqlite3.Connection) -> str:
    return conn.execute("PRAGMA database_list").fetchone()[2]


def admin_at(conn: sqlite3.Connection, lat: float, lon: float) -> dict:
    """Niveles administrativos que contienen el punto: {'levels': {4:'…',6:'…',8:'…'}, 'postal': '28550'|None}."""
    try:
        from shapely.geometry import Point
    except ImportError:
        return {"levels": {}, "postal": None, "available": False}
    pt = Point(lon, lat)
    db = _db_file(conn)
    rows = conn.execute(
        """SELECT id, kind, level, name, (maxlat-minlat)*(maxlon-minlon) AS area FROM admin
           WHERE minlat<=? AND maxlat>=? AND minlon<=? AND maxlon>=? ORDER BY area""",
        (lat, lat, lon, lon)).fetchall()
    levels: dict[int, str] = {}
    postal = None
    for r in rows:                       # de menor a mayor área: el primero de cada nivel es el más preciso
        if r["kind"] == "admin" and r["level"] in levels:
            continue
        if r["kind"] == "postal" and postal:
            continue
        g = _prepared(db, r["id"])
        if g is not None and g.contains(pt):
            if r["kind"] == "postal":
                postal = r["name"]
            else:
                levels[r["level"]] = r["name"]
    return {"levels": levels, "postal": postal, "available": True}


def postcode_near(conn: sqlite3.Connection, lat: float, lon: float, max_m: float = 700.0) -> str | None:
    il, io = math.floor(lat * PC_CELL), math.floor(lon * PC_CELL)
    rows = conn.execute(
        "SELECT code, lat, lon FROM postcodes WHERE ilat BETWEEN ? AND ? AND ilon BETWEEN ? AND ?",
        (il - 1, il + 1, io - 1, io + 1)).fetchall()
    if not rows:
        return None
    k = math.cos(math.radians(lat))
    score: Counter = Counter()
    nearest = 1e9
    for r in rows:
        d = math.hypot((r["lat"] - lat) * 111_000, (r["lon"] - lon) * 111_000 * k)
        if d > max_m:
            continue
        nearest = min(nearest, d)
        score[r["code"]] += 1.0 / (d + 50.0)
    return score.most_common(1)[0][0] if score else None


def describe(conn: sqlite3.Connection, lat: float, lon: float, tags: dict | None = None) -> dict:
    """municipality / province / region / postcode con su origen. Lo que no se sepa: 'not available'."""
    a = admin_at(conn, lat, lon)
    lv = a["levels"]
    muni = lv.get(8) or lv.get(7)
    prov = lv.get(6) or lv.get(5)
    reg = lv.get(4) or lv.get(3)

    tags = tags or {}
    code, src = tags.get("addr:postcode") or tags.get("postal_code"), "tag"
    if not code and a.get("postal"):
        code, src = a["postal"], "postal_area"
    if not code:
        code = postcode_near(conn, lat, lon)
        src = "nearby_addresses (approximate)"
    return {
        "municipality": muni or NOT_AVAILABLE,
        "province": prov or NOT_AVAILABLE,
        "region": reg or NOT_AVAILABLE,
        "postcode": code or NOT_AVAILABLE,
        "postcode_source": src if code else NOT_AVAILABLE,
    }


def resolve_locality(conn: sqlite3.Connection, name: str) -> dict | None:
    """Localidad por nombre -> {'name','bbox','admin_id'|None,'lat','lon'}; municipio antes que provincia/región."""
    nn = normalize(name)
    if not nn:
        return None
    row = conn.execute(
        """SELECT id, name, level, minlat, maxlat, minlon, maxlon FROM admin
           WHERE kind='admin' AND name_norm=? ORDER BY CASE WHEN level=8 THEN 0 WHEN level=7 THEN 1 ELSE 2 END,
           level DESC LIMIT 1""", (nn,)).fetchone()
    if row:
        return {"name": row["name"], "admin_id": row["id"], "level": row["level"],
                "bbox": [row["minlat"], row["maxlat"], row["minlon"], row["maxlon"]]}
    p = conn.execute(
        """SELECT name, lat, lon FROM places WHERE name_norm=? AND type IN
           ('city','town','village','hamlet','suburb','neighbourhood','locality','municipality')
           ORDER BY COALESCE(population,0) DESC LIMIT 1""", (nn,)).fetchone()
    if p:
        d = 0.04
        return {"name": p["name"], "admin_id": None, "level": None,
                "bbox": [p["lat"] - d, p["lat"] + d, p["lon"] - d, p["lon"] + d]}
    return None


def inside(conn: sqlite3.Connection, loc: dict, lat: float, lon: float) -> bool:
    la0, la1, lo0, lo1 = loc["bbox"]
    if not (la0 <= lat <= la1 and lo0 <= lon <= lo1):
        return False
    if not loc.get("admin_id"):
        return True
    try:
        from shapely.geometry import Point
    except ImportError:
        return True
    g = _prepared(_db_file(conn), loc["admin_id"])
    return bool(g is None or g.contains(Point(lon, lat)))

# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gestión de mapas: descarga desde Geofabrik, procesado offline, listado y borrado.

Flujo de una descarga (mismo para install.sh, la API REST y las tools MCP):
  1. descarga del PBF  (reanudable, verificado con MD5)
  2. índice de lugares (osmium -> SQLite)
  3. teselas vectoriales (tilemaker -> MBTiles)
  4. centro inicial del mapa (ciudad > provincia > capital > centro del bbox)
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geofabrik
import osm_engine
import i18n
from config import load_config, ensure_dirs, find_tool, tool_env, PROJECT_ROOT

logger = logging.getLogger("map_manager")

_status: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()
TILEMAKER_DIR = PROJECT_ROOT / "server" / "tilemaker"


# --------------------------------------------------------------------------
# Índice local de mapas instalados
# --------------------------------------------------------------------------
def _index_path(cfg: dict) -> Path:
    return Path(cfg["data_dir"]) / "maps_index.json"


def _load_index(cfg: dict) -> list[dict]:
    p = _index_path(cfg)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def _save_index(data: list[dict], cfg: dict) -> None:
    p = _index_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def list_maps(cfg: dict | None = None) -> list[dict]:
    cfg = cfg or load_config()
    ensure_dirs(cfg)
    maps = _load_index(cfg)
    for m in maps:
        pbf = Path(m.get("path") or "")
        if not pbf.is_file():                        # carpeta movida: buscar en data/pbf
            alt = Path(cfg["pbf_dir"]) / f"{m.get('id')}.osm.pbf"
            pbf = alt if alt.is_file() else pbf
            m["path"] = str(pbf)
        tiles = Path(m["tiles"]) if m.get("tiles") else None
        if not (tiles and tiles.is_file()):
            alt = Path(cfg["tiles_dir"]) / f"{m.get('id')}.mbtiles"
            tiles = alt if alt.is_file() else tiles
            if tiles:
                m["tiles"] = str(tiles)
        m["pbf_exists"] = pbf.is_file()
        m["has_routing"] = (Path(cfg["routing_dir"]) / str(m.get("id")) / "valhalla.json").is_file()
        m["has_tiles"] = bool(tiles and tiles.is_file())
        m["exists"] = m["pbf_exists"] or m["has_tiles"]
        if pbf.exists():
            m["size_bytes"] = pbf.stat().st_size
    return maps


def get_map(map_id: str, cfg: dict | None = None) -> dict | None:
    return next((m for m in list_maps(cfg) if m.get("id") == map_id), None)


def get_active_map(cfg: dict | None = None) -> dict | None:
    maps = [m for m in list_maps(cfg) if m.get("exists")]
    if not maps:
        return None
    active = next((m for m in maps if m.get("active")), None)
    return active or maps[-1]


def set_active(map_id: str, cfg: dict | None = None) -> bool:
    cfg = cfg or load_config()
    data = _load_index(cfg)
    if not any(e.get("id") == map_id for e in data):
        return False
    for e in data:
        e["active"] = e.get("id") == map_id
    _save_index(data, cfg)
    return True


# --------------------------------------------------------------------------
# Estado de descargas
# --------------------------------------------------------------------------
def get_download_status(region_id: str | None = None) -> dict:
    with _lock:
        if region_id:
            return dict(_status.get(region_id, {"status": "idle"}))
        return {k: dict(v) for k, v in _status.items()}


def _set(region_id: str, **kw) -> None:
    if kw.get("stage"):
        logger.info(kw["stage"])
    with _lock:
        _status.setdefault(region_id, {}).update(kw)


# --------------------------------------------------------------------------
# Resolución de regiones con el índice de Geofabrik (nada inventado)
# --------------------------------------------------------------------------
def geofabrik_tree(parent: str | None = None, cfg: dict | None = None) -> list[dict]:
    """Hijos de `parent` (None = continentes). Funciona offline con la caché."""
    cfg = cfg or load_config()
    index = geofabrik.fetch_index(cfg["data_dir"], cfg["geofabrik_mirror"], refresh=False)
    out = []
    for p in geofabrik.children(index, parent):
        out.append({
            "id": p["id"],
            "name": p.get("name") or p["id"],
            "parent": p.get("parent"),
            "path": geofabrik.path_of(p, cfg["geofabrik_mirror"]),
            "has_pbf": bool(geofabrik.pbf_url(p)),
            "has_children": bool(geofabrik.children(index, p["id"])),
        })
    return out


def refresh_geofabrik_index(cfg: dict | None = None) -> int:
    cfg = cfg or load_config()
    return len(geofabrik.fetch_index(cfg["data_dir"], cfg["geofabrik_mirror"], refresh=True))


# --------------------------------------------------------------------------
# Descarga + procesado
# --------------------------------------------------------------------------
def download_map(region: str, province: str = "", city: str = "",
                 cfg: dict | None = None, wait: bool = False,
                 reuse_existing: bool = False) -> dict:
    """
    region: id ('spain'), ruta ('europe/spain') o URL .osm.pbf de Geofabrik.
    province / city: opcionales, solo para centrar el mapa al arrancar.
    """
    cfg = cfg or load_config()
    ensure_dirs(cfg)
    mirror = cfg["geofabrik_mirror"]
    try:
        index = geofabrik.fetch_index(cfg["data_dir"], mirror, refresh=False)
    except RuntimeError as e:
        return {"ok": False, "error": str(e)}

    reg = geofabrik.find_region(index, region, mirror)
    if not reg or not geofabrik.pbf_url(reg):
        return {"ok": False,
                "error": i18n.t("region_nf", region=region)}

    region_id = reg["id"]
    with _lock:
        if _status.get(region_id, {}).get("status") in ("starting", "downloading", "processing"):
            return {"ok": False, "id": region_id, "error": i18n.t("dl_running")}
        _status[region_id] = {"status": "starting", "stage": "descarga", "progress": 0,
                              "url": geofabrik.pbf_url(reg),
                              "started_at": datetime.now(timezone.utc).isoformat()}

    entry = {
        "id": region_id,
        "name": reg.get("name") or region_id,
        "region": geofabrik.path_of(reg, mirror),
        "url": geofabrik.pbf_url(reg),
        "continent": geofabrik.lineage(index, reg)[0]["id"],
        "province": province,
        "city": city,
    }
    pbf = Path(cfg["pbf_dir"]) / f"{region_id}.osm.pbf"
    skip = bool(reuse_existing and pbf.is_file() and pbf.stat().st_size > 0)
    t = threading.Thread(target=_pipeline, args=(entry, cfg, skip), daemon=True)
    t.start()
    if wait:
        t.join()
    return {"ok": True, "id": region_id, "message": "Descarga iniciada", "url": entry["url"]}


def _pipeline(entry: dict, cfg: dict, skip_download: bool = False) -> None:
    rid = entry["id"]
    pbf = Path(cfg["pbf_dir"]) / f"{rid}.osm.pbf"
    try:
        # 1) descarga (omitida si install.sh ya bajó el PBF)
        if not skip_download:
            _set(rid, status="downloading", stage="descarga", phase="download")

            def prog(done: int, total: int) -> None:
                _set(rid, status="downloading",
                     progress=min(99, done * 100 // total) if total else 0,
                     downloaded=done, total=total)

            geofabrik.download_file(entry["url"], pbf, prog)

        # 2) lugares
        n = osm_engine.is_indexed(pbf, rid, cfg)
        if n is not None:
            _set(rid, status="processing", progress=100,
                 stage=f"índice de lugares ya existente ({n} lugares): se omite")
        else:
            _set(rid, status="processing", stage="índice de lugares", progress=100, phase="places")
            n = osm_engine.build_places_from_pbf(
                pbf, rid, cfg, on_progress=lambda m: _set(rid, stage=m))

        # 2b) calles, límites administrativos y códigos postales (cada capa se omite si ya está al día)
        import geo_layers
        import routing
        for layer, fn, flag, label in (
                ("streets2", geo_layers.build_streets, "index_streets", "calles y caminos"),
                ("admin", geo_layers.build_admin, "index_admin", "límites administrativos"),
                ("postcodes", geo_layers.build_postcodes, "index_postcodes", "códigos postales"),
                ("routing", routing.build_routing, "index_routing", "grafo de rutas")):
            if not cfg.get(flag, True):
                continue
            cnt = osm_engine.layer_indexed(pbf, rid, layer, cfg)
            if cnt is not None:
                _set(rid, stage=f"{label} ya indexados ({cnt}): se omite")
                continue
            _set(rid, stage=f"indexando {label}…", phase=layer)
            try:
                fn(pbf, rid, cfg, note=lambda m: _set(rid, stage=m))
            except Exception as e:      # no impide terminar; se reintentará en la próxima pasada
                logger.warning("No se pudo indexar %s: %s", label, e)
                _set(rid, **{f"{layer}_warning": str(e)})

        # 3) teselas
        tiles_path = None
        if cfg.get("build_tiles", True):
            existing = Path(cfg["tiles_dir"]) / f"{rid}.mbtiles"
            prof = _profile_file(existing)
            current = prof.read_text().strip() if prof.is_file() else ""
            if (existing.is_file() and existing.stat().st_mtime >= pbf.stat().st_mtime
                    and current == _profile_hash()):
                tiles_path = existing
                _set(rid, stage="teselas ya existentes: se omiten")
            else:
                _set(rid, stage="teselas (tilemaker)", phase="tiles")
                try:
                    tiles_path = build_tiles(pbf, rid, cfg)
                except Exception as e:  # el visor sigue funcionando sin fondo
                    logger.warning("No se pudieron generar teselas: %s", e)
                    _set(rid, tiles_warning=str(e))

        # 4) centro
        bounds = osm_engine.pbf_bounds(pbf)
        center = osm_engine.compute_center(rid, entry["province"], entry["city"], bounds, cfg)

        entry.update({
            "path": str(pbf),
            "tiles": str(tiles_path) if tiles_path else "",
            "bounds": bounds,
            "center": center,
            "places": n,
            "size_bytes": pbf.stat().st_size,
            "downloaded_at": datetime.now(timezone.utc).isoformat(),
            "active": True,
        })
        data = [e for e in _load_index(cfg) if e.get("id") != rid]
        for e in data:
            e["active"] = False
        data.append(entry)
        _save_index(data, cfg)

        if not cfg.get("keep_pbf", True):
            pbf.unlink(missing_ok=True)
            entry["path"] = ""
        _set(rid, status="done", stage="completado", progress=100,
             size_bytes=entry["size_bytes"], center=center, places=n)
        logger.info("Mapa %s listo (%d lugares, centro: %s)", rid, n, center.get("source"))
        try:
            import viewer_state
            viewer_state.notify_map_installed(entry)
        except Exception:
            pass
    except Exception as e:
        logger.exception("Error procesando %s", rid)
        _set(rid, status="error", error=str(e), progress=0)


def _profile_hash() -> str:
    import hashlib
    h = hashlib.sha1()
    for name in ("config.json", "process.lua"):
        h.update((TILEMAKER_DIR / name).read_bytes())
    return h.hexdigest()[:12]


def _profile_file(tiles: Path) -> Path:
    return tiles.with_name(tiles.name + ".profile")


def reprocess(map_id: str, cfg: dict | None = None) -> dict:
    """Regenera lo que haga falta (índice/teselas) de un mapa ya descargado, sin volver a bajarlo."""
    cfg = cfg or load_config()
    m = get_map(map_id, cfg)
    if not m or not m.get("pbf_exists"):
        return {"ok": False, "error": f"Mapa '{map_id}' no encontrado o sin PBF en disco"}
    with _lock:
        if _status.get(map_id, {}).get("status") in ("starting", "downloading", "processing"):
            return {"ok": False, "id": map_id, "error": "Ya hay un procesado en curso"}
        _status[map_id] = {"status": "processing", "stage": "reprocesando", "progress": 100}
    entry = {k: m.get(k, "") for k in ("id", "name", "region", "url", "continent", "province", "city")}
    threading.Thread(target=_pipeline, args=(entry, cfg, True), daemon=True).start()
    return {"ok": True, "id": map_id, "message": "Reprocesando"}


def build_tiles(pbf: Path, region_id: str, cfg: dict) -> Path:
    """Genera MBTiles vectoriales con tilemaker (perfil propio, sin descargas)."""
    if not find_tool("tilemaker"):
        raise RuntimeError(i18n.t("tilemaker_missing"))
    out = Path(cfg["tiles_dir"]) / f"{region_id}.mbtiles"
    tmp = Path(cfg["tiles_dir"]) / f"{region_id}.partial.mbtiles"   # tilemaker decide el formato por la extensión
    tmp.unlink(missing_ok=True)
    store = Path(cfg["tiles_dir"]) / f".store_{region_id}"
    cmd = [find_tool("tilemaker"), "--input", str(pbf), "--output", str(tmp),
           "--config", str(TILEMAKER_DIR / "config.json"),
           "--process", str(TILEMAKER_DIR / "process.lua")]
    if pbf.stat().st_size > 200_000_000:     # países grandes: usar disco en vez de RAM
        store.mkdir(parents=True, exist_ok=True)
        cmd += ["--store", str(store)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=tool_env())
        if r.returncode != 0 or not tmp.is_file():
            raise RuntimeError((r.stderr or r.stdout).strip()[-500:])
        tmp.replace(out)
        _profile_file(out).write_text(_profile_hash())
    finally:
        shutil.rmtree(store, ignore_errors=True)
        tmp.unlink(missing_ok=True)
    return out


def delete_map(map_id: str, cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    data = _load_index(cfg)
    found = next((e for e in data if e.get("id") == map_id), None)
    if not found:
        return {"ok": False, "error": f"Mapa '{map_id}' no encontrado"}
    for key in ("path", "tiles"):
        if key == "tiles" and found.get(key):
            _profile_file(Path(found[key])).unlink(missing_ok=True)
        if found.get(key):
            try:
                Path(found[key]).unlink(missing_ok=True)
            except OSError as e:
                return {"ok": False, "error": f"No se pudo borrar {key}: {e}"}
    shutil.rmtree(Path(cfg["routing_dir"]) / map_id, ignore_errors=True)
    osm_engine.delete_region(map_id, cfg)
    _save_index([e for e in data if e.get("id") != map_id], cfg)
    with _lock:
        _status.pop(map_id, None)
    return {"ok": True, "id": map_id, "message": "Mapa eliminado"}


def register_existing(selection: dict, cfg: dict | None = None) -> dict:
    """Usado por install.sh: el PBF ya está descargado; procesa y registra."""
    cfg = cfg or load_config()
    rid = selection["id"]
    entry = {
        "id": rid, "name": selection.get("name", rid), "region": selection.get("path", rid),
        "url": selection.get("url", ""), "continent": selection.get("continent", ""),
        "province": selection.get("province", ""), "city": selection.get("city", ""),
    }
    _status[rid] = {"status": "processing"}
    _pipeline(entry, cfg, skip_download=True)
    return get_download_status(rid)

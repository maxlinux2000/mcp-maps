#!/usr/bin/env python3
# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cliente Geofabrik (solo librería estándar, funciona antes de crear el venv).

- Descarga y cachea el índice oficial (estructura del repositorio).
- Navegación continente -> estado (nación) -> subregiones.
- Descarga con reanudación, archivo temporal .part y verificación MD5.
- CLI interactiva usada por install.sh:  geofabrik.py wizard --out seleccion.json
"""
from __future__ import annotations

import argparse
import hashlib
import i18n
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MIRROR = "https://download.geofabrik.de"
INDEX_NAME = "index-v1-nogeom.json"
UA = "mcp-maps/1.0 (+local offline maps server)"


# --------------------------------------------------------------------------
# Índice
# --------------------------------------------------------------------------
def _http_get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def cache_path(data_dir: Path | str) -> Path:
    return Path(data_dir) / "geofabrik_index.json"


def fetch_index(data_dir: Path | str, mirror: str = DEFAULT_MIRROR,
                refresh: bool = True) -> dict[str, dict]:
    """Devuelve {id_unico: propiedades}. Usa la caché si no hay red."""
    cache = cache_path(data_dir)
    raw: bytes | None = None
    if refresh or not cache.exists():
        try:
            raw = _http_get(f"{mirror.rstrip('/')}/{INDEX_NAME}")
            json.loads(raw)  # validar
            cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(".tmp")
            tmp.write_bytes(raw)
            tmp.replace(cache)
        except Exception as e:  # sin red -> caché
            print(f"[geofabrik] No se pudo descargar el índice ({e}).", file=sys.stderr)
            raw = None
    if raw is None:
        if not cache.exists():
            raise RuntimeError("No hay conexión con Geofabrik y no existe índice en caché.")
        raw = cache.read_bytes()
        print("[geofabrik] Usando índice en caché (modo offline).", file=sys.stderr)
    return parse_index(json.loads(raw))


def parse_index(data: dict) -> dict[str, dict]:
    props: dict[str, dict] = {}
    for f in data.get("features", []):
        p = f.get("properties") or {}
        if p.get("id"):
            props[p["id"]] = p
    return props


def children(index: dict[str, dict], parent: str | None) -> list[dict]:
    out = [p for p in index.values() if p.get("parent") == parent]
    out.sort(key=lambda p: (p.get("name") or p["id"]).lower())
    return out


def pbf_url(p: dict) -> str:
    return (p.get("urls") or {}).get("pbf") or ""


def path_of(p: dict, mirror: str = DEFAULT_MIRROR) -> str:
    """Ruta relativa ('europe/spain') a partir de la URL real del PBF."""
    u = pbf_url(p)
    rel = u.replace(mirror.rstrip("/") + "/", "", 1) if u else p["id"]
    if rel.startswith("http"):
        rel = rel.split("//", 1)[1].split("/", 1)[-1]
    return rel.removesuffix("-latest.osm.pbf")


def find_region(index: dict[str, dict], key: str, mirror: str = DEFAULT_MIRROR) -> dict | None:
    """Busca por id ('spain'), ruta ('europe/spain') o URL del pbf."""
    k = key.strip().strip("/").removesuffix("-latest.osm.pbf").removesuffix(".osm.pbf")
    k = k.replace(mirror.rstrip("/") + "/", "")
    if k in index:
        return index[k]
    for p in index.values():
        if path_of(p, mirror) == k:
            return p
    kl = k.lower()                                  # «Valencia» == «valencia»; también por nombre si es único
    for rid, p in index.items():
        if rid.lower() == kl:
            return p
    named = [p for p in index.values() if (p.get("name") or "").lower() == kl and pbf_url(p)]
    return named[0] if len(named) == 1 else None


def lineage(index: dict[str, dict], p: dict) -> list[dict]:
    chain = [p]
    while chain[-1].get("parent") and chain[-1]["parent"] in index:
        chain.append(index[chain[-1]["parent"]])
    return list(reversed(chain))


def remote_size(url: str) -> int | None:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n else None
    except Exception:
        return None


def human(n: int | float | None) -> str:
    if not n:
        return "?"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1000
    return "?"


# --------------------------------------------------------------------------
# Descarga robusta
# --------------------------------------------------------------------------
def download_file(url: str, dest: Path, progress: Callable[[int, int], None] | None = None,
                  verify_md5: bool = True, retries: int = 5) -> Path:
    """Descarga con reanudación a dest.part y renombra al terminar."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    last_err: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            have = part.stat().st_size if part.exists() else 0
            headers = {"User-Agent": UA}
            if have:
                headers["Range"] = f"bytes={have}-"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                status = getattr(r, "status", 200)
                if have and status != 206:      # el servidor ignoró Range
                    have = 0
                    part.unlink(missing_ok=True)
                length = r.headers.get("Content-Length")
                total = (int(length) + have) if length else 0
                mode = "ab" if have else "wb"
                done = have
                with open(part, mode) as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total)
            if total and part.stat().st_size != total:
                raise IOError(f"Descarga incompleta ({part.stat().st_size}/{total} bytes)")
            break
        except urllib.error.HTTPError as e:
            if e.code == 416:                    # ya estaba completo
                break
            last_err = e
        except Exception as e:
            last_err = e
        if attempt == retries:
            raise RuntimeError(f"Descarga fallida tras {retries} intentos: {last_err}")
        time.sleep(min(30, 2 ** attempt))

    if verify_md5:
        _verify_md5(url, part)
    part.replace(dest)
    return dest


def _verify_md5(url: str, path: Path) -> None:
    try:
        txt = _http_get(url + ".md5", timeout=30).decode().split()
        expected = txt[0].lower()
    except Exception:
        return  # sin .md5 disponible: no bloquear
    h = hashlib.md5()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 22), b""):
            h.update(blk)
    if h.hexdigest() != expected:
        path.unlink(missing_ok=True)
        raise RuntimeError(i18n.t("md5_bad"))


# --------------------------------------------------------------------------
# Asistente interactivo (install.sh)
# --------------------------------------------------------------------------
def _menu(title: str, items: list[dict], index_sizes: bool = False) -> dict | None:
    print(f"\n=== {title} ===")
    for i, p in enumerate(items, 1):
        print(f"  {i:3d}) {p.get('name') or p['id']}")
    print("    q) Cancelar")
    while True:
        try:
            c = input("Elige número: ").strip().lower()
        except EOFError:
            return None
        if c in ("q", "quit", "salir"):
            return None
        if c.isdigit() and 1 <= int(c) <= len(items):
            return items[int(c) - 1]
        print("Opción no válida.")


def wizard(data_dir: Path, mirror: str, out: Path, refresh: bool = True) -> int:
    index = fetch_index(data_dir, mirror, refresh=refresh)

    continents = children(index, None)
    cont = _menu("¿Qué continente?", continents)
    if cont is None:
        return 1

    # Estado (nación): hijos directos del continente. Si no tiene (p. ej. Rusia), es él mismo.
    state = cont
    kids = children(index, cont["id"])
    while kids:
        sel = _menu(f"¿Qué Estado? (bajo {cont.get('name')})" if state is cont
                    else f"Subregión de {state.get('name')}", kids)
        if sel is None:
            return 1
        state = sel
        if pbf_url(state):
            break
        kids = children(index, state["id"])   # sin PBF propio: bajar un nivel

    url = pbf_url(state)
    if not url:
        print("Esta región no tiene PBF descargable.", file=sys.stderr)
        return 1

    print("\n(Opcional) Solo sirven para centrar el mapa al arrancar. "
          "Pulsa Enter para omitir; se usará la capital.")
    province = input("Provincia / región: ").strip()
    city = input("Ciudad / pueblo: ").strip()

    size = remote_size(url)
    print(f"\nMapa a descargar: {state.get('name')} ({state['id']})")
    print(f"  URL:     {url}")
    print(f"  Tamaño:  {human(size)}")
    print(f"  Centro:  {city or province or 'capital de la nación'}")

    sel = {
        "id": state["id"],
        "name": state.get("name") or state["id"],
        "path": path_of(state, mirror),
        "url": url,
        "continent": cont["id"],
        "size_bytes": size,
        "province": province,
        "city": city,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(sel, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def _bar(done: int, total: int) -> None:
    if total:
        pct = done * 100 // total
        sys.stderr.write(f"\r  {pct:3d}%  {human(done)} / {human(total)}   ")
    else:
        sys.stderr.write(f"\r  {human(done)}   ")
    sys.stderr.flush()


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("wizard", "fetch-index", "download"):
        s = sub.add_parser(name)
        s.add_argument("--data-dir", default=str(ROOT / "data"))
        s.add_argument("--mirror", default=DEFAULT_MIRROR)
        if name == "wizard":
            s.add_argument("--out", required=True)
            s.add_argument("--offline", action="store_true", help="usar solo la caché")
        if name == "download":
            s.add_argument("--url", required=True)
            s.add_argument("--dest", required=True)
    a = ap.parse_args()

    if a.cmd == "fetch-index":
        idx = fetch_index(a.data_dir, a.mirror)
        print(f"Índice OK: {len(idx)} regiones")
        return 0
    if a.cmd == "wizard":
        try:
            return wizard(Path(a.data_dir), a.mirror, Path(a.out), refresh=not a.offline)
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
    if a.cmd == "download":
        try:
            download_file(a.url, Path(a.dest), _bar)
            sys.stderr.write("\n")
            return 0
        except Exception as e:
            print(f"\nERROR: {e}", file=sys.stderr)
            return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())

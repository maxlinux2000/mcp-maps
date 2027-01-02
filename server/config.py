# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Configuración: mcp.json (contrato KASAII) + mcp-maps.env (token y ajustes) + localización de herramientas."""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MCP_JSON = PROJECT_ROOT / "mcp.json"
ENV_FILE = PROJECT_ROOT / "mcp-maps.env"
LEGACY_CONFIG = PROJECT_ROOT / "configuration.json"   # versión anterior (solo se importa)
DEFAULT_PORT = 10008
IS_WINDOWS = sys.platform.startswith("win")

DEFAULT_MCP_JSON: dict[str, Any] = {
    "schema": 1,
    "name": "maps",
    "icon": "🗺️",
    "display_name": {"es": "Mapas", "en": "Maps", "fr": "Cartes", "it": "Mappe", "de": "Karten"},
    "description": {
        "es": "Mapas sin conexión (OpenStreetMap): búsqueda, rutas A→B, GPS USB y visor junto al chat",
        "en": "Offline maps (OpenStreetMap): search, A→B routes, USB GPS and a viewer next to the chat",
        "fr": "Cartes hors ligne (OpenStreetMap) : recherche, itinéraires A→B, GPS USB et visionneuse à côté du chat",
        "it": "Mappe offline (OpenStreetMap): ricerca, percorsi A→B, GPS USB e visualizzatore accanto alla chat",
        "de": "Offline-Karten (OpenStreetMap): Suche, A→B-Routen, USB-GPS und ein Kartenfenster neben dem Chat"},
    "enabled": True,
    "transport": "streamable-http",
    "host": "127.0.0.1",
    "port": DEFAULT_PORT,
    "path": "/mcp",
    "url": f"http://127.0.0.1:{DEFAULT_PORT}/mcp",
    "auth": {"type": "none"},
    "webui_port": DEFAULT_PORT + 1,
    "webui_url": f"http://127.0.0.1:{DEFAULT_PORT + 1}",
    "geofabrik_mirror": "https://download.geofabrik.de",
    "data_dir": "data",
    "pbf_dir": "data/pbf",
    "db_dir": "data/db",
    "tiles_dir": "data/tiles",
    "routing_dir": "data/routing",
    "max_search_results": 20,
    "keep_pbf": True,
    "build_tiles": True,
    "index_streets": True,
    "index_admin": True,
    "index_postcodes": True,
    "index_routing": False,          # rutas offline (Valhalla): más disco y tiempo; se activa en el instalador
    "gps_enabled": True,
    "gps_port": "auto",              # "auto" o un puerto concreto (/dev/ttyACM0, COM5…)
    "gps_baud": 0,                   # 0 = detectar
    "gps_probe_all_ports": False,    # True: probar también puertos serie que no parecen GPS
    # Orígenes permitidos para CORS (admite comodines).
    "cors_origins": ["http://localhost:*", "http://127.0.0.1:*"],
    "log_level": "INFO",
}
_LEGACY_KEYS = ("geofabrik_mirror", "max_search_results", "keep_pbf", "build_tiles",
                "index_streets", "index_admin", "index_postcodes", "cors_origins", "log_level")
_DIR_KEYS = ("data_dir", "pbf_dir", "db_dir", "tiles_dir", "routing_dir")


# --------------------------------------------------------------------------
# Ficheros
# --------------------------------------------------------------------------
def _read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json(p: Path, data: dict) -> None:
    """Escritura atómica (temporal + os.replace); reintenta si Windows tiene el fichero abierto."""
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for i in range(8):
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            if i == 7:
                raise
            time.sleep(0.15)


def load_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Lee CLAVE=valor (ignora comentarios) y lo vuelca en os.environ sin pisar lo ya definido."""
    out: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        out[k] = v
        os.environ.setdefault(k, v)
    return out


def _merged() -> dict:
    data = dict(DEFAULT_MCP_JSON)
    legacy = _read_json(LEGACY_CONFIG)
    for k in _LEGACY_KEYS:
        if k in legacy:
            data[k] = legacy[k]
    data.update(_read_json(MCP_JSON))        # lo que ya hay en mcp.json manda (enabled, claves ajenas…)
    return data


def ensure_mcp_json() -> dict:
    data = _merged()
    if not MCP_JSON.exists():
        _write_json(MCP_JSON, data)
    return data


def upgrade_mcp_json() -> None:
    """Pone al día un mcp.json de versiones anteriores: icono y nombre/descripción en 4 idiomas (solo si seguían siendo los de fábrica)."""
    cur = _read_json(MCP_JSON)
    if not cur:
        return
    ch: dict[str, Any] = {}
    if "icon" not in cur:
        ch["icon"] = DEFAULT_MCP_JSON["icon"]
    if isinstance(cur.get("display_name"), str) and cur["display_name"].strip() in ("Mapas", "Maps", "MCP Maps", ""):
        ch["display_name"] = DEFAULT_MCP_JSON["display_name"]
    if isinstance(cur.get("description"), str) and cur["description"].startswith(("Mapas locales", "Mapas sin conexión", "Offline maps")):
        ch["description"] = DEFAULT_MCP_JSON["description"]
    if ch:
        update_mcp_json(**ch)


def update_mcp_json(**changes: Any) -> dict:
    """Actualiza claves conservando `enabled` y todo lo que no conocemos."""
    data = _merged()
    data.update(changes)
    _write_json(MCP_JSON, data)
    return data


def load_config() -> dict[str, Any]:
    load_env_file()
    data = _merged()
    cfg = dict(data)
    # Contrato KASAII 2.8.0: los servidores MCP escuchan SOLO en este equipo, aunque el usuario ofrezca el modelo en la red
    # de casa (eso lo hace KASAII en su propio puerto). Cualquier otro valor de host/webui_host se ignora.
    cfg["mcp_host"] = "127.0.0.1"
    cfg["mcp_port"] = int(data["port"])
    cfg["webui_host"] = "127.0.0.1"
    if str(data.get("host", "127.0.0.1")) not in ("127.0.0.1", "localhost") or str(data.get("webui_host", "127.0.0.1")) not in ("127.0.0.1", "localhost"):
        print("AVISO: 'host' / 'webui_host' de mcp.json se ignoran: este servidor escucha siempre solo en 127.0.0.1.", file=sys.stderr, flush=True)
    cfg["webui_port"] = int(data["webui_port"])
    for key in _DIR_KEYS:
        p = Path(cfg[key])
        if not p.is_absolute():
            cfg[key] = str(PROJECT_ROOT / p)
    return cfg


def ensure_dirs(cfg: dict[str, Any] | None = None) -> None:
    cfg = cfg or load_config()
    for key in _DIR_KEYS:
        Path(cfg[key]).mkdir(parents=True, exist_ok=True)


def tmp_dir(cfg: dict[str, Any] | None = None) -> str:
    """Temporales dentro de la carpeta del servidor (nada en /tmp compartido)."""
    cfg = cfg or load_config()
    p = Path(cfg["data_dir"]) / "tmp"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


# --------------------------------------------------------------------------
# Herramientas externas (osmium, tilemaker): PATH + carpeta .tools del servidor
# --------------------------------------------------------------------------
def _tool_dirs() -> list[Path]:
    t = PROJECT_ROOT / ".tools"
    c = t / "conda"            # entorno de micromamba (osmium…): su prefijo no puede mezclarse con otros ficheros
    return [t / "bin", c / "bin", c / "Library" / "bin", c / "Library" / "usr" / "bin", c / "Scripts", c]


def find_tool(name: str) -> str | None:
    exts = [".exe", ".cmd", ".bat", ""] if IS_WINDOWS else [""]
    for d in _tool_dirs():
        for e in exts:
            f = d / (name + e)
            if f.is_file():
                return str(f)
    return shutil.which(name)


def tool_env() -> dict[str, str]:
    """Entorno para lanzar herramientas (en Windows las DLL de conda viven junto al .exe)."""
    env = dict(os.environ)
    extra = [str(d) for d in _tool_dirs() if d.is_dir()]
    if extra:
        env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    return env


# --------------------------------------------------------------------------
# Puertos
# --------------------------------------------------------------------------
def port_free(port: int, host: str = "127.0.0.1") -> bool:
    if not (0 < port < 65535):
        return False
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if not IS_WINDOWS:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def find_free_pair(start: int = DEFAULT_PORT, host: str = "127.0.0.1", limit: int = 500) -> tuple[int, int]:
    """Primer par de puertos consecutivos libres (p, p+1) a partir de `start`."""
    for p in range(start, start + limit):
        if port_free(p, host) and port_free(p + 1, host):
            return p, p + 1
    raise RuntimeError(f"No hay dos puertos consecutivos libres desde {start}")


# --------------------------------------------------------------------------
# Configuración inicial (contrato KASAII: "setup_url" mientras falte configurar)
# --------------------------------------------------------------------------
def _setup_marker() -> Path:
    return PROJECT_ROOT / "data" / ".setup_done"


def setup_done() -> bool:
    return _setup_marker().is_file()


def tilemaker_pending() -> bool:
    """tilemaker (opcional) falta y el usuario no ha dicho «omitir»: la página de configuración sigue ofreciéndolo."""
    if not find_tool("osmium"):                      # obligatorio: sin él no se puede indexar ningún mapa
        return True
    return not find_tool("tilemaker") and not (PROJECT_ROOT / "data" / ".tilemaker_skipped").is_file()


def mark_setup_done() -> None:
    m = _setup_marker()
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text("1\n", encoding="utf-8")
    sync_setup_url()


def sync_setup_url() -> None:
    """Escribe `setup_url` en mcp.json mientras no se haya terminado la configuración y lo quita (atómicamente) después."""
    data = _merged()
    if setup_done() and not tilemaker_pending():
        if "setup_url" in data:
            data.pop("setup_url")
            _write_json(MCP_JSON, data)
        return
    want = f"http://127.0.0.1:{data['webui_port']}/setup"
    if data.get("setup_url") != want:
        data["setup_url"] = want
        _write_json(MCP_JSON, data)


def save_ports(port: int, webui_port: int) -> None:
    cur = _merged()
    host = "127.0.0.1"                      # siempre local (contrato KASAII 2.8.0), diga lo que diga el fichero
    cur["host"] = cur["webui_host"] = host
    update_mcp_json(port=port, webui_port=webui_port,
                    url=f"http://{host}:{port}{cur.get('path', '/mcp')}",
                    webui_url=f"http://{host}:{webui_port}", host=host, webui_host=host)
    sync_setup_url()

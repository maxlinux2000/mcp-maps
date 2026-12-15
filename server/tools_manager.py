# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Programas externos que el servidor se descarga él mismo en la configuración inicial (contrato KASAII: «bundled»).

Versión fija + sha256 comprobado + solo https. Sin sha256 en tools.json el activo se considera «aún no publicado» y no se descarga.
Todo va a <carpeta>/.tools/bin: sin permisos de administrador.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import shutil
import threading
import urllib.request
import zipfile
from pathlib import Path

import config
import i18n

logger = logging.getLogger("tools")
MANIFEST = config.PROJECT_ROOT / "tools.json"
_state: dict[str, dict] = {}
_lock = threading.Lock()


def platform_key() -> str:
    m = platform.machine().lower()
    arch = "arm64" if m in ("arm64", "aarch64") else "x64"
    osn = {"linux": "linux", "darwin": "macos", "win32": "windows"}.get(
        "win32" if config.IS_WINDOWS else ("darwin" if platform.system() == "Darwin" else "linux"), "linux")
    return f"{osn}-{arch}"


def _manifest() -> dict:
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def asset(name: str) -> dict | None:
    a = ((_manifest().get(name) or {}).get("assets") or {}).get(platform_key())
    return a if a and a.get("url", "").startswith("https://") and a.get("sha256") else None


def skipped(name: str) -> bool:
    return (config.PROJECT_ROOT / "data" / f".{name}_skipped").is_file()


def set_skipped(name: str, value: bool) -> None:
    f = config.PROJECT_ROOT / "data" / f".{name}_skipped"
    f.parent.mkdir(parents=True, exist_ok=True)
    if value:
        f.write_text("1\n")
    else:
        f.unlink(missing_ok=True)


def status(name: str = "tilemaker") -> dict:
    with _lock:
        st = dict(_state.get(name, {"status": "idle"}))
    path = config.find_tool(name)
    st.update(present=bool(path), path=path, downloadable=asset(name) is not None,
              skipped=skipped(name), platform=platform_key())
    return st


def _set(name: str, **kw) -> None:
    with _lock:
        _state.setdefault(name, {}).update(kw)


def _download(a: dict, dest_file: Path, name: str, scale: tuple[int, int] = (0, 100)) -> None:
    """Descarga https con sha256 obligatorio; el progreso se reparte en `scale` (% del total de la tarea)."""
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(a["url"], headers={"User-Agent": "mcp-maps"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=60) as r, open(dest_file, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            b = r.read(1 << 16)
            if not b:
                break
            f.write(b)
            h.update(b)
            done += len(b)
            pct = scale[0] + (scale[1] - scale[0]) * done / total if total else scale[0]
            _set(name, progress=int(pct), downloaded=done, total=total)
    if h.hexdigest().lower() != a["sha256"].lower():
        dest_file.unlink(missing_ok=True)
        raise RuntimeError(i18n.t("hash_bad"))


def install(name: str = "tilemaker") -> dict:
    if name == "osmium":
        if not asset("micromamba"):
            return {"ok": False, "error": "no_asset"}
    elif not asset(name):
        return {"ok": False, "error": "no_asset"}
    with _lock:
        if _state.get(name, {}).get("status") == "running":
            return {"ok": False, "error": "running"}
        _state[name] = {"status": "running", "progress": 0}
    target = _install_osmium if name == "osmium" else _install
    threading.Thread(target=target, args=(name, i18n.lang()), daemon=True).start()
    return {"ok": True}


def _finish(name: str) -> None:
    _set(name, status="done", progress=100)
    try:
        config.sync_setup_url()
    except Exception:
        pass


def _install(name: str, lang: str) -> None:
    i18n.set_lang(lang)
    a = asset(name)
    dest = config.PROJECT_ROOT / ".tools" / "bin"
    tmp = config.PROJECT_ROOT / ".tools" / f"{name}.download"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        _download(a, tmp, name)
        exe = name + (".exe" if config.IS_WINDOWS else "")
        out = dest / exe
        with zipfile.ZipFile(tmp) as z:
            member = a.get("member") or exe
            names = z.namelist()
            if member not in names:
                member = next((n for n in names if n.endswith("/" + exe) or n == exe), None)
            if not member:
                raise RuntimeError(i18n.t("zip_bad"))
            with z.open(member) as src, open(str(out) + ".part", "wb") as dst:
                shutil.copyfileobj(src, dst)
        os.replace(str(out) + ".part", out)
        if not config.IS_WINDOWS:
            out.chmod(0o755)
        if config.IS_WINDOWS and name == "tilemaker" and _missing_vcredist(out):
            out.unlink(missing_ok=True)
            raise RuntimeError(i18n.t("vcredist"))
        _finish(name)
    except Exception as e:
        logger.warning("No se pudo instalar %s: %s", name, e)
        _set(name, status="error", error=str(e))
    finally:
        tmp.unlink(missing_ok=True)


def _missing_vcredist(exe: Path) -> bool:
    """True si el .exe no arranca porque falta MSVCP140/VCRUNTIME140 (STATUS_DLL_NOT_FOUND, 0xC0000135)."""
    import subprocess
    try:
        r = subprocess.run([str(exe), "--help"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        return r.returncode in (0xC0000135, -1073741515, 3221225781)
    except Exception:
        return False


def micromamba_path() -> Path:
    return config.PROJECT_ROOT / ".tools" / ("micromamba.exe" if config.IS_WINDOWS else "micromamba")


def _install_osmium(name: str, lang: str) -> None:
    """osmium-tool desde conda-forge con un micromamba FIJADO (sha256), sin permisos de administrador y reintentable."""
    import subprocess
    i18n.set_lang(lang)
    tools = config.PROJECT_ROOT / ".tools"
    try:
        mm = micromamba_path()
        if not mm.is_file():
            _download(asset("micromamba"), mm, name, (0, 15))
            if not config.IS_WINDOWS:
                mm.chmod(0o755)
        _set(name, progress=20, phase="conda")
        spec = (_manifest().get("osmium") or {}).get("conda", "osmium-tool")
        env = dict(os.environ, MAMBA_ROOT_PREFIX=str(tools / "root"))
        prefix = tools / "conda"
        cmd = [str(mm), "install" if (prefix / "conda-meta").is_dir() else "create", "-y", "-q", "-p", str(prefix),
               "-c", "conda-forge", spec]
        r = subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=1800)
        if r.returncode != 0 or not config.find_tool("osmium"):
            raise RuntimeError(((r.stderr or r.stdout) or "").strip()[-300:] or "conda-forge")
        try:                                           # la caché de paquetes (~34 MB) ya no hace falta
            subprocess.run([str(mm), "clean", "-a", "-y"], env=env, stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=300)
        except Exception:
            pass
        _finish(name)
    except Exception as e:
        logger.warning("No se pudo instalar osmium: %s", e)
        _set(name, status="error", error=str(e))

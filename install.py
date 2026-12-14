#!/usr/bin/env python3
# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""MCP Maps – instalador multiplataforma (Linux, macOS, Windows) para el catálogo de KASAII.

Contrato (secciones «Instalación desde el catálogo» y «Instalación ligera»):
  · NO interactivo: sin preguntas, sin sudo/administrador, sin pausas, sin navegador.
  · Instalación LIGERA: no descarga mapas. El mapa se elige después, en la página de configuración
    (`setup_url` de mcp.json) que sirve el propio servidor.
  · Reinstalable encima: conserva data/, mcp.json, mcp-maps.env (token), .venv y .tools.
  · Código de salida 0 solo si todo ha ido bien; el ÚLTIMO mensaje explica el motivo del fallo.
  · Mensajes en el idioma de KASAII (KASAII_LANG: es, en, fr, it; si no, inglés).
  · No toca `.kasaii-installed.json` (lo escribe KASAII) y no usa bloqueos globales ni puertos fijos.
  · No crea servicios (--no-service se acepta y no hace nada); --service es opcional, para usarlo sin KASAII.

Uso:  python3 install.py [--home DIR] [--no-service] [-y] [--service] [--uninstall]
Variables: IA_DIR, KASAII=1, KASAII_TARGET, KASAII_VERSION, KASAII_LANG  (el argumento --home manda sobre todas).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

SYSTEM = platform.system()                       # Linux | Darwin | Windows
IS_WIN = SYSTEM == "Windows"
IS_MAC = SYSTEM == "Darwin"
NAME = "maps"
SRC = Path(__file__).resolve().parent
CODE = ("server", "webui")
OLD_CODE = ("installer", "install-macos.sh", "install-macos.bat")       # restos de versiones anteriores
FILES = ("install.py", "install.sh", "install.ps1", "install.bat", "start-mcp-maps.sh",
         "start-mcp-maps.bat", "requirements.txt", "requirements-optional.txt", "README.md", "kasaii.json", "tools.json")
SERVICE_NAME = "mcp-maps"

DEST: Path = SRC
VENV: Path = SRC / ".venv"
VENV_PY: Path = VENV / "bin" / "python"
TOOLS: Path = SRC / ".tools"


# --------------------------------------------------------------------------
# Mensajes (es, en, fr, it)
# --------------------------------------------------------------------------
MSG = {
    "title": {"es": "MCP Maps · instalación", "en": "MCP Maps · installation",
              "fr": "MCP Maps · installation", "it": "MCP Maps · installazione"},
    "dest": {"es": "Instalando en {0}", "en": "Installing into {0}", "fr": "Installation dans {0}", "it": "Installazione in {0}"},
    "code": {"es": "Copiando el programa…", "en": "Copying the program…", "fr": "Copie du programme…", "it": "Copia del programma…"},
    "migrated": {"es": "Datos de una instalación anterior movidos a {0}.", "en": "Data from a previous installation moved to {0}.",
                 "fr": "Données d'une installation précédente déplacées vers {0}.", "it": "Dati di un'installazione precedente spostati in {0}."},
    "oldsvc": {"es": "Servicio antiguo desactivado y eliminado.", "en": "Old service disabled and removed.",
               "fr": "Ancien service désactivé et supprimé.", "it": "Vecchio servizio disattivato e rimosso."},
    "venv": {"es": "Preparando Python y sus paquetes (puede tardar unos minutos)…", "en": "Preparing Python and its packages (may take a few minutes)…",
             "fr": "Préparation de Python et de ses paquets (quelques minutes)…", "it": "Preparazione di Python e dei pacchetti (può richiedere qualche minuto)…"},
    "venv_conda": {"es": "Este Python no puede crear entornos virtuales (falta python3-venv); descargo uno propio sin permisos de administrador…",
                   "en": "This Python cannot create virtual environments (python3-venv is missing); downloading a private one without admin rights…",
                   "fr": "Ce Python ne peut pas créer d'environnements virtuels (python3-venv manque) ; je télécharge le mien sans droits administrateur…",
                   "it": "Questo Python non può creare ambienti virtuali (manca python3-venv); ne scarico uno privato senza permessi di amministratore…"},
    "pip_fail": {"es": "No se pudieron instalar los paquetes de Python obligatorios ({0}). Comprueba la conexión a Internet.",
                 "en": "The required Python packages could not be installed ({0}). Check the Internet connection.",
                 "fr": "Les paquets Python obligatoires n'ont pas pu être installés ({0}). Vérifiez la connexion Internet.",
                 "it": "Impossibile installare i pacchetti Python obbligatori ({0}). Controlla la connessione a Internet."},
    "opt_missing": {"es": "Aviso: falta {0}: {1} no estará disponible.", "en": "Notice: {0} is missing: {1} will not be available.",
                    "fr": "Attention : {0} manque : {1} ne sera pas disponible.", "it": "Avviso: manca {0}: {1} non sarà disponibile."},
    "w_shapely": {"es": "límites administrativos", "en": "administrative boundaries", "fr": "limites administratives", "it": "confini amministrativi"},
    "w_serial": {"es": "GPS USB", "en": "USB GPS", "fr": "GPS USB", "it": "GPS USB"},
    "w_valhalla": {"es": "rutas sin conexión", "en": "offline routes", "fr": "itinéraires hors ligne", "it": "percorsi offline"},
    "tools": {"es": "Herramientas del mapa (osmium, tilemaker)…", "en": "Map tools (osmium, tilemaker)…",
              "fr": "Outils de carte (osmium, tilemaker)…", "it": "Strumenti della mappa (osmium, tilemaker)…"},
    "osmium_later": {"es": "osmium-tool se descargará en la configuración inicial (se puede reintentar allí).",
                     "en": "osmium-tool will be downloaded in the initial setup (you can retry there).",
                     "fr": "osmium-tool sera téléchargé lors de la configuration initiale (réessai possible).",
                     "it": "osmium-tool verrà scaricato nella configurazione iniziale (lì si può riprovare)."},
    "get_osmium": {"es": "Descargando osmium-tool (conda-forge, sin permisos de administrador)…",
                   "en": "Downloading osmium-tool (conda-forge, no admin rights)…",
                   "fr": "Téléchargement d'osmium-tool (conda-forge, sans droits administrateur)…",
                   "it": "Scaricamento di osmium-tool (conda-forge, senza permessi di amministratore)…"},
    "osmium_fail": {"es": "No se pudo instalar osmium-tool (¿sin conexión a Internet?). Sin él no se puede indexar ningún mapa.",
                    "en": "osmium-tool could not be installed (no Internet connection?). Without it no map can be indexed.",
                    "fr": "osmium-tool n'a pas pu être installé (pas de connexion Internet ?). Sans lui, aucune carte ne peut être indexée.",
                    "it": "Impossibile installare osmium-tool (nessuna connessione a Internet?). Senza di esso nessuna mappa può essere indicizzata."},
    "get_tilemaker": {"es": "Buscando tilemaker (dibuja el fondo del mapa)…", "en": "Looking for tilemaker (draws the map background)…",
                      "fr": "Recherche de tilemaker (dessine le fond de carte)…", "it": "Ricerca di tilemaker (disegna lo sfondo della mappa)…"},
    "tilemaker_warn": {"es": "Aviso: tilemaker no está instalado todavía. Se ofrece en la configuración inicial; sin él el mapa funciona (búsqueda, rutas, GPS) pero sin fondo dibujado.",
                       "en": "Notice: tilemaker is not installed yet. It is offered in the initial setup; without it the map works (search, routes, GPS) but without a drawn background.",
                       "fr": "Attention : tilemaker n'est pas encore installé. Il est proposé lors de la configuration initiale ; sans lui la carte fonctionne (recherche, itinéraires, GPS) mais sans fond dessiné.",
                       "it": "Avviso: tilemaker non è ancora installato. Viene proposto nella configurazione iniziale; senza di esso la mappa funziona (ricerca, percorsi, GPS) ma senza sfondo disegnato."},
    "config": {"es": "Escribiendo la configuración y eligiendo puertos…", "en": "Writing the configuration and choosing ports…",
               "fr": "Écriture de la configuration et choix des ports…", "it": "Scrittura della configurazione e scelta delle porte…"},
    "ports": {"es": "Puertos: MCP {0} · WebUI {1}", "en": "Ports: MCP {0} · WebUI {1}", "fr": "Ports : MCP {0} · WebUI {1}", "it": "Porte: MCP {0} · WebUI {1}"},
    "svc_none": {"es": "No se instala ningún servicio: KASAII arranca y para el servidor.", "en": "No service is installed: KASAII starts and stops the server.",
                 "fr": "Aucun service n'est installé : KASAII démarre et arrête le serveur.", "it": "Nessun servizio installato: KASAII avvia e ferma il server."},
    "svc_ok": {"es": "Servicio instalado (opción --service).", "en": "Service installed (--service option).",
               "fr": "Service installé (option --service).", "it": "Servizio installato (opzione --service)."},
    "done": {"es": "Instalación terminada. El mapa se elige al abrir el plugin por primera vez (configuración inicial).",
             "en": "Installation finished. The map is chosen the first time you open the plugin (initial setup).",
             "fr": "Installation terminée. La carte se choisit à la première ouverture du plugin (configuration initiale).",
             "it": "Installazione terminata. La mappa si sceglie alla prima apertura del plugin (configurazione iniziale)."},
    "py_old": {"es": "Hace falta Python 3.9 o superior (tienes {0}).", "en": "Python 3.9 or newer is required (you have {0}).",
               "fr": "Python 3.9 ou supérieur est requis (vous avez {0}).", "it": "Serve Python 3.9 o superiore (hai {0})."},
    "nocopy": {"es": "No se pudo copiar el programa a {0}: {1}", "en": "The program could not be copied to {0}: {1}",
               "fr": "Impossible de copier le programme vers {0} : {1}", "it": "Impossibile copiare il programma in {0}: {1}"},
    "uninstalled": {"es": "Desinstalado (servicios antiguos eliminados). La carpeta {0} se conserva: bórrala a mano si quieres quitar los mapas.",
                    "en": "Uninstalled (old services removed). The folder {0} is kept: delete it by hand to remove the maps.",
                    "fr": "Désinstallé (anciens services supprimés). Le dossier {0} est conservé : supprimez-le à la main pour retirer les cartes.",
                    "it": "Disinstallato (vecchi servizi rimossi). La cartella {0} resta: eliminala a mano per rimuovere le mappe."},
    "fail": {"es": "ERROR: {0}", "en": "ERROR: {0}", "fr": "ERREUR : {0}", "it": "ERRORE: {0}"},
}


def lang() -> str:
    v = (os.environ.get("KASAII_LANG") or "").lower().replace("_", "-").split("-")[0]
    return v if v in ("es", "en", "fr", "it") else "en"


def m(key: str, *a) -> str:
    t = MSG[key].get(lang()) or MSG[key]["en"]
    for i, x in enumerate(a):
        t = t.replace("{%d}" % i, str(x))
    return t


class Fail(Exception):
    """Fallo con un motivo claro (se imprime como último mensaje)."""


def say(msg: str = "") -> None:
    print(msg, flush=True)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    kw.setdefault("stdin", subprocess.DEVNULL)          # nada de preguntas: ningún hijo espera teclado
    return subprocess.run(cmd, **kw)


# --------------------------------------------------------------------------
# 1) Copia del código (reinstalable encima: no toca data/, mcp.json, .env, .venv, .tools)
# --------------------------------------------------------------------------
def copy_code() -> None:
    try:
        DEST.mkdir(parents=True, exist_ok=True)
        if SRC == DEST:
            return
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        for d in CODE:
            shutil.copytree(SRC / d, DEST / d, dirs_exist_ok=True, ignore=ignore)
        for f in FILES:
            if (SRC / f).is_file():
                shutil.copy2(SRC / f, DEST / f)
        if (SRC / "assets").is_dir():
            shutil.copytree(SRC / "assets", DEST / "assets", dirs_exist_ok=True)
        for old in OLD_CODE:                                   # restos de versiones anteriores
            p = DEST / old
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
        (DEST / "server" / "installer_ui.py").unlink(missing_ok=True)
        if not IS_WIN:
            for f in DEST.glob("*.sh"):
                f.chmod(0o755)
    except OSError as e:
        raise Fail(m("nocopy", DEST, e))


def migrate_legacy_data() -> None:
    """Datos de una carpeta de instalación anterior (la del código fuente) → destino, solo si el destino está vacío."""
    src, dst = SRC / "data", DEST / "data"
    if SRC == DEST or not src.is_dir():
        return
    has = any(src.glob("pbf/*.pbf")) or (src / "db" / "places.db").is_file()
    if not has or any(dst.glob("pbf/*.pbf")) or (dst / "db" / "places.db").is_file():
        return
    for sub in ("pbf", "db", "tiles", "routing"):
        (dst / sub).mkdir(parents=True, exist_ok=True)
        if (src / sub).is_dir():
            for f in (src / sub).iterdir():
                if f.name != ".gitkeep":
                    shutil.move(str(f), str(dst / sub / f.name))
    for f in ("maps_index.json", "geofabrik_index.json"):
        if (src / f).is_file():
            shutil.move(str(src / f), str(dst / f))
    idx = dst / "maps_index.json"
    if idx.is_file():
        data = json.loads(idx.read_text(encoding="utf-8"))
        for mp in data:
            for k in ("path", "tiles"):
                if mp.get(k):
                    mp[k] = mp[k].replace(str(SRC), str(DEST))
        idx.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    for f in ("configuration.json", "mcp.json"):
        if (SRC / f).is_file() and not (DEST / f).exists():
            shutil.copy2(SRC / f, DEST / f)
    say(m("migrated", dst))


# --------------------------------------------------------------------------
# 2) Servicios antiguos (el contrato: ya no se usan servicios)
# --------------------------------------------------------------------------
def remove_old_services() -> None:
    try:
        removed = False
        if SYSTEM == "Linux" and shutil.which("systemctl"):
            unit = Path.home() / ".config/systemd/user" / f"{SERVICE_NAME}.service"
            if unit.exists():
                run(["systemctl", "--user", "disable", "--now", f"{SERVICE_NAME}.service"], capture_output=True)
                unit.unlink()
                run(["systemctl", "--user", "daemon-reload"], capture_output=True)
                removed = True
        elif SYSTEM == "Darwin":
            agents = Path.home() / "Library/LaunchAgents"
            for plist in list(agents.glob(f"*{SERVICE_NAME}*.plist")) if agents.is_dir() else []:
                run(["launchctl", "bootout", f"gui/{os.getuid()}", str(plist)], capture_output=True)
                plist.unlink()
                removed = True
        elif IS_WIN:
            run(["schtasks", "/End", "/TN", SERVICE_NAME], capture_output=True)
            r = run(["schtasks", "/Delete", "/TN", SERVICE_NAME, "/F"], capture_output=True)
            removed = r.returncode == 0
        if removed:
            say(m("oldsvc"))
    except Exception:          # nunca bloquear la instalación por esto
        pass


def install_service() -> None:
    """Opción --service: para usar el servidor SIN KASAII. Por defecto no se instala nada."""
    launcher = DEST / ("start-mcp-maps.bat" if IS_WIN else "start-mcp-maps.sh")
    if SYSTEM == "Linux":
        unit = Path.home() / ".config/systemd/user" / f"{SERVICE_NAME}.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(f"[Unit]\nDescription=MCP Maps\nAfter=network.target\n\n[Service]\n"
                        f"WorkingDirectory={DEST}\nExecStart=/bin/sh {launcher}\nRestart=on-failure\n\n"
                        f"[Install]\nWantedBy=default.target\n", encoding="utf-8")
        run(["systemctl", "--user", "daemon-reload"])
        run(["systemctl", "--user", "enable", "--now", f"{SERVICE_NAME}.service"])
    elif SYSTEM == "Darwin":
        plist = Path.home() / "Library/LaunchAgents" / f"com.{SERVICE_NAME}.plist"
        plist.parent.mkdir(parents=True, exist_ok=True)
        plist.write_text(f'<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
                         f'<key>Label</key><string>com.{SERVICE_NAME}</string><key>ProgramArguments</key>'
                         f'<array><string>/bin/sh</string><string>{launcher}</string></array>'
                         f'<key>WorkingDirectory</key><string>{DEST}</string><key>RunAtLoad</key><true/>'
                         f'<key>KeepAlive</key><true/></dict></plist>', encoding="utf-8")
        run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)])
    else:
        run(["schtasks", "/Create", "/TN", SERVICE_NAME, "/TR", f'cmd /c "{launcher}"', "/SC", "ONLOGON", "/F"])
    say(m("svc_ok"))


# --------------------------------------------------------------------------
# 3) Herramientas externas SIN permisos de administrador
# --------------------------------------------------------------------------
def tool_dirs() -> list[Path]:
    c = TOOLS / "conda"
    return [TOOLS / "bin", c / "bin", c / "Library" / "bin", c / "Library" / "usr" / "bin", c / "Scripts", c]


def find_tool(name: str) -> str | None:
    for d in tool_dirs():
        for e in ((".exe", ".cmd", "") if IS_WIN else ("",)):
            if (d / (name + e)).is_file():
                return str(d / (name + e))
    return shutil.which(name)


def _platform_key() -> str:
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    return f"{ {'Linux': 'linux', 'Darwin': 'macos', 'Windows': 'windows'}[SYSTEM] }-{arch}"


def micromamba() -> str | None:
    """micromamba de versión FIJA con sha256 comprobado (tools.json). Solo se usa si hace falta un Python propio."""
    import hashlib
    exe = TOOLS / ("micromamba.exe" if IS_WIN else "micromamba")
    if exe.is_file():
        return str(exe)
    try:
        a = json.loads((SRC / "tools.json").read_text(encoding="utf-8"))["micromamba"]["assets"][_platform_key()]
        TOOLS.mkdir(parents=True, exist_ok=True)
        tmp = TOOLS / "micromamba.download"
        urllib.request.urlretrieve(a["url"], tmp)
        if hashlib.sha256(tmp.read_bytes()).hexdigest().lower() != a["sha256"].lower():
            tmp.unlink(missing_ok=True)
            say("   micromamba: sha256")
            return None
        os.replace(tmp, exe)
        exe.chmod(0o755)
        return str(exe)
    except Exception as e:
        say(f"   micromamba: {e}")
        return None


def conda_install(*pkgs: str) -> bool:
    mm = micromamba()
    if not mm:
        return False
    env = dict(os.environ, MAMBA_ROOT_PREFIX=str(TOOLS / "root"))
    prefix = TOOLS / "conda"
    cmd = [mm, "install" if (prefix / "conda-meta").is_dir() else "create", "-y", "-q", "-p", str(prefix),
           "-c", "conda-forge", *pkgs]
    return run(cmd, env=env).returncode == 0


def ensure_tools() -> None:
    """Solo informa. osmium (obligatorio) y tilemaker (opcional) se descargan en la configuración inicial, donde se
    pueden reintentar si falla la red (contrato KASAII: instalación ligera, sin descargas grandes)."""
    for t in ("osmium", "tilemaker"):
        say(f"   {t}: {find_tool(t) or '—'}")
    if not find_tool("osmium"):
        say(m("osmium_later"))
    if not find_tool("tilemaker"):
        say(m("tilemaker_warn"))


# --------------------------------------------------------------------------
# 4) Entorno virtual y dependencias
# --------------------------------------------------------------------------
def _venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")


def make_venv() -> None:
    global VENV_PY
    VENV_PY = _venv_python()
    if not VENV_PY.exists():
        base_py = os.environ.get("KASAII_PYTHON")                  # contrato: el Python que indica KASAII, no el del sistema
        if not (base_py and Path(base_py).is_file()):
            base_py = sys.executable
        r = run([base_py, "-m", "venv", str(VENV)], capture_output=True, text=True)
        if r.returncode != 0 or not VENV_PY.exists():
            say(m("venv_conda"))
            shutil.rmtree(VENV, ignore_errors=True)
            if not conda_install("python=3.12", "pip"):
                raise Fail(m("pip_fail", "python-venv"))
            py = find_tool("python") or str(TOOLS / "conda" / "bin" / "python")
            r = run([py, "-m", "venv", str(VENV)], capture_output=True, text=True)
            if r.returncode != 0 or not VENV_PY.exists():
                raise Fail(m("pip_fail", "venv: " + (r.stderr or "")[-200:]))
    run([str(VENV_PY), "-m", "pip", "install", "--upgrade", "pip", "-q", "--disable-pip-version-check"],
        capture_output=True)
    req = DEST / "requirements.txt"                       # obligatorios (aiohttp)
    r = run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(req)],
            capture_output=True, text=True)
    if r.returncode != 0:
        raise Fail(m("pip_fail", (r.stderr or "").strip()[-200:] or "aiohttp"))
    opt = DEST / "requirements-optional.txt"              # opcionales: UNO A UNO y SOLO ruedas ya compiladas
    for line in (opt.read_text(encoding="utf-8").split() if opt.is_file() else []):
        # sin ruedas (p. ej. pyvalhalla en Mac con Intel) pip intentaría compilar y fallaría: se omite y se avisa
        run([str(VENV_PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "--only-binary", ":all:", line],
            capture_output=True)


def pkg_ok(mod: str) -> bool:
    return run([str(VENV_PY), "-c", f"import {mod}"], capture_output=True).returncode == 0


# --------------------------------------------------------------------------
# 5) Configuración (mcp.json, mcp-maps.env, puertos)
# --------------------------------------------------------------------------
def write_env() -> None:
    f = DEST / "mcp-maps.env"
    if not f.exists():
        f.write_text("# MCP Maps settings (KEY=value). Read by the server and KASAII.\n"
                     "# To require a token set in mcp.json:  \"auth\": {\"type\": \"bearer\", \"token_env\": \"MCP_MAPS_TOKEN\"}\n"
                     "# and here:  MCP_MAPS_TOKEN=a-long-token\n", encoding="utf-8")


def prepare_config() -> tuple[int, int]:
    """Crea/actualiza mcp.json (conserva `enabled` y claves ajenas) y escoge un par de puertos libres."""
    code = ("import sys; sys.path.insert(0,'server'); import config; d=config.ensure_mcp_json(); "
            "config.upgrade_mcp_json(); d=config.ensure_mcp_json(); "
            "h=d.get('host','127.0.0.1'); p,w=int(d['port']),int(d['webui_port']); "
            "ok=config.port_free(p,h) and config.port_free(w,h); "
            "p,w=(p,w) if ok else config.find_free_pair(p,h); config.save_ports(p,w); print(p,w)")
    env = dict(os.environ, PYTHONUTF8="1")
    r = run([str(VENV_PY), "-c", code], cwd=str(DEST), capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise Fail(m("pip_fail", "mcp.json: " + (r.stderr or "")[-300:]))
    p, w = (int(x) for x in r.stdout.split()[-2:])
    return p, w


# --------------------------------------------------------------------------
def resolve_dest(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser().resolve()
    for var in ("KASAII_TARGET", "MCP_MAPS_HOME"):
        if os.environ.get(var):
            return Path(os.environ[var]).expanduser().resolve()
    ia = Path(os.environ.get("IA_DIR") or Path.home() / "IA")
    return (ia / "MCP" / NAME).resolve()


def main() -> int:
    global DEST, VENV, VENV_PY, TOOLS
    ap = argparse.ArgumentParser(description="MCP Maps installer (non-interactive)")
    ap.add_argument("--home", help="destination folder (default: $KASAII_TARGET or $IA_DIR/MCP/maps)")
    ap.add_argument("--no-service", action="store_true", help="accepted; does nothing (no service is ever created)")
    ap.add_argument("--service", action="store_true", help="optional: install a system service (to use without KASAII)")
    ap.add_argument("-y", "--yes", action="store_true", help="accepted; the installer never asks anything")
    ap.add_argument("--uninstall", action="store_true")
    a, _unknown = ap.parse_known_args()                      # tolera opciones desconocidas que añada KASAII

    DEST = resolve_dest(a.home)
    VENV, TOOLS = DEST / ".venv", DEST / ".tools"
    VENV_PY = _venv_python()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    say(f"{m('title')} · {SYSTEM} · Python {platform.python_version()}")
    if a.uninstall:
        remove_old_services()
        say(m("uninstalled", DEST))
        return 0
    if sys.version_info < (3, 9):
        raise Fail(m("py_old", platform.python_version()))

    say(m("dest", DEST))
    say(m("code"))
    copy_code()
    migrate_legacy_data()
    remove_old_services()
    say(m("venv"))
    make_venv()
    for mod, key in (("shapely", "w_shapely"), ("serial", "w_serial"), ("valhalla", "w_valhalla")):
        if not pkg_ok(mod):
            say(m("opt_missing", mod, m(key)))
    say(m("tools"))
    ensure_tools()
    say(m("config"))
    write_env()
    port, wport = prepare_config()
    say(m("ports", port, wport))
    if a.service:
        install_service()
    else:
        say(m("svc_none"))
    say(m("done"))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Fail as e:
        say(m("fail", e))                      # último mensaje: el motivo
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:                     # imprevisto: también con motivo claro
        say(m("fail", f"{type(e).__name__}: {e}"))
        sys.exit(1)

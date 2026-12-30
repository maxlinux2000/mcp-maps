# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""Idiomas del servidor (es, en, fr, it) según el contrato KASAII.

El idioma llega de tres maneras (de menos a más prioritaria en cada llamada):
  1. variable de entorno KASAII_LANG (al arrancar el servidor o el instalador);
  2. cabecera `Accept-Language`;
  3. cabecera `X-Kasaii-Lang` (o el parámetro ?lang= de la interfaz web).
Si el idioma no es uno de los cuatro, se usa inglés. Los textos que lee el MODELO (descripciones de tools,
instrucciones) siguen en inglés; aquí van los que acaban delante del usuario: errores y avisos.
"""
from __future__ import annotations

import contextvars
import json
import os
from pathlib import Path
from typing import Any

SUPPORTED = ("es", "en", "fr", "it", "de")
_current: contextvars.ContextVar[str | None] = contextvars.ContextVar("kasaii_lang", default=None)


def norm(value: str | None) -> str | None:
    """'es-ES' / 'fr_FR' / 'IT' → 'es' / 'fr' / 'it'; None si no es uno de los cinco."""
    if not value:
        return None
    v = value.strip().lower().replace("_", "-").split(",")[0].split(";")[0].split("-")[0]
    return v if v in SUPPORTED else None


def default_lang() -> str:
    return norm(os.environ.get("KASAII_LANG")) or "en"


def pick(headers: Any = None, query: Any = None) -> str:
    """Idioma de una petición: ?lang= > X-Kasaii-Lang > Accept-Language > KASAII_LANG > inglés."""
    cands = []
    if query is not None:
        cands.append(query.get("lang"))
    if headers is not None:
        cands.append(headers.get("X-Kasaii-Lang"))
        for part in (headers.get("Accept-Language") or "").split(","):
            cands.append(part)
    for c in cands:
        n = norm(c)
        if n:
            return n
    return default_lang()


def set_lang(lang: str | None) -> None:
    _current.set(norm(lang))


def lang() -> str:
    return _current.get() or default_lang()


# Textos de partida en español (clave interna → frase). Las traducciones están en i18n/{en,fr,it}.json, con la frase
# española como clave; `python3 scripts/check_i18n.py` comprueba que no falte ni sobre ninguna.
ES: dict[str, str] = {'rt_unavailable': 'Las rutas sin conexión no están disponibles en este equipo (Mac con Intel o macOS anterior al '
                   '14).',
 'vcredist': 'tilemaker necesita el «Visual C++ Redistributable» de Microsoft, que no está instalado en este '
             'Windows. Instálalo desde https://aka.ms/vs/17/release/vc_redist.x64.exe y vuelve a pulsar «Instalar».',
 'empty_point': "Punto vacío: indica coordenadas, un id, un nombre o 'gps'.",
 'gps_nofix': 'No hay posición GPS válida ahora mismo (¿receptor conectado y con cielo abierto?). Usa gps_status '
              'para ver el estado.',
 'gps_label': 'posición GPS actual',
 'place_not_found': "No se encontró '{q}' en los mapas locales. Prueba con otro nombre o con coordenadas.",
 'no_graph': 'No se puede calcular la ruta: alguno de los puntos está fuera del mapa instalado, o no hay grafo de '
             'rutas que cubra ambos. El grafo se crea en la configuración del servidor de mapas («Crear grafo de '
             'rutas»).',
 'too_far': 'Origen o destino demasiado lejos de una vía transitable para este modo ({mode}). Prueba con un punto '
            'más cercano a una carretera.',
 'no_path_adjust': 'No existe ruta evitando esas vías o pasando por esos puntos con este modo de transporte.',
 'no_path': 'No existe ruta entre esos puntos con este modo de transporte (¿islas o zonas sin conexión?).',
 'note_offline': 'Ruta calculada sin conexión con datos de OpenStreetMap; no incluye tráfico en tiempo real.',
 'note_avoid': 'Evita solo el tramo de vía pulsado, no toda la calle.',
 'note_trails': 'Se ha pedido preferir caminos y senderos; el firme (tierra/asfalto) de cada tramo no se informa.',
 'note_trails_car': '«Preferir caminos» solo funciona a pie o en bici; la ruta en coche es la normal.',
 'rt_build_admins': 'Rutas: límites administrativos…',
 'rt_build_graph': 'Rutas: construyendo el grafo (puede tardar mucho en países grandes)…',
 'gps_disabled': 'GPS desactivado (gps_enabled=false en mcp.json)',
 'gps_nolib': 'falta pyserial (pip install pyserial pynmea2)',
 'gps_nodevice': 'no se detecta ningún receptor GPS USB',
 'gps_probing': 'probando {port}…',
 'gps_noreceiver': 'sin receptor GPS (todos los puertos probados)',
 'gps_perm': "permiso denegado en {port}: en Linux añade tu usuario al grupo 'dialout' (sudo usermod -aG dialout "
             '$USER) y vuelve a iniciar sesión',
 'gps_busy': '{port} está en uso por otro programa (¿gpsd, ModemManager u otra aplicación?)',
 'gps_lost': 'se perdió {port}: {err}',
 'gps_nofix_tool': 'Sin posición GPS válida (¿receptor conectado y con vista al cielo?).',
 'place_id_nf': "No se encontró el lugar '{id}'",
 'need_region': "Falta 'region' (id o ruta Geofabrik, p. ej. 'spain')",
 'need_origin_dest': "Faltan 'origin' y 'destination' (coordenadas, id, nombre o 'gps')",
 'no_route_to_edit': 'No hay ninguna ruta dibujada que modificar',
 'geofabrik_offline': 'Sin conexión con Geofabrik: {err}',
 'region_nf': "Región '{region}' no encontrada en el índice de Geofabrik o sin PBF.",
 'dl_running': 'Ya hay una descarga en curso para esta región',
 'tilemaker_missing': 'tilemaker no está instalado: el mapa funcionará (búsqueda, rutas) pero sin fondo dibujado.',
 'osmium_missing': 'Falta «osmium» (osmium-tool): sin él no se puede indexar el mapa.',
 'hash_bad': 'La descarga no coincide con el hash esperado (sha256): se descarta.',
 'zip_bad': 'El archivo descargado no contiene el programa esperado.',
 'md5_bad': 'MD5 incorrecto: el archivo descargado está corrupto, vuelve a intentarlo.',
 'mcp_title': 'Mapas',
 'mcp_description': 'Mapas sin conexión (OpenStreetMap): búsqueda, rutas A→B, GPS USB y visor junto al chat'}

_TR: dict[str, dict[str, str]] = {}


def _load() -> dict[str, dict[str, str]]:
    if not _TR:
        base = Path(__file__).resolve().parent.parent / "i18n"
        for l in SUPPORTED:
            if l == "es":
                continue
            try:
                _TR[l] = json.loads((base / f"{l}.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                _TR[l] = {}
    return _TR


def tr(es: str, lang_: str | None = None) -> str:
    """Traduce una frase española. Falta la traducción → inglés → español (nunca una clave vacía)."""
    l = lang_ or lang()
    if l == "es":
        return es
    tab = _load()
    return tab.get(l, {}).get(es) or tab.get("en", {}).get(es) or es


def t(key: str, lang_: str | None = None, **kw: Any) -> str:
    text = tr(ES.get(key, key), lang_)
    return text.format(**kw) if kw else text


def num(x: float, decimals: int = 0, lang_: str | None = None) -> str:
    """Número con los decimales del idioma: coma en es, fr, it, de; punto en en."""
    out = f"{x:.{decimals}f}"
    return out.replace(".", ",") if (lang_ or lang()) in ("es", "fr", "it", "de") else out


def table(key: str) -> dict[str, str]:
    """Tabla por idioma (para mcp.json: display_name / description)."""
    return {l: tr(ES[key], l) for l in SUPPORTED}


def info_for_json() -> dict[str, dict[str, str]]:
    return {"display_name": table("mcp_title"), "description": table("mcp_description")}

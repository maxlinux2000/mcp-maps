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
import os
from typing import Any

SUPPORTED = ("es", "en", "fr", "it")
_current: contextvars.ContextVar[str | None] = contextvars.ContextVar("kasaii_lang", default=None)


def norm(value: str | None) -> str | None:
    """'es-ES' / 'fr_FR' / 'IT' → 'es' / 'fr' / 'it'; None si no es uno de los cuatro."""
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


M: dict[str, dict[str, str]] = {
    # ---- rutas -----------------------------------------------------------------------------
    "rt_unavailable": {
        "es": "Las rutas sin conexión no están disponibles en este equipo (Mac con Intel o macOS anterior al 14).",
        "en": "Offline routing is not available on this computer (Intel Mac or macOS older than 14).",
        "fr": "Les itinéraires hors ligne ne sont pas disponibles sur cet ordinateur (Mac Intel ou macOS antérieur à 14).",
        "it": "I percorsi offline non sono disponibili su questo computer (Mac Intel o macOS precedente al 14).",
    },
    "vcredist": {
        "es": "tilemaker necesita el «Visual C++ Redistributable» de Microsoft, que no está instalado en este Windows. Instálalo desde https://aka.ms/vs/17/release/vc_redist.x64.exe y vuelve a pulsar «Instalar».",
        "en": "tilemaker needs Microsoft's “Visual C++ Redistributable”, which is not installed on this Windows. Install it from https://aka.ms/vs/17/release/vc_redist.x64.exe and press “Install” again.",
        "fr": "tilemaker nécessite le « Visual C++ Redistributable » de Microsoft, absent de ce Windows. Installez-le depuis https://aka.ms/vs/17/release/vc_redist.x64.exe puis cliquez de nouveau sur « Installer ».",
        "it": "tilemaker richiede il «Visual C++ Redistributable» di Microsoft, non installato su questo Windows. Installalo da https://aka.ms/vs/17/release/vc_redist.x64.exe e premi di nuovo «Installa».",
    },
    "empty_point": {
        "es": "Punto vacío: indica coordenadas, un id, un nombre o 'gps'.",
        "en": "Empty point: give coordinates, an id, a name or 'gps'.",
        "fr": "Point vide : indiquez des coordonnées, un identifiant, un nom ou 'gps'.",
        "it": "Punto vuoto: indica coordinate, un id, un nome o 'gps'.",
    },
    "gps_nofix": {
        "es": "No hay posición GPS válida ahora mismo (¿receptor conectado y con cielo abierto?). Usa gps_status para ver el estado.",
        "en": "There is no valid GPS fix right now (is the receiver plugged in, with a clear sky?). Use gps_status to see its state.",
        "fr": "Aucune position GPS valide pour le moment (récepteur branché, ciel dégagé ?). Utilisez gps_status pour voir l'état.",
        "it": "Nessuna posizione GPS valida al momento (ricevitore collegato e cielo aperto?). Usa gps_status per vedere lo stato.",
    },
    "gps_label": {
        "es": "posición GPS actual", "en": "current GPS position",
        "fr": "position GPS actuelle", "it": "posizione GPS attuale",
    },
    "place_not_found": {
        "es": "No se encontró '{q}' en los mapas locales. Prueba con otro nombre o con coordenadas.",
        "en": "'{q}' was not found in the local maps. Try another name or coordinates.",
        "fr": "'{q}' est introuvable dans les cartes locales. Essayez un autre nom ou des coordonnées.",
        "it": "'{q}' non è stato trovato nelle mappe locali. Prova un altro nome o le coordinate.",
    },
    "no_graph": {
        "es": "No se puede calcular la ruta: alguno de los puntos está fuera del mapa instalado, o no hay grafo de rutas que cubra ambos. "
              "El grafo se crea en la configuración del servidor de mapas («Crear grafo de rutas»).",
        "en": "The route cannot be calculated: one of the points is outside the installed map, or no routing graph covers both. "
              "The graph is created in the map server's setup page (“Create routing graph”).",
        "fr": "L'itinéraire ne peut pas être calculé : un des points est hors de la carte installée, ou aucun graphe de routage ne couvre les deux. "
              "Le graphe se crée dans la configuration du serveur de cartes (« Créer le graphe d'itinéraires »).",
        "it": "Impossibile calcolare il percorso: uno dei punti è fuori dalla mappa installata, o nessun grafo di routing copre entrambi. "
              "Il grafo si crea nella configurazione del server di mappe («Crea grafo dei percorsi»).",
    },
    "too_far": {
        "es": "Origen o destino demasiado lejos de una vía transitable para este modo ({mode}). Prueba con un punto más cercano a una carretera.",
        "en": "Origin or destination is too far from a usable road for this mode ({mode}). Try a point closer to a road.",
        "fr": "L'origine ou la destination est trop loin d'une voie praticable pour ce mode ({mode}). Essayez un point plus proche d'une route.",
        "it": "Origine o destinazione troppo lontane da una strada percorribile per questa modalità ({mode}). Prova un punto più vicino a una strada.",
    },
    "no_path_adjust": {
        "es": "No existe ruta evitando esas vías o pasando por esos puntos con este modo de transporte.",
        "en": "No route exists avoiding those roads or going through those points with this travel mode.",
        "fr": "Aucun itinéraire n'existe en évitant ces voies ou en passant par ces points avec ce mode de transport.",
        "it": "Non esiste un percorso che eviti quelle strade o passi per quei punti con questa modalità.",
    },
    "no_path": {
        "es": "No existe ruta entre esos puntos con este modo de transporte (¿islas o zonas sin conexión?).",
        "en": "There is no route between those points with this travel mode (islands or disconnected areas?).",
        "fr": "Aucun itinéraire entre ces points avec ce mode de transport (îles ou zones non reliées ?).",
        "it": "Non esiste un percorso tra quei punti con questa modalità (isole o zone non collegate?).",
    },
    "note_offline": {
        "es": "Ruta calculada sin conexión con datos de OpenStreetMap; no incluye tráfico en tiempo real.",
        "en": "Route calculated offline from OpenStreetMap data; it does not include live traffic.",
        "fr": "Itinéraire calculé hors ligne avec les données OpenStreetMap ; sans trafic en temps réel.",
        "it": "Percorso calcolato offline con dati OpenStreetMap; senza traffico in tempo reale.",
    },
    "note_avoid": {
        "es": "Evita solo el tramo de vía pulsado, no toda la calle.",
        "en": "It avoids only the clicked stretch of road, not the whole street.",
        "fr": "Évite seulement le tronçon cliqué, pas toute la rue.",
        "it": "Evita solo il tratto cliccato, non tutta la strada.",
    },
    "note_trails": {
        "es": "Se ha pedido preferir caminos y senderos; el firme (tierra/asfalto) de cada tramo no se informa.",
        "en": "Paths and trails were preferred; the surface (dirt/asphalt) of each stretch is not reported.",
        "fr": "Les chemins et sentiers ont été privilégiés ; le revêtement (terre/asphalte) de chaque tronçon n'est pas indiqué.",
        "it": "Sono stati preferiti sentieri e sterrati; il fondo (terra/asfalto) di ogni tratto non è indicato.",
    },
    "note_trails_car": {
        "es": "«Preferir caminos» solo funciona a pie o en bici; la ruta en coche es la normal.",
        "en": "“Prefer trails” only works on foot or by bike; the car route is the normal one.",
        "fr": "« Privilégier les chemins » ne fonctionne qu'à pied ou à vélo ; l'itinéraire en voiture est le normal.",
        "it": "«Preferisci sentieri» funziona solo a piedi o in bici; il percorso in auto è quello normale.",
    },
    "rt_build_admins": {
        "es": "Rutas: límites administrativos…", "en": "Routing: administrative boundaries…",
        "fr": "Itinéraires : limites administratives…", "it": "Percorsi: confini amministrativi…",
    },
    "rt_build_graph": {
        "es": "Rutas: construyendo el grafo (puede tardar mucho en países grandes)…",
        "en": "Routing: building the graph (can take a long time for large countries)…",
        "fr": "Itinéraires : construction du graphe (peut être long pour les grands pays)…",
        "it": "Percorsi: costruzione del grafo (può richiedere molto per i paesi grandi)…",
    },
    # ---- GPS -------------------------------------------------------------------------------
    "gps_disabled": {
        "es": "GPS desactivado (gps_enabled=false en mcp.json)", "en": "GPS disabled (gps_enabled=false in mcp.json)",
        "fr": "GPS désactivé (gps_enabled=false dans mcp.json)", "it": "GPS disattivato (gps_enabled=false in mcp.json)",
    },
    "gps_nolib": {
        "es": "falta pyserial (pip install pyserial pynmea2)", "en": "pyserial is missing (pip install pyserial pynmea2)",
        "fr": "pyserial est absent (pip install pyserial pynmea2)", "it": "manca pyserial (pip install pyserial pynmea2)",
    },
    "gps_nodevice": {
        "es": "no se detecta ningún receptor GPS USB", "en": "no USB GPS receiver detected",
        "fr": "aucun récepteur GPS USB détecté", "it": "nessun ricevitore GPS USB rilevato",
    },
    "gps_probing": {
        "es": "probando {port}…", "en": "probing {port}…", "fr": "test de {port}…", "it": "verifica di {port}…",
    },
    "gps_noreceiver": {
        "es": "sin receptor GPS (todos los puertos probados)", "en": "no GPS receiver (all ports tried)",
        "fr": "aucun récepteur GPS (tous les ports testés)", "it": "nessun ricevitore GPS (tutte le porte provate)",
    },
    "gps_perm": {
        "es": "permiso denegado en {port}: en Linux añade tu usuario al grupo 'dialout' (sudo usermod -aG dialout $USER) y vuelve a iniciar sesión",
        "en": "permission denied on {port}: on Linux add your user to the 'dialout' group (sudo usermod -aG dialout $USER) and log in again",
        "fr": "permission refusée sur {port} : sous Linux, ajoutez votre utilisateur au groupe 'dialout' (sudo usermod -aG dialout $USER) puis reconnectez-vous",
        "it": "permesso negato su {port}: su Linux aggiungi il tuo utente al gruppo 'dialout' (sudo usermod -aG dialout $USER) e riaccedi",
    },
    "gps_busy": {
        "es": "{port} está en uso por otro programa (¿gpsd, ModemManager u otra aplicación?)",
        "en": "{port} is in use by another program (gpsd, ModemManager or another application?)",
        "fr": "{port} est utilisé par un autre programme (gpsd, ModemManager ou une autre application ?)",
        "it": "{port} è in uso da un altro programma (gpsd, ModemManager o altra applicazione?)",
    },
    "gps_lost": {
        "es": "se perdió {port}: {err}", "en": "lost {port}: {err}", "fr": "{port} perdu : {err}", "it": "persa {port}: {err}",
    },
    "gps_nofix_tool": {
        "es": "Sin posición GPS válida (¿receptor conectado y con vista al cielo?).",
        "en": "No valid GPS position (is the receiver plugged in, with a view of the sky?).",
        "fr": "Pas de position GPS valide (récepteur branché, avec vue sur le ciel ?).",
        "it": "Nessuna posizione GPS valida (ricevitore collegato, con vista sul cielo?).",
    },
    # ---- API / herramientas ------------------------------------------------------------------
    "place_id_nf": {
        "es": "No se encontró el lugar '{id}'", "en": "Place '{id}' was not found",
        "fr": "Lieu '{id}' introuvable", "it": "Luogo '{id}' non trovato",
    },
    "need_region": {
        "es": "Falta 'region' (id o ruta Geofabrik, p. ej. 'spain')", "en": "Missing 'region' (Geofabrik id or path, e.g. 'spain')",
        "fr": "'region' manquant (identifiant ou chemin Geofabrik, p. ex. 'spain')", "it": "Manca 'region' (id o percorso Geofabrik, es. 'spain')",
    },
    "need_origin_dest": {
        "es": "Faltan 'origin' y 'destination' (coordenadas, id, nombre o 'gps')",
        "en": "'origin' and 'destination' are required (coordinates, id, name or 'gps')",
        "fr": "'origin' et 'destination' sont requis (coordonnées, identifiant, nom ou 'gps')",
        "it": "Servono 'origin' e 'destination' (coordinate, id, nome o 'gps')",
    },
    "no_route_to_edit": {
        "es": "No hay ninguna ruta dibujada que modificar", "en": "There is no drawn route to modify",
        "fr": "Aucun itinéraire affiché à modifier", "it": "Nessun percorso disegnato da modificare",
    },
    "geofabrik_offline": {
        "es": "Sin conexión con Geofabrik: {err}", "en": "Cannot reach Geofabrik: {err}",
        "fr": "Impossible de joindre Geofabrik : {err}", "it": "Impossibile raggiungere Geofabrik: {err}",
    },
    "region_nf": {
        "es": "Región '{region}' no encontrada en el índice de Geofabrik o sin PBF.",
        "en": "Region '{region}' was not found in the Geofabrik index or has no PBF.",
        "fr": "Région '{region}' introuvable dans l'index Geofabrik ou sans PBF.",
        "it": "Regione '{region}' non trovata nell'indice Geofabrik o senza PBF.",
    },
    "dl_running": {
        "es": "Ya hay una descarga en curso para esta región", "en": "A download is already running for this region",
        "fr": "Un téléchargement est déjà en cours pour cette région", "it": "C'è già un download in corso per questa regione",
    },
    "tilemaker_missing": {
        "es": "tilemaker no está instalado: el mapa funcionará (búsqueda, rutas) pero sin fondo dibujado.",
        "en": "tilemaker is not installed: the map will work (search, routes) but without a drawn background.",
        "fr": "tilemaker n'est pas installé : la carte fonctionnera (recherche, itinéraires) mais sans fond dessiné.",
        "it": "tilemaker non è installato: la mappa funzionerà (ricerca, percorsi) ma senza sfondo disegnato.",
    },
    "osmium_missing": {
        "es": "Falta «osmium» (osmium-tool): sin él no se puede indexar el mapa.",
        "en": "“osmium” (osmium-tool) is missing: the map cannot be indexed without it.",
        "fr": "« osmium » (osmium-tool) est absent : la carte ne peut pas être indexée sans lui.",
        "it": "Manca «osmium» (osmium-tool): senza di esso la mappa non può essere indicizzata.",
    },
    "hash_bad": {
        "es": "La descarga no coincide con el hash esperado (sha256): se descarta.",
        "en": "The download does not match the expected hash (sha256): discarded.",
        "fr": "Le téléchargement ne correspond pas au hash attendu (sha256) : écarté.",
        "it": "Il download non corrisponde all'hash atteso (sha256): scartato.",
    },
    "zip_bad": {
        "es": "El archivo descargado no contiene el programa esperado.", "en": "The downloaded archive does not contain the expected program.",
        "fr": "L'archive téléchargée ne contient pas le programme attendu.", "it": "L'archivio scaricato non contiene il programma atteso.",
    },
    "md5_bad": {
        "es": "MD5 incorrecto: el archivo descargado está corrupto, vuelve a intentarlo.",
        "en": "Wrong MD5: the downloaded file is corrupt, please try again.",
        "fr": "MD5 incorrect : le fichier téléchargé est corrompu, réessayez.",
        "it": "MD5 errato: il file scaricato è corrotto, riprova.",
    },
}


def t(key: str, lang_: str | None = None, **kw: Any) -> str:
    row = M.get(key)
    if not row:
        return key
    text = row.get(lang_ or lang()) or row["en"]
    return text.format(**kw) if kw else text


def table(key: str) -> dict[str, str]:
    """Tabla por idioma (para mcp.json: display_name / description)."""
    return dict(M[key])


def info_for_json() -> dict[str, dict[str, str]]:
    return {"display_name": TITLES, "description": DESCRIPTIONS}


TITLES = {"es": "Mapas", "en": "Maps", "fr": "Cartes", "it": "Mappe"}
DESCRIPTIONS = {
    "es": "Mapas sin conexión (OpenStreetMap): búsqueda, rutas A→B, GPS USB y visor junto al chat",
    "en": "Offline maps (OpenStreetMap): search, A→B routes, USB GPS and a viewer next to the chat",
    "fr": "Cartes hors ligne (OpenStreetMap) : recherche, itinéraires A→B, GPS USB et visionneuse à côté du chat",
    "it": "Mappe offline (OpenStreetMap): ricerca, percorsi A→B, GPS USB e visualizzatore accanto alla chat",
}

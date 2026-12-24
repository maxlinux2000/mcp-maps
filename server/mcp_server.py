#!/usr/bin/env python3
# MCP Maps — Copyright (C) 2026 maxlinux2000
# SPDX-License-Identifier: GPL-3.0-or-later
"""
MCP Maps Server - HTTP (JSON-RPC sobre POST /mcp) en el puerto "port" de mcp.json
+ WebUI/API REST en "webui_port", ambos en el MISMO proceso y el mismo event loop.
Las tools "de visor" (show_on_map, set_map_view…) actualizan el visor en vivo vía SSE.
"""
from __future__ import annotations

import asyncio
import contextvars
import hmac
import http.client
import json
import logging
import os
import signal
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from aiohttp import web
from aiohttp.web import Request, Response

import config
import gps
import i18n
import map_manager
import osm_engine
import layers
import routing
import security
import viewer_state
import webui_server
from config import (load_config, ensure_dirs, find_free_pair, port_free, save_ports, ensure_mcp_json)

logger = logging.getLogger("mcp_maps")
INSTRUCTIONS = """\
MAPS SERVER (local, offline OpenStreetMap data). READ BEFORE USING.

WHAT THE DATA CONTAINS
- Named places (cities, towns, villages, neighbourhoods), points of interest (shops, pharmacies, schools...)
  and STREET NAMES. For each result: name, category (place|poi|street), type, lat, lon, municipality,
  province, region and postcode.
- Province/municipality/region come from administrative boundaries. The postcode comes from OpenStreetMap
  tags, postal areas or the nearest addresses; check "postcode_source" (it can be approximate).
- Any value the data does not have is the literal string "not available". Report it as "not available".
- HOUSE NUMBERS ARE NOT AVAILABLE: street results give the street, never the number ("housenumber":
  "not available"). Exact positions of house numbers are NOT provided by this server.
  Routes are only available with the route tool and only if the routing graph is installed.

HOW TO SEARCH
- search_places(query, kind?, limit?): query = "name" | "name, locality" | "name locality".
  Examples: "Hiper Tielmes", "farmacia, Tielmes", "Calle Real, Tielmes", "casas bajas, valencia".
  kind: any (default) | place | poi | street.
- search_address(street, locality, number?): use it for postal-style requests such as
  "Calle Real numero 1 del pueblo de Tielmes" -> street="Calle Real", locality="Tielmes", number="1".
- get_place_details(id): full details of a result id returned by a search.
- "CENTRE / SHOW / FIND X ON THE MAP" (a town, street, shop...): ONE call, show_on_map(query="X"), e.g.
  show_on_map(query="Requena") or show_on_map(query="Requena, Valencia", zoom=13). NEVER download_map for this:
  the installed maps (list_installed_maps) are already searchable; download_map is only when the user asks to
  download a new region. Do not write facts about the place that no tool returned.
- show_on_map(query | place_ids | lat+lon): puts markers on the map panel and centres it.
  THE USER HAS A LIVE MAP PANEL NEXT TO THE CHAT. These tools draw on it directly: when show_on_map, set_map_view
  or route return without "error", the user ALREADY SEES the map. Just say "Ya lo tienes en el mapa" (in the user's
  language). NEVER say you cannot display maps and NEVER send Google Maps / OpenStreetMap links instead.
  Simplest correct call for "show me X on the map": show_on_map(query="X"). place_ids are ONLY the "id" values
  returned by search_places (never names, postcodes or coordinates). If you already know lat/lon:
  show_on_map(lat=..., lon=..., name="X"). If a call returns "error", read its "error" text and follow the
  suggested next step; do not repeat the same call with the same arguments.
- route(origin, destination, mode?): offline route A -> B (mode: auto | pedestrian | bicycle). The user also has
  a mode selector and a "prefer trails" switch in the map panel: if you omit mode / prefer_trails, THEIR choice is
  used, so omit them unless the user asked for something specific. Each point can be
  "lat,lon", a place id, a name ("Hiper Tielmes", "Calle Real, Tielmes") or "gps" (current GPS position).
  Returns distance, duration and turn-by-turn steps, and draws the route on the map viewer. Only report the
  distance/time/steps returned; the route is computed on OpenStreetMap data without live traffic. If the result
  has "error", tell the user plainly. If a point is "ambiguous", say which place you used.
- ROADS vs DIRT TRACKS. The data covers paved roads AND named tracks/paths (OpenStreetMap highway=track|path|
  footway|cycleway|bridleway). Every street result has "road_kind" ("road (paved…)", "TRACK / dirt or gravel
  road", "PATH / trail"…). The actual surface (asphalt/dirt) is NOT stored: "track" usually means dirt/gravel,
  but say "usually". There is NO tool that lists unnamed paths in an area. For "find dirt paths / trails / caminos
  de tierra": search_places(query="camino", kind="street") or with a name/locality ("camino, Llíria") and look at
  road_kind; to walk or cycle on trails use route(mode="pedestrian"|"bicycle", prefer_trails=true).
  If the user asks for something these tools cannot do (list all paths of an area, say if a path is muddy), say
  so plainly in one sentence and offer what you can do. Do NOT answer with a question about unrelated route ends.
- gps_status(): is a USB GPS/GNSS receiver connected, does it have a fix, how many satellites per system
  (GPS, GLONASS, Galileo, BeiDou). gps_position(): the user's current position with municipality/province.
  Never invent a position: if there is no fix, say so.
- COORDINATES IN THE USER'S MESSAGE WIN. If the message contains lat/lon (e.g. "he clicado en el punto lat X lon Y"),
  use exactly those: describe_point(lat, lon) to say what is there, show_on_map(lat=..., lon=..., name=...) to
  show it, route(destination="lat,lon") for a route.
- Distances in results come with "distance_text" ("559 m", "1.2 km"): copy it as is, never convert or recompute.
- The user can click on the map and copy the coordinates, then paste them in the chat. Every show_on_map / route replaces what was drawn before; reset_map() clears the viewer.
- WEATHER WARNINGS: "¿hay avisos / alerta de lluvia, nieve, viento, calor, temporal en X?" → warnings_at(query="X")
  (or lat+lon). The data comes from the weather server (mcp-meteo) through the map layer; the map draws the same
  warnings by itself. Say "no hay avisos" ONLY when status is "ok"; for "no_data", "stale", "outside_coverage" or
  "unknown_coverage" follow the "message" (you cannot confirm). Name the source and the check time. Never guess a
  warning from the season or the place.
- Other tools: list_installed_maps, list_geofabrik_regions, download_map, get_download_status,
  set_map_view, add_map_markers, clear_map_markers, get_map_state.

RULES
- Use ONLY what the tools return. Never invent places, coordinates, provinces, postcodes, ids or
  identification numbers, and never infer a province from the village name.
- If "count" is 0 or a value is "not available", say so plainly. Read "notes" in the results.
- The data covers only the installed maps (see list_installed_maps).
- Answer in the user's language.
"""

SUPPORTED_PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]


# --------------------------------------------------------------------------
# Tools
# --------------------------------------------------------------------------
def tool_search_places(query: str, limit: int = 10, kind: str = "any") -> dict:
    res = osm_engine.search(query, limit=limit, kind=kind)
    if res.get("results"):
        res["next_step"] = ("To show/centre one of these on the map call show_on_map(place_ids=[id]) (or "
                            "show_on_map(query=...)). region_map is the already installed map: do NOT download anything.")
    return res


def tool_search_address(street: str, locality: str = "", number: str = "") -> dict:
    q = f"{street}, {locality}" if locality else street
    res = osm_engine.search(q, limit=10, kind="street")
    if number:
        res["requested_number"] = str(number)
        res.setdefault("notes", []).append(
            f"House number '{number}' was requested but house numbers are NOT available in this server: "
            "results give the street only (housenumber = 'not available'). "
            "Exact positions and routes must be obtained with another tool.")
    return res


def tool_get_place_details(osm_id: str) -> dict:
    return osm_engine.get_place_details(osm_id) or {"error": i18n.t("place_id_nf", id=osm_id)}


def tool_list_installed_maps() -> dict:
    maps = map_manager.list_maps()
    active = map_manager.get_active_map()
    return {"count": len(maps), "active": active["id"] if active else None, "maps": [
        {"id": m.get("id"), "name": m.get("name"), "region": m.get("region"),
         "size_mb": round(m["size_bytes"] / 1e6, 1) if m.get("size_bytes") else None,
         "places": m.get("places"), "has_tiles": m.get("has_tiles"),
         "center": m.get("center"), "exists": m.get("exists")} for m in maps]}


def tool_list_geofabrik_regions(parent: str | None = None) -> dict:
    try:
        return {"parent": parent, "items": map_manager.geofabrik_tree(parent or None)}
    except RuntimeError as e:
        return {"error": str(e)}


def tool_download_map(region: str, province: str = "", city: str = "", force: bool = False) -> dict:
    key = (region or "").strip().lower().strip("/").split("/")[-1]
    have = [m for m in map_manager.list_maps() if m.get("exists") and key in
            ((m.get("id") or "").lower(), (m.get("name") or "").lower())]
    if have and not force:
        return {"ok": False, "already_installed": True, "id": have[0].get("id"),
                "error": f"The map '{have[0].get('id')}' is ALREADY INSTALLED: nothing to download. To show or centre a "
                         "place use show_on_map(query='place name') or set_map_view(lat, lon, zoom). Downloading is only "
                         "for adding a region that list_installed_maps does not show (or force=true to refresh it)."}
    res = map_manager.download_map(region, province, city)
    if res.get("ok"):
        config.mark_setup_done()     # el usuario ya eligió mapa por el chat: no hace falta la página de configuración
    return res


def tool_get_download_status(id: str | None = None) -> dict:
    return map_manager.get_download_status(id)


def tool_show_on_map(query: str | None = None, place_ids: list[str] | None = None,
                     limit: int = 5, zoom: float | None = None,
                     lat: float | None = None, lon: float | None = None, name: str | None = None) -> dict:
    """Muestra en el visor. Tolerante con los errores típicos de los modelos pequeños:
    ids que en realidad son nombres/códigos postales, ids inválidos junto a un query válido, o solo coordenadas."""
    if lat is not None and lon is not None and not place_ids:      # coordenadas explícitas: mandan sobre la búsqueda
        viewer_state.reset(markers=False, route=True)
        viewer_state.set_markers([{"id": "pt", "name": name or query or "Point", "type": "point",
                                   "lat": float(lat), "lon": float(lon), "description": ""}], True, True)
        viewer_state.set_view(float(lat), float(lon), zoom if zoom is not None else 15)
        return {"shown": 1, "message": "Shown in the map panel next to the chat. The user can see it now.",
                "places": [{"name": name or query or "Point", "lat": float(lat), "lon": float(lon)}]}
    places: list[dict] = []
    tried: list[str] = []
    bad_ids: list[str] = []
    for pid in (place_ids or []):
        p = osm_engine.get_place_details(str(pid)) if pid else None
        if p:
            places.append(p)
        else:
            bad_ids.append(str(pid))
    if not places and bad_ids and not query:                 # «ids» que eran texto: se usan como búsqueda
        query = ", ".join(b for b in bad_ids if not b.isdigit()) or None
    if not places and query:
        tried.append(f"search '{query}'")
        places = osm_engine.search(query, limit=int(limit or 5))["results"]
    if not places and lat is not None and lon is not None:    # coordenadas conocidas: no hace falta buscar
        viewer_state.reset(markers=False, route=True)
        viewer_state.set_markers([{"id": "pt", "name": name or query or "Point", "type": "point",
                                   "lat": float(lat), "lon": float(lon), "description": ""}], True, True)
        viewer_state.set_view(float(lat), float(lon), zoom if zoom is not None else 14)
        return {"shown": 1, "message": "Shown in the map panel next to the chat. The user can see it now.",
                "places": [{"name": name or query or "Point", "lat": float(lat), "lon": float(lon)}]}
    if not places:
        hint = ("place_ids must be the 'id' values returned by search_places (like 'es:node:123'), never names or "
                "postcodes. " if bad_ids else "")
        return {"shown": 0, "error": "Nothing found to show on the map. " + hint +
                "Next step: call search_places(query) to find the place, or call show_on_map(lat=..., lon=..., name=...) "
                "with known coordinates, or set_map_view(lat, lon, zoom).",
                "tried": tried, "invalid_ids": bad_ids}
    def desc(p):
        bits = [p.get("municipality"), p.get("province")]
        pc = p.get("postcode")
        return ", ".join(b for b in bits if b and b != "not available") + \
            (f" · CP {pc}" if pc and pc != "not available" else "")
    viewer_state.reset(markers=False, route=True)       # una búsqueda nueva no arrastra la anterior
    viewer_state.set_markers([{"id": p["id"], "name": p["name"], "type": p["type"],
                               "lat": p["lat"], "lon": p["lon"], "description": desc(p)}
                              for p in places], True, True)
    if zoom is not None and len(places) == 1:
        viewer_state.set_view(places[0]["lat"], places[0]["lon"], zoom)
    return {"shown": len(places), "message": "Shown in the map panel next to the chat. The user can see it now; "
            "do not say you cannot display maps and do not send external map links. Reply in ONE short sentence in the "
            "user's language (e.g. 'Ya lo tienes en el mapa: <name>, <municipality>'); add NO facts about the place "
            "(history, population, distances) that the tools did not return.",
            "places": [{"id": p["id"], "name": p["name"], "municipality": p.get("municipality"),
                        "lat": p["lat"], "lon": p["lon"]} for p in places]}


def tool_set_map_view(lat: float | None = None, lon: float | None = None,
                      zoom: float | None = None, bbox: list[float] | None = None) -> dict:
    return {"view": viewer_state.set_view(lat, lon, zoom, bbox),
            "message": "Map panel moved. The user can see it now."}


def tool_add_map_markers(markers: list[dict], replace: bool = False) -> dict:
    return {"count": len(viewer_state.set_markers(markers, replace=replace, fit=True))}


def tool_clear_map_markers() -> dict:
    viewer_state.clear_markers()
    return {"ok": True}


def tool_route(origin: str, destination: str, mode: str | None = None, show_on_map: bool = True,
               prefer_trails: bool | None = None) -> dict:
    """mode / prefer_trails omitidos → se usan los que el usuario tiene elegidos en el visor."""
    prefs = viewer_state.get_prefs()
    explicit = mode is not None or prefer_trails is not None
    mode = mode or prefs["mode"]
    prefer_trails = prefs["prefer_trails"] if prefer_trails is None else prefer_trails
    res = routing.route(origin, destination, mode, prefer_trails=prefer_trails)
    if res.get("ok"):
        if show_on_map:
            viewer_state.reset(markers=True, route=False)
            if explicit:                                  # el visor muestra lo que se ha usado
                viewer_state.set_prefs(res["mode"], res["prefer_trails"])
            viewer_state.set_route(viewer_state.route_view(res))
        res = {k: v for k, v in res.items() if k != "shape"}       # el modelo no necesita la geometría
        res["shown_on_map"] = bool(show_on_map)
    return res


def tool_clear_route() -> dict:
    viewer_state.set_route(None)
    return {"ok": True}


def tool_reset_map() -> dict:
    viewer_state.reset()
    return {"ok": True, "message": "Map viewer cleared (markers and route)"}


def tool_describe_point(lat: float, lon: float) -> dict:
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return {"error": "lat and lon are required (decimal degrees)"}
    near = osm_engine.search_nearest(lat, lon)
    return {"lat": lat, "lon": lon, **near,
            "note": "distance_text is already formatted (m or km); report it as is, do not convert units."}


def tool_gps_status() -> dict:
    return gps.snapshot()


def tool_gps_position() -> dict:
    fix = gps.current_fix()
    if not fix:
        st = gps.snapshot()
        return {"fix": False, "status": st.get("status"), "message": st.get("message") or
                i18n.t("gps_nofix_tool")}
    out = {"fix": True, **fix}
    try:
        near = osm_engine.search_nearest(fix["lat"], fix["lon"])
        out.update(near)
    except Exception as e:
        out["note"] = str(e)
    return out


def tool_gps_rescan() -> dict:
    gps.rescan()
    return {"ok": True, "message": "Buscando receptores GPS…"}


def tool_warnings_at(lat: float | None = None, lon: float | None = None, query: str | None = None,
                     since: str | None = None, until: str | None = None) -> dict:
    where = None
    if (lat is None or lon is None) and query:
        found = osm_engine.search(query, limit=5)["results"]
        if not found:
            return {"status": "error", "warnings": [], "message": f"'{query}' was not found in the local maps. "
                    "Ask for another name or use lat/lon. Do NOT say there are no warnings."}
        pick = next((r for r in found if r["category"] == "place"), found[0])
        lat, lon = pick["lat"], pick["lon"]
        where = {"name": pick["name"], "municipality": pick.get("municipality"), "province": pick.get("province")}
    if lat is None or lon is None:
        return {"status": "error", "warnings": [], "message": "Give lat and lon, or a place name in 'query'."}
    res = layers.at_point(float(lat), float(lon), since, until)
    if where:
        res["place"] = where
    return res


def tool_get_map_state() -> dict:
    return viewer_state.get_state()


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_S, _N, _I = {"type": "string"}, {"type": "number"}, {"type": "integer"}
TOOLS = {
    "search_places": {
        "description": "Search named places, points of interest and street names in the local maps. "
                       "Syntax: 'name' | 'name, locality' | 'name locality' (e.g. 'Calle Real, Tielmes', "
                       "'farmacia, Tielmes'). Each result has municipality, province, region and postcode "
                       "('not available' when unknown). House numbers are NOT available.",
        "parameters": _obj({"query": _S, "limit": {**_I, "default": 10},
                            "kind": {"type": "string", "enum": ["any", "place", "poi", "street"], "default": "any"}},
                           ["query"]),
        "handler": tool_search_places},
    "search_address": {
        "description": "Find a street in a locality for postal-style requests. street='Calle Real', "
                       "locality='Tielmes', number='1' (the number is echoed but NOT searchable: "
                       "housenumber is always 'not available').",
        "parameters": _obj({"street": _S, "locality": _S, "number": _S}, ["street"]),
        "handler": tool_search_address},
    "get_place_details": {
        "description": "Details (tags, admin levels, postcode) of a result id returned by a search.",
        "parameters": _obj({"osm_id": _S}, ["osm_id"]),
        "handler": tool_get_place_details},
    "list_installed_maps": {
        "description": "List the installed maps and which one is active. These are the data you can search; a search result's region_map is one of these ids.",
        "parameters": _obj({}), "handler": tool_list_installed_maps},
    "list_geofabrik_regions": {
        "description": "Geofabrik region tree (works offline from the cache). "
                       "Without 'parent' it returns continents; with parent='europe' its countries, and so on down. "
                       "Region ids are lowercase (e.g. 'spain'); only needed before download_map.",
        "parameters": _obj({"parent": _S}), "handler": tool_list_geofabrik_regions},
    "download_map": {
        "description": "ONLY when the user asks to download/install a NEW map region (id Geofabrik, e.g. 'spain'). "
                       "NEVER use it to find, show or centre a place: for that use show_on_map or set_map_view. "
                       "Check list_installed_maps first; an installed region is refused. "
                       "province and city are optional and only used to centre the map at start-up.",
        "parameters": _obj({"region": _S, "province": _S, "city": _S, "force": {"type": "boolean", "default": False}},
                           ["region"]),
        "handler": tool_download_map},
    "get_download_status": {
        "description": "Progress of map downloads/processing.",
        "parameters": _obj({"id": _S}), "handler": tool_get_download_status},
    "route": {
        "description": "Compute an OFFLINE route from A to B and draw it on the map viewer. origin/destination: "
                       "'lat,lon', a place id, a name ('Hiper Tielmes', 'Calle Real, Tielmes') or 'gps' (current "
                       "GPS position). mode: auto | pedestrian | bicycle (if omitted, the mode the user chose in the map "
                       "panel). Returns distance_km, "
                       "duration and turn-by-turn steps. No live traffic.",
        "parameters": _obj({"origin": _S, "destination": _S,
                            "mode": {"type": "string", "enum": ["auto", "pedestrian", "bicycle"],
                                     "description": "omit it to use the mode the user selected in the map panel"},
                            "show_on_map": {"type": "boolean", "default": True},
                            "prefer_trails": {"type": "boolean",
                                              "description": "true = prefer paths, trails and dirt tracks "
                                                             "(only with mode pedestrian or bicycle). Omit it to use "
                                                             "the user's switch in the map panel"}},
                           ["origin", "destination"]),
        "handler": tool_route},
    "clear_route": {"description": "Remove the route from the map viewer.", "parameters": _obj({}),
                    "handler": tool_clear_route},
    "gps_status": {
        "description": "State of the USB GPS/GNSS receiver: connected, port, fix, satellites in view per "
                       "constellation (GPS, GLONASS, Galileo, BeiDou), HDOP.",
        "parameters": _obj({}), "handler": tool_gps_status},
    "gps_position": {
        "description": "Current position from the USB GPS receiver (lat, lon, altitude, speed) with the "
                       "nearest place, municipality and province. fix=false when there is no valid position.",
        "parameters": _obj({}), "handler": tool_gps_position},
    "gps_rescan": {"description": "Search again for a USB GPS receiver.", "parameters": _obj({}),
                   "handler": tool_gps_rescan},
    "show_on_map": {
        "description": "Show places in the map panel the user has next to the chat. Use ONE of: "
                       "query (text, e.g. 'Llíria' or 'farmacia, Tielmes'), OR place_ids (the 'id' values returned by "
                       "search_places; never names or postcodes), OR lat+lon (+name) when you already know the "
                       "coordinates. zoom is optional (e.g. 12 town, 15 street). Replaces whatever was shown before.",
        "parameters": _obj({"query": _S, "place_ids": {"type": "array", "items": _S},
                            "limit": {**_I, "default": 5}, "zoom": _N, "lat": _N, "lon": _N, "name": _S}),
        "handler": tool_show_on_map},
    "set_map_view": {
        "description": "Centre the map panel on lat/lon with a zoom (12 town, 15 street), or fit a bbox [west,south,east,north]. "
                       "Needs coordinates; if you only have a place NAME use show_on_map(query=...) instead.",
        "parameters": _obj({"lat": _N, "lon": _N, "zoom": _N,
                            "bbox": {"type": "array", "items": _N}}),
        "handler": tool_set_map_view},
    "add_map_markers": {
        "description": "Add (or replace) markers on the map panel. Each marker: {lat, lon, name?, description?}.",
        "parameters": _obj({"markers": {"type": "array", "items": {"type": "object"}},
                            "replace": {"type": "boolean", "default": False}}, ["markers"]),
        "handler": tool_add_map_markers},
    "clear_map_markers": {
        "description": "Remove all markers from the map panel.",
        "parameters": _obj({}), "handler": tool_clear_map_markers},
    "reset_map": {
        "description": "Clear the map viewer: markers and route. Use it before starting an "
                       "unrelated new request if old results are still drawn.",
        "parameters": _obj({}), "handler": tool_reset_map},
    "describe_point": {
        "description": "Describe given coordinates: municipality, province, region, postcode, nearest street and "
                       "nearest place (with distance_text). Use it when the user's message contains lat/lon "
                       "(for example coordinates they copied from the map and pasted in the chat).",
        "parameters": _obj({"lat": _N, "lon": _N}, ["lat", "lon"]), "handler": tool_describe_point},
    "warnings_at": {
        "description": "Weather warnings (yellow/orange/red) that affect a point, now and in the next 24 h, read from the "
                       "weather server's map layer (mcp-meteo). Give lat+lon OR a place name in 'query'. Optional "
                       "since/until (ISO 8601) for another period, e.g. tomorrow. Read 'status' and 'message' in the "
                       "result and NEVER say there are no warnings unless status is 'ok'. For forecasts or anything else "
                       "about weather use the weather server's own tools.",
        "parameters": _obj({"lat": _N, "lon": _N, "query": _S, "since": _S, "until": _S}),
        "handler": tool_warnings_at},
    "get_map_state": {
        "description": "Vista y marcadores actuales del visor.",
        "parameters": _obj({}), "handler": tool_get_map_state},
}


def _clean_args(name: str, args: dict) -> tuple[dict, list[str]]:
    """Los modelos locales envían a veces argumentos de más, números como texto o listas como texto."""
    props = TOOLS[name]["parameters"].get("properties", {})
    out, ignored = {}, []
    for k, v in (args or {}).items():
        spec = props.get(k)
        if spec is None:
            ignored.append(k)
            continue
        if v is None or v == "":
            continue
        t = spec.get("type")
        try:
            if t == "number" and not isinstance(v, (int, float)):
                v = float(str(v).replace(",", "."))
            elif t == "integer" and not isinstance(v, int):
                v = int(float(str(v)))
            elif t == "boolean" and isinstance(v, str):
                v = v.strip().lower() in ("true", "1", "yes", "si", "sí")
            elif t == "array" and isinstance(v, str):
                try:
                    v = json.loads(v)
                except ValueError:
                    v = [x.strip() for x in v.split(",") if x.strip()]
                if not isinstance(v, list):
                    v = [v]
        except (TypeError, ValueError):
            raise ValueError(f"Argument '{k}' must be of type {t}, got {v!r}")
        out[k] = v
    return out, ignored


async def call_tool(name: str, args: dict):
    handler = TOOLS[name]["handler"]
    clean, ignored = _clean_args(name, args)
    ctx = contextvars.copy_context()      # el idioma de la llamada viaja al hilo
    res = await asyncio.get_running_loop().run_in_executor(None, lambda: ctx.run(handler, **clean))
    if ignored and isinstance(res, dict):
        res["ignored_arguments"] = ignored
        res["note"] = (f"Arguments not accepted by this tool were ignored: {ignored}. "
                       f"Valid ones: {list(TOOLS[name]['parameters'].get('properties', {}))}")
    return res


def _tool_list() -> list[dict]:
    return [{"name": n, "description": m["description"], "inputSchema": m["parameters"]}
            for n, m in TOOLS.items()]


# --------------------------------------------------------------------------
# JSON-RPC (MCP Streamable HTTP, modo respuesta JSON)
# --------------------------------------------------------------------------
async def _handle_rpc(msg: dict):
    """Devuelve el dict de respuesta, o None si es una notificación."""
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    req_id, method, params = msg.get("id"), msg.get("method", ""), msg.get("params") or {}
    is_notification = "id" not in msg

    def ok(result):
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code, text):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": text}}

    if is_notification:
        return None
    if method == "initialize":
        want = params.get("protocolVersion")
        return ok({"protocolVersion": want if want in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0],
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "mcp-maps", "version": "1.4.0"},
                   "instructions": INSTRUCTIONS})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": _tool_list()})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in TOOLS:
            return err(-32602, f"Tool desconocida: {name}")
        try:
            result = await call_tool(name, args)
            return ok({"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                       "isError": False})
        except TypeError as e:
            return ok({"content": [{"type": "text", "text": f"Argumentos incorrectos: {e}"}], "isError": True})
        except Exception as e:
            logger.exception("tools/call %s", name)
            return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
    return err(-32601, f"Method not found: {method}")


async def handle_mcp(request: Request) -> Response:
    cfg = request.app["cfg"]
    i18n.set_lang(i18n.pick(request.headers, request.query))   # contrato KASAII: idioma por llamada
    origin = request.headers.get("Origin")
    if origin and not webui_server.origin_allowed(origin, cfg):   # protección DNS-rebinding
        return web.json_response({"error": "Origin no permitido"}, status=403)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"jsonrpc": "2.0", "id": None,
                                  "error": {"code": -32700, "message": "Parse error"}}, status=400)
    if isinstance(body, list):
        out = [r for r in [await _handle_rpc(m) for m in body] if r is not None]
        return web.json_response(out) if out else web.Response(status=202)
    res = await _handle_rpc(body)
    return web.json_response(res) if res is not None else web.Response(status=202)


async def handle_mcp_get(request: Request) -> Response:
    return web.Response(status=405, headers={"Allow": "POST"})


async def handle_health(request: Request) -> Response:
    return web.json_response({"status": "ok", "service": "mcp-maps", "tools": list(TOOLS)})


# API REST auxiliar (compatibilidad con la versión anterior)
async def handle_tools_list(request: Request) -> Response:
    return web.json_response({"tools": _tool_list()})


async def handle_tool_call(request: Request) -> Response:
    i18n.set_lang(i18n.pick(request.headers, request.query))
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "JSON inválido"}, status=400)
    name = body.get("name") or body.get("tool")
    if name not in TOOLS:
        return web.json_response({"error": f"Tool desconocida: {name}"}, status=404)
    try:
        return web.json_response({"result": await call_tool(name, body.get("arguments") or {})})
    except TypeError as e:
        return web.json_response({"error": f"Argumentos incorrectos: {e}"}, status=400)
    except Exception as e:
        logger.exception("Error en tool %s", name)
        return web.json_response({"error": str(e)}, status=500)


@web.middleware
async def auth_middleware(request: Request, handler):
    """Bearer opcional: mcp.json → "auth": {"type": "bearer", "token_env": "MCP_MAPS_TOKEN"}."""
    auth = request.app["cfg"].get("auth") or {}
    if auth.get("type") == "bearer" and request.path != "/health":
        token = os.environ.get(auth.get("token_env") or "MCP_MAPS_TOKEN", "")
        if token:
            got = request.headers.get("Authorization", "")
            if not hmac.compare_digest(got.encode(), f"Bearer {token}".encode()):
                return web.json_response({"error": "unauthorized"}, status=401)
    return await handler(request)


def create_mcp_app(cfg: dict) -> web.Application:
    app = web.Application(middlewares=[security.origin_guard, auth_middleware])
    app["cfg"] = cfg
    app.router.add_get("/health", handle_health)
    app.router.add_get("/mcp/tools", handle_tools_list)
    app.router.add_post("/mcp/tools/call", handle_tool_call)
    for path in ("/", "/mcp", "/mcp/"):
        app.router.add_post(path, handle_mcp)
        app.router.add_get(path, handle_mcp_get)
    return app


# --------------------------------------------------------------------------
def _already_running(cfg: dict) -> bool:
    """¿Hay ya un servidor de mapas respondiendo en el puerto de mcp.json? (una sola instancia)"""
    try:
        with socket.create_connection((cfg["mcp_host"], cfg["mcp_port"]), timeout=0.5):
            pass
        c = http.client.HTTPConnection(cfg["mcp_host"], cfg["mcp_port"], timeout=2)
        c.request("GET", "/health")
        return json.loads(c.getresponse().read()).get("service") == "mcp-maps"
    except Exception:
        return False


async def _bind(cfg: dict):
    """Abre los dos puertos (el de mcp.json si está libre; si no, el siguiente par libre). Devuelve runners."""
    host_m, host_w = cfg["mcp_host"], cfg["webui_host"]
    p, w = cfg["mcp_port"], cfg["webui_port"]
    if not (port_free(p, host_m) and port_free(w, host_w)):
        p, w = find_free_pair(p, host_m)
    for _ in range(60):
        runners = []
        try:
            for app, host, port in ((create_mcp_app({**cfg, "mcp_port": p}), host_m, p),
                                    (webui_server.create_webui_app(cfg), host_w, w)):
                runner = web.AppRunner(app, access_log=None)
                await runner.setup()
                runners.append(runner)
                await web.TCPSite(runner, host, port).start()
            return runners, p, w
        except OSError:
            for r in runners:
                await r.cleanup()
            p, w = find_free_pair(p + 1, host_m)
    raise RuntimeError("No se pudieron abrir dos puertos consecutivos")


def _install_signals(loop, stop: asyncio.Event) -> None:
    """SIGTERM/SIGINT en Linux y macOS; en Windows (sin add_signal_handler) signal.signal + SIGBREAK."""
    def trigger(*_):
        loop.call_soon_threadsafe(stop.set)
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            try:
                signal.signal(sig, trigger)
            except (ValueError, OSError):
                pass


async def amain() -> None:
    cfg = load_config()
    ensure_dirs(cfg)
    logging.basicConfig(level=getattr(logging, str(cfg.get("log_level", "INFO")).upper(), logging.INFO),
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S")
    if _already_running(cfg):
        logger.error("Ya hay un servidor de mapas respondiendo en http://%s:%s. No se arranca otro.",
                     cfg["mcp_host"], cfg["mcp_port"])
        sys.exit(3)
    loop = asyncio.get_running_loop()
    viewer_state.attach_loop(loop)

    runners, port, wport = await _bind(cfg)
    cfg["mcp_port"], cfg["webui_port"] = port, wport
    if not config.setup_done() and any(m.get("exists") for m in map_manager.list_maps(cfg)):
        config.mark_setup_done()     # reinstalación sobre datos existentes: no hay nada que configurar
    save_ports(port, wport)          # DESPUÉS de abrir los puertos (contrato KASAII); conserva enabled y claves ajenas
    logger.info("MCP escuchando en http://%s:%d/mcp", cfg["mcp_host"], port)
    logger.info("WebUI + API escuchando en http://%s:%d", cfg["webui_host"], wport)
    logger.info("Tools: %s", ", ".join(TOOLS))
    gps.start(cfg, on_update=viewer_state.set_gps)
    layers.start(cfg)                 # capas de otros servidores MCP de este equipo (solo 127.0.0.1)

    stop = asyncio.Event()
    _install_signals(loop, stop)
    await stop.wait()
    logger.info("Cerrando…")
    gps.stop()
    layers.stop()
    for r in runners:
        await r.cleanup()


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ensure_mcp_json()
    config.upgrade_mcp_json()
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

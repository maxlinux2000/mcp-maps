/* Copyright (C) 2026 maxlinux2000 · SPDX-License-Identifier: GPL-3.0-or-later */
/* MCP Maps – WebUI (100 % offline: MapLibre local + teselas MBTiles servidas por el propio servidor) */
(function () {
  "use strict";
  const params = new URLSearchParams(location.search);
  // Rutas relativas: el visor funciona también si alguien lo sirve bajo un prefijo (contrato KASAII 2.8.0). ?api=… si se aloja aparte.
  const API = (params.get("api") || new URL(".", location.href).pathname).replace(/\/$/, "");
  if (params.get("embed")) document.body.classList.add("embed");        // embed=1 | embed=kasaii
  const _ = window._ || ((x) => x);                                       // i18n.js (es por defecto)
  const IN_KASAII = params.get("embed") === "kasaii" && window.parent !== window;
  const toParent = (msg) => { try { window.parent.postMessage(msg, "*"); } catch (_e) { /* sin padre */ } };

  const $ = (id) => document.getElementById(id);
  const statusEl = $("status");
  const setStatus = (m) => { statusEl.textContent = m; };
  $("ports").textContent = "WebUI :" + (location.port || "80");
  setStatus(_("Listo · API local"));

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const api = (path, opt) => fetch(API + path, opt).then((r) => r.json());

  // ---------------------------------------------------------------- estilo
  const PAL = {
    dark: { bg: "#1c2526", water: "#17324d", river: "#1f4a73", building: "#3a4658", forest: "#1f3a2b", park: "#234531", farm: "#2b3426", industrial: "#2d2d38",
            resid: "#242e38", beach: "#3d3a2a", other: "#222c2d", service: "#46546a", track: "#a07850", path: "#d9b44a", cycle: "#22d3ee", street: "#5b6b84",
            secondary: "#7f8fa8", major: "#b08d57", motorway: "#d1a05a", rail: "#6b7280", text: "#d6deea", halo: "#1c2526", boundary: "#8b9bb4", coast: "#3b82f6" },
    light: { bg: "#f1ede4", water: "#a9cde8", river: "#8fbfe0", building: "#d9d2c4", forest: "#bfdcb0", park: "#cfe6bf", farm: "#e5e8c8", industrial: "#e1ddea",
             resid: "#ebe6da", beach: "#f2e8c0", other: "#eeeadf", service: "#cfc8b6", track: "#a8794a", path: "#b58a12", cycle: "#0e8fa8", street: "#aaa391",
             secondary: "#d9b45a", major: "#d9953a", motorway: "#c9772c", rail: "#8a8f98", text: "#2b3442", halo: "#ffffff", boundary: "#7b8798", coast: "#3b82f6" },
  };
  let theme = document.documentElement.classList.contains("light") ? "light" : "dark";
  const C = new Proxy({}, { get: (_t, k) => PAL[theme][k] });
  function buildStyle(cfg) {
    const style = { version: 8, sources: {}, glyphs: new URL(API + "/fonts/{fontstack}/{range}.pbf", location.href).href.replace(/%7B/g, "{").replace(/%7D/g, "}"), layers: [{ id: "bg", type: "background", paint: { "background-color": C.bg } }] };
    if (!cfg || !cfg.tiles_url) return style;
    style.sources.local = {
      type: "vector", minzoom: 0, maxzoom: cfg.maxzoom || 14,
      tiles: [new URL(API + cfg.tiles_url, location.href).href.replace(/%7B/g, "{").replace(/%7D/g, "}")],
    };
    const road = (id, cls, color, w, minzoom, dash) => ({
      id, type: "line", source: "local", "source-layer": "transportation", minzoom: minzoom || 0,
      filter: ["in", ["get", "class"], ["literal", cls]],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: Object.assign({ "line-color": color, "line-width": ["interpolate", ["exponential", 1.5], ["zoom"], 6, w * 0.3, 14, w * 2, 18, w * 6] },
        dash ? { "line-dasharray": dash } : {}),
    });
    style.layers.push(
      { id: "landuse", type: "fill", source: "local", "source-layer": "landuse", paint: {
        "fill-color": ["match", ["get", "class"],
          ["forest", "wood", "scrub"], C.forest, ["park", "garden", "grass", "meadow", "village_green", "nature_reserve", "grassland", "heath", "recreation_ground", "golf_course", "pitch"], C.park,
          ["farmland", "orchard", "vineyard", "allotments", "farmyard"], C.farm, ["industrial", "quarry", "construction", "brownfield"], C.industrial,
          ["residential", "commercial", "retail"], C.resid, ["beach", "sand"], C.beach, C.other], "fill-opacity": 0.9 } },
      { id: "water", type: "fill", source: "local", "source-layer": "water", paint: { "fill-color": C.water } },
      { id: "waterway", type: "line", source: "local", "source-layer": "waterway", paint: { "line-color": C.river, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.6, 16, 3] } },
      { id: "coastline", type: "line", source: "local", "source-layer": "coastline", paint: { "line-color": C.coast, "line-width": 1.2 } },
      { id: "boundary", type: "line", source: "local", "source-layer": "boundary", paint: { "line-color": C.boundary, "line-width": 1, "line-dasharray": [3, 2], "line-opacity": 0.7 } },
      { id: "building", type: "fill", source: "local", "source-layer": "building", minzoom: 13, paint: { "fill-color": C.building, "fill-opacity": 0.85 } },
      road("road-service", ["service", "pedestrian", "living_street"], C.service, 0.6, 13),
      road("road-track", ["track"], C.track, 0.7, 12, [4, 2]),
      road("road-path", ["path", "footway", "steps"], C.path, 0.5, 13, [1, 1.5]),
      road("road-cycle", ["cycleway"], C.cycle, 0.7, 12, [2, 1]),
      road("road-street", ["residential", "unclassified", "tertiary", "tertiary_link"], C.street, 1, 10),
      road("road-secondary", ["secondary", "secondary_link"], C.secondary, 1.3, 7),
      road("road-major", ["primary", "primary_link", "trunk", "trunk_link"], C.major, 1.6, 4),
      road("road-motorway", ["motorway", "motorway_link"], C.motorway, 2, 3),
      road("rail", ["rail"], C.rail, 0.8, 8, [3, 2]),
      { id: "road-names", type: "symbol", source: "local", "source-layer": "road_name", minzoom: 9,
        layout: {
          "symbol-placement": "line", "symbol-spacing": 320,
          "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"],
          "text-size": ["interpolate", ["linear"], ["zoom"], 10, 10, 14, 12, 18, 15],
          "text-letter-spacing": 0.03, "text-max-angle": 35, "text-padding": 4,
        },
        paint: { "text-color": C.text, "text-halo-color": C.halo, "text-halo-width": 1.6 } },
    );
    return style;
  }

  // ---------------------------------------------------------------- leyenda / capas (todo en el navegador; no toca las teselas)
  const LEGEND = [
    { id: "roads", label: _("Carreteras y calles asfaltadas"), color: "#b08d57", layers: ["road-motorway", "road-major", "road-secondary", "road-street"] },
    { id: "service", label: _("Vías de servicio y peatonales"), color: "#46546a", layers: ["road-service"] },
    { id: "track", label: _("Pistas y caminos de tierra"), color: "#a07850", dash: true, layers: ["road-track"] },
    { id: "path", label: _("Senderos y caminos peatonales"), color: "#d9b44a", dash: true, layers: ["road-path"] },
    { id: "cycle", label: _("Carril bici"), color: "#22d3ee", dash: true, layers: ["road-cycle"] },
    { id: "rail", label: _("Ferrocarril"), color: "#6b7280", dash: true, layers: ["rail"] },
    { id: "names", label: _("Nombres de calles"), color: "#d6deea", layers: ["road-names"] },
    { id: "places", label: _("Nombres de poblaciones"), color: "#ffd27a", dom: "place-labels" },
    { id: "buildings", label: _("Edificios"), color: "#3a4658", layers: ["building"] },
    { id: "landuse", label: _("Zonas verdes y usos del suelo"), color: "#234531", layers: ["landuse"] },
    { id: "water", label: _("Agua y costa"), color: "#1f4a73", layers: ["water", "waterway", "coastline"] },
    { id: "boundary", label: _("Límites administrativos"), color: "#8b9bb4", dash: true, layers: ["boundary"] },
  ];
  const DYN = [];                                          // grupos de la leyenda que añaden otros servidores (capas)
  const allLegend = () => LEGEND.concat(DYN);
  let legendOff = new Set();
  try { legendOff = new Set(JSON.parse(localStorage.getItem("mcpmaps.legendOff") || "[]")); } catch (_e) { /* sin almacenamiento */ }
  function saveLegend() { try { localStorage.setItem("mcpmaps.legendOff", JSON.stringify([...legendOff])); } catch (_e) { /* ok */ } }
  function applyLegend() {
    if (!map || !map.isStyleLoaded || !map.getStyle()) return;
    allLegend().forEach((g) => {
      const vis = legendOff.has(g.id) ? "none" : "visible";
      (g.layers || []).forEach((l) => { if (map.getLayer(l)) map.setLayoutProperty(l, "visibility", vis); });
      if (g.dom) document.body.classList.toggle("hide-" + g.dom, legendOff.has(g.id));
    });
  }
  function buildLegend() {
    const box = $("legend-list");
    box.innerHTML = "";
    allLegend().forEach((g) => {
      const row = document.createElement("label"); row.className = "lg-row";
      const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = !legendOff.has(g.id);
      cb.addEventListener("change", () => { if (cb.checked) legendOff.delete(g.id); else legendOff.add(g.id); saveLegend(); applyLegend(); });
      const sw = document.createElement("span"); sw.className = "lg-sw" + (g.dash ? " dash" : "");
      sw.style.setProperty("--c", g.color);
      row.append(cb, sw, document.createTextNode(" " + g.label));
      box.appendChild(row);
    });
  }
  $("btn-legend").addEventListener("click", () => { $("ropts").classList.remove("open"); $("legend").classList.toggle("open"); });
  $("btn-ropts").addEventListener("click", () => { $("legend").classList.remove("open"); $("ropts").classList.toggle("open"); });

  // ---------------------------------------------------------------- opciones de ruta (modo + preferir caminos)
  let prefsNow = null;
  function applyPrefs(p) {
    if (!p) return;
    prefsNow = p;
    $("opt-mode").value = p.mode || "auto";
    $("opt-trails").checked = !!p.prefer_trails && p.mode !== "auto";
    const off = (p.mode || "auto") === "auto";
    $("opt-trails").disabled = off;
    $("opt-trails-wrap").classList.toggle("disabled", off);
    $("opt-hint").textContent = off ? _("Solo a pie o en bici: cambia el modo para activarlo.") : _("Prefiere caminos, pistas y senderos frente a carreteras.");
  }
  async function sendPrefs() {
    const body = { mode: $("opt-mode").value, prefer_trails: $("opt-mode").value === "auto" ? false : $("opt-trails").checked };
    applyPrefs(body);
    const msg = $("opt-msg"); msg.className = "ro-msg"; msg.textContent = currentRoute ? _("Recalculando la ruta…") : "";
    try {
      const r = await api("/api/route/prefs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.recalculated) msg.textContent = _("Ruta recalculada: {0} km · {1}", I18N.num(r.distance_km, 1), r.duration_text);
      else if (r.ok) msg.textContent = currentRoute ? "" : _("Se usará en la próxima ruta.");
      else { msg.className = "ro-msg bad"; msg.textContent = r.error || _("No se pudo recalcular la ruta."); }
    } catch (_e) { msg.className = "ro-msg bad"; msg.textContent = _("Sin conexión con el servidor."); }
  }
  $("opt-mode").addEventListener("change", sendPrefs);
  $("opt-trails").addEventListener("change", sendPrefs);
  $("legend-all").addEventListener("click", () => { legendOff.clear(); saveLegend(); buildLegend(); applyLegend(); });
  $("legend-none").addEventListener("click", () => { allLegend().forEach((g) => legendOff.add(g.id)); saveLegend(); buildLegend(); applyLegend(); });
  buildLegend();

  // ---------------------------------------------------------------- mapa
  let cfg = null, map = null, mapReady = false;
  let markers = [], labelMarkers = [], resultMarkers = [];
  let pending = [];                      // acciones recibidas antes de que el mapa esté listo
  const whenReady = (fn) => (mapReady ? fn() : pending.push(fn));

  async function initMap() {
    cfg = await api("/api/config");
    const c = cfg.center || { lat: 0, lon: 0, zoom: 2 };
    $("no-map").classList.toggle("hidden", !!cfg.active_map);
    map = new maplibregl.Map({
      container: "map", style: buildStyle(cfg), center: [c.lon, c.lat], zoom: c.zoom || 6,
      maxBounds: undefined, attributionControl: false, fadeDuration: 0,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    // Botón «🗺» bajo el + y el −: dentro de KASAII (embed) la cabecera con «🗺 Mapas» está oculta, y la gestión de mapas
    // (descargar, activar, borrar) tiene que seguir al alcance.
    map.addControl({
      onAdd() {
        const d = document.createElement("div"), b = document.createElement("button");
        d.className = "maplibregl-ctrl maplibregl-ctrl-group";
        b.type = "button"; b.textContent = "🗺"; b.id = "ctl-maps";
        b.title = _("Gestionar mapas"); b.setAttribute("aria-label", _("Gestionar mapas")); b.setAttribute("data-i18n-title", "Gestionar mapas");
        b.addEventListener("click", () => $("btn-maps").click());
        d.appendChild(b); this._d = d; return d;
      },
      onRemove() { this._d.remove(); },
    }, "top-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "© OpenStreetMap contributors · local" }));
    map.on("style.load", applyLegend);                      // también tras cambiar de mapa (setStyle)
    map.on("load", () => { mapReady = true; applyLegend(); pending.splice(0).forEach((f) => f()); refreshLabels(); });
    map.on("styledata", () => {
      if (currentRoute && !map.getSource("route")) paintRoute();
      Object.keys(extData).forEach((k) => { if (!map.getSource(lid(k))) paintExt(k); });   // tras cambiar de mapa
    });
    let t = null;
    map.on("moveend", () => { clearTimeout(t); t = setTimeout(refreshLabels, 250); });
    map.on("click", (e) => {
      if (showLayerPopup(e)) return;                     // sobre un aviso u otra capa externa: su información
      openCtx(e);
    });
    map.on("contextmenu", openCtx);                       // clic derecho / pulsación larga en táctil
    map.on("movestart", closeCtx);
    map.on("mousedown", dragStart); map.on("touchstart", dragStart);
    map.on("mousemove", dragMove); map.on("touchmove", dragMove);
    map.on("mouseup", dragEnd); map.on("touchend", dragEnd); map.on("touchcancel", dragEnd);
    window.addEventListener("mouseup", dragEnd); window.addEventListener("touchend", dragEnd);   // soltar fuera del mapa
  }

  // Tema / idioma que manda KASAII (postMessage → i18n.js → estos eventos)
  window.addEventListener("kasaii-theme", (e) => {
    theme = e.detail === "light" ? "light" : "dark";
    if (map && cfg) { map.setStyle(buildStyle(cfg)); map.once("styledata", () => { applyLegend(); if (currentRoute) paintRoute(); }); }
  });
  window.addEventListener("kasaii-lang", () => {
    buildLegend(); updateRouteBtn(); applyPrefs(prefsNow);
    if (!sidebar.classList.contains("hidden")) loadMaps();
  });

  async function reloadMapSource() {
    cfg = await api("/api/config");
    $("no-map").classList.toggle("hidden", !!cfg.active_map);
    if (!map) return;
    map.setStyle(buildStyle(cfg));
    const c = cfg.center;
    if (c) map.jumpTo({ center: [c.lon, c.lat], zoom: c.zoom || 6 });
    map.once("styledata", refreshLabels);
  }

  // Etiquetas de poblaciones (las teselas no llevan texto → no hacen falta fuentes remotas)
  async function refreshLabels() {
    if (!mapReady) return;
    const b = map.getBounds();
    try {
      const d = await api(`/api/labels?bbox=${b.getWest()},${b.getSouth()},${b.getEast()},${b.getNorth()}&zoom=${map.getZoom().toFixed(1)}`);
      labelMarkers.forEach((m) => m.remove());
      labelMarkers = (d.labels || []).map((p) => {
        const el = document.createElement("div");
        el.className = "place-label t-" + p.type + (p.capital ? " capital" : "");
        el.textContent = p.name;
        return new maplibregl.Marker({ element: el, anchor: "center" }).setLngLat([p.lon, p.lat]).addTo(map);
      });
    } catch (_e) { /* sin datos aún */ }
  }

  // ---------------------------------------------------------------- capas de otros servidores (p. ej. avisos de mcp-meteo)
  const extData = {};                                      // clave → {meta, geo}: para repintar tras cambiar de mapa
  const lid = (k) => "ext-" + k.replace(/[^a-z0-9]/gi, "_");
  const extIds = () => Object.keys(extData).flatMap((k) => [lid(k) + "-fill", lid(k) + "-line", lid(k) + "-pt"]);
  const LV = ["#94a3b8", "#facc15", "#fb923c", "#ef4444"];
  const layerTitle = (m) => {
    const t = m.title || {}; const l = I18N.lang();
    return t[l] || t.en || t.es || Object.values(t)[0] || m.id;
  };
  function removeExt(k) {
    if (!map) return;
    ["-fill", "-line", "-pt"].forEach((x) => { if (map.getLayer(lid(k) + x)) map.removeLayer(lid(k) + x); });
    if (map.getSource(lid(k))) map.removeSource(lid(k));
  }
  function paintExt(k) {
    const e = extData[k]; if (!e || !map || !map.getStyle()) return;
    removeExt(k);
    const id = lid(k), alerts = e.meta.kind === "alerts";
    const col = alerts ? ["match", ["get", "_level"], 1, LV[1], 2, LV[2], 3, LV[3], LV[0]] : ["coalesce", ["get", "color"], "#38bdf8"];
    const before = map.getLayer("route-casing") ? "route-casing" : undefined;
    map.addSource(id, { type: "geojson", data: e.geo });
    map.addLayer({ id: id + "-fill", type: "fill", source: id, filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": col, "fill-opacity": alerts ? 0.35 : 0.25 } }, before);
    map.addLayer({ id: id + "-line", type: "line", source: id, filter: ["in", ["geometry-type"], ["literal", ["Polygon", "LineString"]]],
      paint: { "line-color": col, "line-width": alerts ? 2 : 3, "line-opacity": 0.9 } }, before);
    map.addLayer({ id: id + "-pt", type: "circle", source: id, filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-color": col, "circle-radius": 6, "circle-stroke-color": "#0b1d33", "circle-stroke-width": 1.5 } }, before);
    const g = DYN.find((x) => x.id === "layer:" + k);
    if (g) g.layers = [id + "-fill", id + "-line", id + "-pt"];
    applyLegend();
  }
  const fmtDT = (s) => { const d = new Date(s); return isNaN(d) ? "" : d.toLocaleString(I18N.lang(), { dateStyle: "short", timeStyle: "short" }); };
  function showLayerPopup(e) {
    const ids = extIds().filter((i) => map.getLayer(i));
    if (!ids.length) return false;
    const fs = map.queryRenderedFeatures(e.point, { layers: ids });
    if (!fs.length) return false;
    const seen = new Set(), list = [], attr = new Set();
    fs.forEach((f) => { const k = Object.keys(extData).find((x) => lid(x) === f.source); if (k && extData[k].meta.attribution) attr.add(extData[k].meta.attribution); });
    fs.sort((a, b) => (b.properties._level || 0) - (a.properties._level || 0)).forEach((f) => {
      const key = JSON.stringify(f.properties); if (!seen.has(key)) { seen.add(key); list.push(f.properties); }
    });
    const box = document.createElement("div");
    list.slice(0, 5).forEach((p) => {
      const d = document.createElement("div"); d.style.marginBottom = "6px";
      const s = document.createElement("strong");
      const lvl = p._level ? [_("Aviso amarillo"), _("Aviso naranja"), _("Aviso rojo")][p._level - 1] + " · " : "";
      s.textContent = lvl + (p.title || p.headline || p.name || p.phenomenon_name || "");
      d.appendChild(s);
      const line = (t) => { if (t) { d.appendChild(document.createElement("br")); d.appendChild(document.createTextNode(t)); } };
      if (p.onset && p.expires) line(`${fmtDT(p.onset)} – ${fmtDT(p.expires)}`);
      if (p.measure && !(p.description || "").includes(p.measure)) line(p.measure);
      line(p.description);
      if (p.source) line(_("Fuente: {0}", p.source));
      box.appendChild(d);
    });
    attr.forEach((t) => { const d = document.createElement("div"); d.style.cssText = "font-size:.8em;opacity:.7"; d.textContent = t; box.appendChild(d); });
    new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(e.lngLat).setDOMContent(box).addTo(map);
    return true;
  }
  async function applyLayers(list) {
    const keep = new Set(list.map((l) => l.id));
    Object.keys(extData).filter((k) => !keep.has(k)).forEach((k) => { removeExt(k); delete extData[k]; });
    DYN.length = 0;
    for (const m of list) {
      const old = extData[m.id];
      DYN.push({ id: "layer:" + m.id, color: m.kind === "alerts" ? "#fb923c" : "#38bdf8",
        label: layerTitle(m) + (m.status === "stale" ? " (" + _("datos antiguos") + ")" : ""),
        layers: old ? [lid(m.id) + "-fill", lid(m.id) + "-line", lid(m.id) + "-pt"] : [] });
      if (m.status === "unavailable") { removeExt(m.id); delete extData[m.id]; DYN.pop(); continue; }
      if (!old || old.meta.version !== m.version) {
        try {
          const geo = await api("/api/layer?id=" + encodeURIComponent(m.id));
          extData[m.id] = { meta: m, geo }; whenReady(() => paintExt(m.id));
        } catch (_e) { /* se reintentará con el siguiente evento */ }
      } else old.meta = m;
    }
    buildLegend(); applyLegend();
  }

  function popupNode(m) {
    const d = document.createElement("div");
    const s = document.createElement("strong"); s.textContent = m.name || _("(sin nombre)"); d.appendChild(s);
    if (m.type) { d.appendChild(document.createElement("br")); d.appendChild(document.createTextNode(m.type)); }
    if (m.description) { d.appendChild(document.createElement("br")); d.appendChild(document.createTextNode(m.description)); }
    d.appendChild(document.createElement("br"));
    d.appendChild(document.createTextNode(`${m.lat.toFixed(5)}, ${m.lon.toFixed(5)}`));
    return d;
  }

  function applyMarkers(list, fit) {
    whenReady(() => {
      markers.forEach((m) => m.remove());
      markers = list.map((m) =>
        new maplibregl.Marker({ color: "#ef4444" }).setLngLat([m.lon, m.lat])
          .setPopup(new maplibregl.Popup({ offset: 24 }).setDOMContent(popupNode(m))).addTo(map));
      if (fit && list.length) {
        if (list.length === 1) map.flyTo({ center: [list[0].lon, list[0].lat], zoom: Math.max(map.getZoom(), 13) });
        else {
          const b = new maplibregl.LngLatBounds();
          list.forEach((m) => b.extend([m.lon, m.lat]));
          map.fitBounds(b, { padding: 60, maxZoom: 14 });
        }
      }
    });
  }

  function applyView(v) {
    if (!v) return;
    whenReady(() => {
      if (v.bbox) map.fitBounds([[v.bbox[0], v.bbox[1]], [v.bbox[2], v.bbox[3]]], { padding: 40 });
      else map.flyTo({ center: [v.lon, v.lat], zoom: v.zoom ?? 12 });
    });
  }

  // ---------------------------------------------------------------- ruta A→B y posición GPS
  let currentRoute = null, routeMarkers = [], gpsMarker = null, gpsPos = null;
  const EMPTY = { type: "FeatureCollection", features: [] };
  const routeGeo = (r) => ({ type: "Feature", properties: {},
    geometry: { type: "LineString", coordinates: r.shape.map((p) => [p[1], p[0]]) } });

  function ensureRouteLayer() {
    if (!map || !map.isStyleLoaded() || map.getSource("route")) return;
    map.addSource("route", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "route-casing", type: "line", source: "route",
      layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#0b1d33", "line-width": 9, "line-opacity": 0.8 } });
    map.addLayer({ id: "route-line", type: "line", source: "route",
      layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#38bdf8", "line-width": 5 } });
    map.addSource("route-preview", { type: "geojson", data: EMPTY });
    map.addLayer({ id: "route-preview-line", type: "line", source: "route-preview",
      layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#c084fc", "line-width": 5, "line-dasharray": [1.4, 1.2] } });
  }
  function setPreview(shape) {
    if (!map || !map.getSource("route-preview")) return;
    map.getSource("route-preview").setData(shape && shape.length ? routeGeo({ shape }) : EMPTY);
    if (map.getLayer("route-line")) map.setPaintProperty("route-line", "line-opacity", shape && shape.length ? 0.3 : 1);
  }
  function setRouteVisible(v) {
    ["route-casing", "route-line"].forEach((id) => { if (map && map.getLayer(id)) map.setLayoutProperty(id, "visibility", v ? "visible" : "none"); });
  }
  function paintRoute() {
    ensureRouteLayer();
    setRouteVisible(true);
    setPreview(null);                                        // la ruta definitiva sustituye a la vista previa
    const src = map.getSource("route");
    if (src) src.setData(currentRoute ? routeGeo(currentRoute) : EMPTY);
  }
  function applyRoute(r, fit) {
    currentRoute = r && r.shape && r.shape.length ? r : null;
    whenReady(() => {
      paintRoute();
      routeMarkers.forEach((m) => m.remove());
      routeMarkers = [];
      const box = $("route-info");
      if (!currentRoute) { box.classList.add("hidden"); drawAdjust(); drawPin("a"); drawPin("b"); return; }
      [["A", currentRoute.origin, "#22c55e"], ["B", currentRoute.destination, "#ef4444"]].forEach(([t, p, c]) => {
        if (!p) return;
        const el = document.createElement("div"); el.className = "route-pin"; el.style.background = c; el.textContent = t;
        routeMarkers.push(new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(map));
      });
      ["a", "b"].forEach((k) => {                          // A y B reflejan la ruta dibujada (también si la pidió la IA)
        const p = k === "a" ? currentRoute.origin : currentRoute.destination;
        if (p && p.lat != null) { pts[k] = { lat: p.lat, lon: p.lon, name: p.label || p.name || `${p.lat}, ${p.lon}` }; $(INPUT[k]).value = pts[k].name; }
        if (pinMarkers[k]) { pinMarkers[k].remove(); pinMarkers[k] = null; }
      });
      updateRouteBtn();
      $("route-sum").textContent = `${I18N.num(currentRoute.distance_km, 1)} km · ${currentRoute.duration_text || currentRoute.duration_min + " min"}`;
      box.classList.remove("hidden");
      drawAdjust();
      if (fit) {
        const b = new maplibregl.LngLatBounds();
        currentRoute.shape.forEach((p) => b.extend([p[1], p[0]]));
        map.fitBounds(b, { padding: 70, maxZoom: 16 });
      }
    });
  }
  function applyGps(pos) {
    gpsPos = pos && pos.lat != null ? pos : null;
    $("btn-gps").classList.toggle("hidden", !gpsPos);
    whenReady(() => {
      if (!gpsPos) { if (gpsMarker) { gpsMarker.remove(); gpsMarker = null; } return; }
      if (!gpsMarker) {
        const el = document.createElement("div"); el.className = "gps-dot"; el.title = _("Mi posición (GPS)");
        gpsMarker = new maplibregl.Marker({ element: el }).setLngLat([gpsPos.lon, gpsPos.lat]).addTo(map);
      } else gpsMarker.setLngLat([gpsPos.lon, gpsPos.lat]);
    });
  }
  $("btn-gps").addEventListener("click", () => { if (gpsPos) map.flyTo({ center: [gpsPos.lon, gpsPos.lat], zoom: Math.max(map.getZoom(), 15) }); });


  // ---------------------------------------------------------------- copiar la ruta y desviarla (evitar calle / pasar por)
  let avoidList = [], viaList = [], adjMarkers = [], suppressClickUntil = 0, drag = null, ghost = null;
  const MODE_TXT = () => ({ auto: _("rt:en coche"), pedestrian: _("rt:a pie"), bicycle: _("rt:en bici") });

  function routeText(r) {
    const f = (p) => { const c = `${(+p.lat).toFixed(5)}, ${(+p.lon).toFixed(5)}`, n = p.label || p.name; return !n || /^-?\d/.test(n) ? c : `${n} (${c})`; };
    const L = [_("rt:Ruta {0}", MODE_TXT()[r.mode] || r.mode) + (r.prefer_trails ? _("rt:, prefiriendo caminos y senderos") : "") + `: ${I18N.num(r.distance_km, 1)} km · ${r.duration_text || r.duration_min + " min"}`,
      _("rt:Origen (A)") + `: ${f(r.origin)}`, _("rt:Destino (B)") + `: ${f(r.destination)}`];
    if ((r.avoid || []).length) L.push(_("Evitando las vías en: ") + r.avoid.map((p) => `${(+p.lat).toFixed(5)}, ${(+p.lon).toFixed(5)}`).join(" | "));
    if ((r.via || []).length) L.push(_("Pasando por: ") + r.via.map((p) => `${(+p.lat).toFixed(5)}, ${(+p.lon).toFixed(5)}`).join(" | "));
    if ((r.steps || []).length) {
      L.push(_("rt:Pasos") + ":");
      let n = 0;
      r.steps.forEach((s) => { if (s.km == null) L.push("   " + s.text); else L.push(`${++n}. ${s.text}${s.km ? " (" + (s.km < 1 ? Math.round(s.km * 1000) + " m" : I18N.num(s.km, 1) + " km") + ")" : ""}`); });
    }
    L.push(_("(Ruta calculada sin conexión con MCP Maps; sin tráfico en tiempo real.)"));
    return L.join("\n");
  }
  async function copyText(t) {
    try { await navigator.clipboard.writeText(t); return true; } catch (_e) { /* iframe sin permiso: plan B */ }
    try {
      const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;left:-9999px;top:0";
      document.body.appendChild(ta); ta.select(); const ok = document.execCommand("copy"); ta.remove(); if (ok) return true;
    } catch (_e) { /* sigue */ }
    window.prompt(_("Copia la ruta (Ctrl+C):"), t); return false;
  }
  // Dentro de KASAII: «💬 Añadir al chat» manda la ruta al cuadro de mensaje (kasaii:add-to-chat, máx. 300 / 20000 caracteres)
  if (IN_KASAII) $("btn-add-chat").classList.remove("hidden");
  $("btn-add-chat").addEventListener("click", () => {
    if (!currentRoute) return;
    const text = routeText(currentRoute).slice(0, 20000);
    const f = (p) => (p.label || p.name || `${(+p.lat).toFixed(4)}, ${(+p.lon).toFixed(4)}`);
    const cite = `${f(currentRoute.origin)} → ${f(currentRoute.destination)} · ${I18N.num(currentRoute.distance_km, 1)} km`.slice(0, 300);
    toParent({ type: "kasaii:add-to-chat", cite, text });
    toast(_("Ruta añadida al chat"));
  });
  $("btn-copy-route").addEventListener("click", async () => {
    if (!currentRoute) return;
    if (await copyText(routeText(currentRoute))) toast(_("Ruta copiada: pégala en el chat de la IA"));
  });

  const nearestIdx = (shape, lat, lon) => {
    let bi = 0, bd = Infinity;
    shape.forEach((q, i) => { const d = (q[0] - lat) ** 2 + ((q[1] - lon) * Math.cos(lat * Math.PI / 180)) ** 2; if (d < bd) { bd = d; bi = i; } });
    return bi;
  };
  // Un punto «pasar por» nuevo se coloca en la lista según el lugar de la ruta donde se agarró.
  function insertVia(p, grabbed) {
    const shape = currentRoute ? currentRoute.shape : [];
    const key = (q) => nearestIdx(shape, q.lat, q.lon);
    const gk = key(grabbed);
    const all = viaList.map((q) => ({ q, k: key(q) })).concat([{ q: { lat: p.lat, lon: p.lon }, k: gk }]);
    all.sort((x, y) => x.k - y.k);
    return all.map((x) => x.q);
  }
  let adjusting = false;
  async function adjustRoute(avoid, via) {
    if (adjusting) return;
    adjusting = true;
    const prevSum = $("route-sum").textContent;
    setRouteVisible(false);                                  // la ruta anterior desaparece mientras se calcula la nueva
    $("route-sum").textContent = _("⏳ Recalculando…");
    try {
      const res = await api("/api/route/adjust", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ avoid, via }) });
      if (res.ok) { applyRoute(res, false); toast(_("Ruta recalculada: {0} km · {1}", I18N.num(res.distance_km, 1), res.duration_text)); }
      else { setPreview(null); setRouteVisible(true); $("route-sum").textContent = prevSum; toast((res.error || _("No se pudo recalcular")) + _(" · se mantiene la ruta anterior"), true); }
    } catch (_e) { setPreview(null); setRouteVisible(true); $("route-sum").textContent = prevSum; toast(_("Sin conexión con el servidor"), true); }
    adjusting = false;
  }
  function drawAdjust() {
    adjMarkers.forEach((m) => m.remove()); adjMarkers = [];
    const r = currentRoute;
    avoidList = r ? (r.avoid || []).map((p) => ({ lat: p.lat, lon: p.lon })) : [];
    viaList = r ? (r.via || []).map((p) => ({ lat: p.lat, lon: p.lon })) : [];
    $("btn-clear-adj").classList.toggle("hidden", !(avoidList.length || viaList.length));
    if (!r || !map) return;
    const mk = (p, cls, label, title, onClick) => {
      const el = document.createElement("div"); el.className = "adj-pin " + cls; el.textContent = label; el.title = title;
      el.addEventListener("click", (ev) => { ev.stopPropagation(); onClick(); });
      adjMarkers.push(new maplibregl.Marker({ element: el }).setLngLat([p.lon, p.lat]).addTo(map));
    };
    avoidList.forEach((p, i) => mk(p, "avoid", "✕", _("Evitar esta vía · clic para quitarlo"), () => adjustRoute(avoidList.filter((_, j) => j !== i), viaList)));
    viaList.forEach((p, i) => mk(p, "via", String(i + 1), _("Pasar por aquí · clic para quitarlo"), () => adjustRoute(avoidList, viaList.filter((_, j) => j !== i))));
  }
  $("btn-clear-adj").addEventListener("click", () => adjustRoute([], []));

  // Arrastrar la línea de la ruta y soltarla en otro sitio = «pasar por allí».
  function dragStart(e) {
    if (!currentRoute || !map.getLayer("route-line") || (e.originalEvent && e.originalEvent.touches && e.originalEvent.touches.length > 1)) return;
    if (!onRoute(e.point)) return;
    drag = { p0: e.point, ll0: e.lngLat, last: e.lngLat, moved: false };
    map.dragPan.disable();
  }
  function dragMove(e) {
    if (!drag) {
      if (e.type === "mousemove" && map.getLayer("route-line")) map.getCanvas().classList.toggle("on-route", !!currentRoute && onRoute(e.point));
      return;
    }
    drag.last = e.lngLat;
    if (!drag.moved && Math.hypot(e.point.x - drag.p0.x, e.point.y - drag.p0.y) > 10) {
      drag.moved = true; drag.sum0 = $("route-sum").textContent;
      const el = document.createElement("div"); el.className = "adj-pin ghost"; el.textContent = "↔";
      ghost = new maplibregl.Marker({ element: el }).setLngLat(e.lngLat).addTo(map);
      closeCtx();
    }
    if (ghost) ghost.setLngLat(e.lngLat);
    if (drag.moved) { drag.pending = e.lngLat; if (!drag.busy) runPreview(drag); }
  }
  // Vista previa en vivo: calcula la ruta con el punto donde está el cursor (una petición cada vez; vale la última posición).
  async function runPreview(d) {
    d.busy = true;
    while (d.pending && drag === d) {
      const ll = d.pending; d.pending = null;
      const drop = { lat: ll.lat, lon: ll.lng };
      let ok = false, info = "";
      try {
        const res = await api("/api/route/preview", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ avoid: avoidList, via: insertVia(drop, { lat: d.ll0.lat, lon: d.ll0.lng }) }) });
        if (drag !== d) break;                              // ya se soltó: ese resultado no vale
        ok = !!res.ok;
        d.lastOk = ok;
        if (ok) { setPreview(res.shape); info = `${I18N.num(res.distance_km, 1)} km · ${res.duration_text}`; }
        else { setPreview(null); info = _("sin salida por aquí"); }
      } catch (_e) { break; }
      if (ghost) { ghost.getElement().classList.toggle("bad", !ok); ghost.getElement().textContent = ok ? "↔" : "✕"; }
      $("route-sum").textContent = ok ? _("Vista previa: ") + info : "⛔ " + info;
    }
    d.busy = false;
  }
  function dragEnd() {
    if (!drag) return;
    const d = drag; drag = null; map.dragPan.enable();
    if (ghost) { ghost.remove(); ghost = null; }
    if (!d.moved) return;
    if (d.sum0) $("route-sum").textContent = d.sum0;
    if (d.lastOk === false) {                               // la última vista previa no tenía salida: no se aplica
      setPreview(null); toast(_("No hay ruta pasando por ahí (vía cortada o sin conexión) · se mantiene la ruta anterior"), true); return;
    }
    suppressClickUntil = Date.now() + 300;               // el «click» que sigue a soltar no abre el menú
    const drop = { lat: d.last.lat, lon: d.last.lng };
    adjustRoute(avoidList, insertVia(drop, { lat: d.ll0.lat, lon: d.ll0.lng }));
  }

  // ---------------------------------------------------------------- menú del punto pulsado → copiar coordenadas
  let ctxPt = null;
  const ctx = $("ctx"), toastEl = $("toast");
  function toast(msg, bad) {
    toastEl.textContent = msg; toastEl.classList.toggle("bad", !!bad); toastEl.classList.remove("hidden");
    clearTimeout(toast.t); toast.t = setTimeout(() => toastEl.classList.add("hidden"), 2600);
  }
  function closeCtx() { ctx.classList.add("hidden"); ctxPt = null; }
  function onRoute(point) {
    if (!currentRoute || !map.getLayer("route-line")) return false;
    const r = 8;
    return map.queryRenderedFeatures([[point.x - r, point.y - r], [point.x + r, point.y + r]], { layers: ["route-line"] }).length > 0;
  }
  function openCtx(e) {
    if (Date.now() < suppressClickUntil) return;
    ctxPt = { lat: e.lngLat.lat, lon: e.lngLat.lng };
    const txt = `${ctxPt.lat.toFixed(5)}, ${ctxPt.lon.toFixed(5)}`;
    const on = onRoute(e.point);
    // Planificador desde el mapa: primero el origen (A); con A puesto, el destino (B); con los dos puestos, mover cualquiera
    const plan = !pts.a ? `<button data-a="setA">${_("🟢 A · Origen aquí")}</button>`
      : !pts.b ? `<button data-a="setB">${_("🔴 B · Destino aquí")}</button>`
      : `<button data-a="setA">${_("🟢 Mover A (origen) aquí")}</button><button data-a="setB">${_("🔴 Mover B (destino) aquí")}</button>`;
    ctx.innerHTML = `<div class="ctx-head">📍 ${txt}${on ? _(" · sobre la ruta") : ""}</div>
      ${plan}
      ${on ? `<button data-a="avoid">${_("🚫 Evitar esta calle")}</button><button data-a="via">${_("📍 Pasar por aquí")}</button>` : ""}
      <button data-a="copy">📋 ${_("Copiar coordenadas")}</button>
      <button data-a="close">✖ ${_("Cerrar")}</button>`;
    ctx.classList.remove("hidden");
    const box = $("map").getBoundingClientRect();
    const w = ctx.offsetWidth, h = ctx.offsetHeight;
    ctx.style.left = Math.max(4, Math.min(e.point.x, box.width - w - 4)) + "px";
    ctx.style.top = Math.max(4, Math.min(e.point.y, box.height - h - 4)) + "px";
  }
  ctx.addEventListener("click", async (ev) => {
    const a = ev.target.dataset && ev.target.dataset.a; if (!a || !ctxPt) return;
    const p = ctxPt; closeCtx();
    if (a === "setA" || a === "setB") {
      const k = a === "setA" ? "a" : "b";
      setPoint(k, { lat: p.lat, lon: p.lon, name: `${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}` }, false);
      closeResults();
      toast(k === "a" ? _("Origen (A) marcado") : _("Destino (B) marcado"));
    }
    else if (a === "avoid") adjustRoute(avoidList.concat([p]), viaList);
    else if (a === "via") adjustRoute(avoidList, insertVia(p, p));
    else if (a === "copy") {
      const t = `${p.lat.toFixed(6)}, ${p.lon.toFixed(6)}`;
      try { await navigator.clipboard.writeText(t); toast(_("Coordenadas copiadas")); }
      catch (_e) { window.prompt(_("Copia las coordenadas:"), t); }
    }
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeCtx(); closeResults(); } });

  function doReset(f) {
    f = f || { markers: true, route: true };
    closeCtx();
    if (f.markers) { applyMarkers([], false); resultsList.innerHTML = ""; resultsPanel.classList.add("hidden"); }
    if (f.route) { applyRoute(null, false); if (f.markers) clearPoints(); }
    whenReady(() => document.querySelectorAll(".maplibregl-popup").forEach((p) => p.remove()));
  }
  $("btn-reset").addEventListener("click", async () => {
    doReset();
    try { await api("/api/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); } catch (_e) {}
  });

  // ---------------------------------------------------------------- búsqueda
  const resultsPanel = $("results-panel"), resultsList = $("results-list");
  // Planificador: lo que se busca en la caja A es el origen y lo de la caja B el destino.
  const pts = { a: null, b: null };                       // {lat, lon, name}
  let pinMarkers = { a: null, b: null };
  const BOX = { a: "box-a", b: "box-b" }, INPUT = { a: "search-input", b: "search-b" };
  const PIN = { a: ["A", "#22c55e"], b: ["B", "#ef4444"] };
  const LATLON = /^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,; ]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/;
  const placeLabel = (r) => r.name + (r.municipality && r.municipality !== "not available" && r.municipality !== r.name ? ", " + r.municipality : "");

  function closeResults() { resultsPanel.classList.add("hidden"); }
  function updateRouteBtn() {
    const ok = !!(pts.a && pts.b);
    $("btn-route").disabled = !ok;
    $("btn-route").title = ok ? _("Calcular la ruta de A a B (usa el modo elegido en 🧭 Ruta)") : _("Elige A y B para calcular la ruta");
    ["a", "b"].forEach((k) => $(BOX[k]).classList.toggle("set", !!pts[k]));
  }
  function drawPin(k) {
    whenReady(() => {
      if (pinMarkers[k]) { pinMarkers[k].remove(); pinMarkers[k] = null; }
      if (!pts[k]) return;
      const el = document.createElement("div"); el.className = "route-pin"; el.style.background = PIN[k][1]; el.textContent = PIN[k][0];
      pinMarkers[k] = new maplibregl.Marker({ element: el }).setLngLat([pts[k].lon, pts[k].lat]).addTo(map);
    });
  }
  function setPoint(k, p, fly) {
    pts[k] = p;
    if (p) $(INPUT[k]).value = p.name;
    drawPin(k); updateRouteBtn();
    if (p && fly) applyView({ lat: p.lat, lon: p.lon, zoom: Math.max(map ? map.getZoom() : 0, 14) });
  }
  function clearPoints() { ["a", "b"].forEach((k) => { pts[k] = null; $(INPUT[k]).value = ""; drawPin(k); }); updateRouteBtn(); }

  async function doSearch(q, which) {
    which = which || "a";
    q = (q || "").trim();
    if (!q) return;
    const m = LATLON.exec(q);                              // coordenadas pegadas a mano (p. ej. copiadas del mapa)
    if (m && Math.abs(+m[1]) <= 90 && Math.abs(+m[2]) <= 180) {
      closeResults(); applyMarkers([], false);
      setPoint(which, { lat: +m[1], lon: +m[2], name: `${(+m[1]).toFixed(5)}, ${(+m[2]).toFixed(5)}` }, true);
      setStatus(_("{0}: coordenadas {1}", which.toUpperCase(), q));
      return;
    }
    if (/^(gps|mi posici[oó]n|aqu[ií])$/i.test(q) && gpsPos) {
      closeResults(); setPoint(which, { lat: gpsPos.lat, lon: gpsPos.lon, name: _("Mi posición (GPS)") }, true); return;
    }
    setStatus(_("Buscando…"));
    try {
      const data = await api(`/api/search?q=${encodeURIComponent(q)}&limit=15`);
      showResults(data.results || [], which);
      setStatus(_("{0} resultados", data.count || 0));
    } catch (e) { setStatus(_("Error de búsqueda (¿servidor activo?)")); }
  }
  function showResults(results, which) {
    which = which || "a";
    resultsList.innerHTML = "";
    $("results-title").textContent = which === "a" ? _("Resultados · elige el origen (A)") : _("Resultados · elige el destino (B)");
    applyMarkers(results, true);
    if (!results.length) { resultsPanel.classList.add("hidden"); toast(_("No se ha encontrado nada con ese nombre"), true); return; }
    resultsPanel.classList.remove("hidden");
    results.forEach((r) => {
      const li = document.createElement("li");
      li.innerHTML = `<strong>${esc(r.name)}</strong><span class="type">${esc(r.type)}${r.municipality && r.municipality !== "not available" ? " · " + esc(r.municipality) : ""}${r.province && r.province !== "not available" ? " (" + esc(r.province) + ")" : ""}${r.postcode && r.postcode !== "not available" ? " · CP " + esc(r.postcode) : ""}</span>`;
      li.addEventListener("click", () => {                 // elegir = fijar A o B, limpiar los marcadores de la búsqueda y cerrar
        applyMarkers([], false); closeResults();
        setPoint(which, { lat: r.lat, lon: r.lon, name: placeLabel(r) }, true);
      });
      resultsList.appendChild(li);
    });
  }
  $("results-close").addEventListener("click", closeResults);
  ["a", "b"].forEach((k) => {
    const inp = $(INPUT[k]);
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(inp.value, k); });
    inp.addEventListener("input", () => { if (pts[k]) { pts[k] = null; drawPin(k); updateRouteBtn(); } });   // si cambia el texto, el punto ya no vale
  });
  $("search-btn").addEventListener("click", () => doSearch($("search-input").value, "a"));
  $("search-b-btn").addEventListener("click", () => doSearch($("search-b").value, "b"));

  $("btn-route").addEventListener("click", async () => {
    if (!pts.a || !pts.b) return;
    const btn = $("btn-route"); btn.disabled = true; btn.textContent = _("⏳ Calculando…");
    closeResults(); closeCtx(); setStatus(_("Calculando la ruta…"));
    try {
      const res = await api("/api/route", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ origin: { lat: pts.a.lat, lon: pts.a.lon, name: pts.a.name },
                               destination: { lat: pts.b.lat, lon: pts.b.lon, name: pts.b.name }, show: true }) });
      if (res.ok) { applyMarkers([], false); applyRoute(res, true); setStatus(_("Ruta A→B: {0} km · {1}", I18N.num(res.distance_km, 1), res.duration_text)); }
      else { toast(res.error || _("No se pudo calcular la ruta"), true); setStatus(_("Sin ruta")); }
    } catch (_e) { toast(_("Sin conexión con el servidor"), true); }
    btn.textContent = _("🧭 Calcular ruta"); updateRouteBtn();
  });

  // ---------------------------------------------------------------- mapas / descargas
  const sidebar = $("sidebar");
  $("btn-maps").addEventListener("click", () => { sidebar.classList.toggle("hidden"); if (!sidebar.classList.contains("hidden")) { loadMaps(); loadContinents(); } });
  $("sidebar-close").addEventListener("click", () => sidebar.classList.add("hidden"));

  async function loadMaps() {
    const list = $("maps-list");
    try {
      const d = await api("/api/maps");
      if (!d.installed.length) { list.innerHTML = `<p class='muted'>${_("Ningún mapa descargado aún.")}</p>`; return; }
      list.innerHTML = "";
      d.installed.forEach((m) => {
        const div = document.createElement("div");
        div.className = "map-item";
        const size = m.size_bytes ? I18N.num(m.size_bytes / 1e6, 0) + " MB" : "?";
        div.innerHTML = `<div><div>${esc(m.name || m.id)} ${d.active === m.id ? `<span class='badge'>${_("activo")}</span>` : ""}</div>
          <div class="meta">${esc(m.region || "")} · ${size} · ${m.has_tiles ? "✓ tiles" : "no tiles"}</div></div>
          <div class="btns"></div>`;
        const btns = div.querySelector(".btns");
        if (d.active !== m.id) {
          const a = document.createElement("button"); a.textContent = _("Activar"); a.className = "ok";
          a.onclick = async () => { await api(`/api/maps/${encodeURIComponent(m.id)}/activate`, { method: "POST" }); loadMaps(); };
          btns.appendChild(a);
        }
        const del = document.createElement("button"); del.textContent = _("Borrar");
        del.onclick = async () => {
          if (!confirm(_("¿Borrar el mapa \"{0}\"?", m.id))) return;
          const r = await api(`/api/maps/${encodeURIComponent(m.id)}`, { method: "DELETE" });
          if (r.ok) { setStatus(_("Mapa {0} eliminado", m.id)); loadMaps(); reloadMapSource(); } else alert(r.error || _("Error al borrar"));
        };
        btns.appendChild(del);
        list.appendChild(div);
      });
    } catch (e) { list.innerHTML = "<p class='muted'>No se pudo cargar la lista</p>"; }
  }

  const selC = $("sel-continent"), selS = $("sel-state"), btnD = $("btn-download");
  const fill = (sel, items, ph) => {
    sel.innerHTML = `<option value="">${ph}</option>` + items.map((i) => `<option value="${esc(i.id)}" data-children="${i.has_children ? 1 : 0}">${esc(i.name)}</option>`).join("");
  };
  const subBox = $("dl-sub"), hint = $("dl-hint");
  // Lo que se descargará: la región más concreta elegida (Estado → región → subregión…).
  function chosen() {
    const all = [selS, ...subBox.querySelectorAll("select")];
    for (let i = all.length - 1; i >= 0; i--) {
      const o = all[i].selectedOptions[0];
      if (all[i].value) return { id: all[i].value, name: o.textContent, hasChildren: o.dataset.children === "1" };
    }
    return null;
  }
  function refreshDl() {
    const c = chosen();
    btnD.disabled = !c;
    hint.classList.toggle("hidden", !(c && c.hasChildren));
    if (c && c.hasChildren) hint.textContent = _("Si no eliges una región, se descargará todo «{0}», que puede ocupar varios GB.", c.name);
  }
  async function addLevel(parentId) {
    const d = await api(`/api/geofabrik/tree?parent=${encodeURIComponent(parentId)}`);
    if (!d.items || !d.items.length) return;
    const lab = document.createElement("label"), sp = document.createElement("span"), sel = document.createElement("select");
    sp.textContent = _("Región (opcional)");
    fill(sel, d.items, "— " + _("todo") + " —");
    lab.append(sp, document.createTextNode(" "), sel); subBox.appendChild(lab);
    sel.addEventListener("change", async () => {
      while (lab.nextSibling) lab.nextSibling.remove();               // se quitan los niveles de debajo
      if (sel.value && sel.selectedOptions[0].dataset.children === "1") await addLevel(sel.value);
      refreshDl();
    });
  }
  async function loadContinents() {
    if (selC.options.length > 1) return;
    try {
      const d = await api("/api/geofabrik/tree");
      if (d.ok === false) throw new Error(d.error);
      fill(selC, d.items, "— " + _("Elige…") + " —");
    } catch (e) { $("download-status").textContent = _("Sin índice Geofabrik (conéctate una vez a Internet)."); }
  }
  selC.addEventListener("change", async () => {
    selS.disabled = true; fill(selS, [], "— " + _("Elige…") + " —"); subBox.innerHTML = ""; refreshDl();
    if (!selC.value) return;
    const d = await api(`/api/geofabrik/tree?parent=${encodeURIComponent(selC.value)}`);
    const items = d.items.length ? d.items : [{ id: selC.value, name: selC.selectedOptions[0].textContent }];
    fill(selS, items, "— " + _("Elige…") + " —"); selS.disabled = false;
  });
  selS.addEventListener("change", async () => {
    subBox.innerHTML = "";
    if (selS.value && selS.selectedOptions[0].dataset.children === "1") await addLevel(selS.value);
    refreshDl();
  });

  let pollTimer = null;
  btnD.addEventListener("click", async () => {
    const out = $("download-status"), c = chosen();
    if (!c) return;
    if (c.hasChildren && !confirm(_("Vas a descargar todo «{0}», que puede ocupar varios GB. ¿Continuar?", c.name))) return;
    out.textContent = _("Iniciando descarga…");
    const r = await api("/api/maps/download", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ region: c.id, province: $("in-province").value.trim(), city: $("in-city").value.trim() }),
    });
    if (!r.ok) { out.textContent = r.error || _("Error"); return; }
    clearInterval(pollTimer);
    pollTimer = setInterval(() => pollStatus(r.id), 1500);
  });
  async function pollStatus(id) {
    const out = $("download-status");
    const st = await api(`/api/maps/status?id=${encodeURIComponent(id)}`);
    renderDownload(out, id, st);
    if (st.status === "done" || st.status === "error") clearInterval(pollTimer);
  }
  function renderDownload(out, id, st) {
    if (st.status === "done") {
      out.textContent = _("✓ {0} listo ({1} MB)", id, I18N.num((st.size_bytes || 0) / 1e6, 0));
      loadMaps(); reloadMapSource(); setStatus(_("Mapa descargado"));
    } else if (st.status === "error") out.textContent = _("Error: {0}", st.error || _("desconocido"));
    else out.innerHTML = `${esc(id)} · ${esc(st.stage || "")} ${st.progress || 0}%<div class="progress"><div class="bar" style="width:${st.progress || 0}%"></div></div>`;
  }

  // ---------------------------------------------------------------- tiempo real (MCP → visor)
  function connectEvents() {
    const es = new EventSource(API + "/api/events");
    es.addEventListener("state", (e) => {
      const s = JSON.parse(e.data);
      applyMarkers(s.markers || [], false);
      if (s.view) applyView(s.view);
      applyRoute(s.route, false);
      applyGps(s.gps);
      applyPrefs(s.prefs);
      applyLayers(s.layers || []);
    });
    es.addEventListener("layers", (e) => applyLayers(JSON.parse(e.data).layers || []));
    es.addEventListener("prefs", (e) => applyPrefs(JSON.parse(e.data).prefs));
    es.addEventListener("reset", (e) => doReset(JSON.parse(e.data)));
    es.addEventListener("view", (e) => applyView(JSON.parse(e.data).view));
    es.addEventListener("markers", (e) => { const d = JSON.parse(e.data); applyMarkers(d.markers, d.fit); });
    es.addEventListener("route", (e) => {
      const r = JSON.parse(e.data).route, c = currentRoute;
      const same = r && c && r.origin && c.origin && r.destination && c.destination &&
        r.origin.lat === c.origin.lat && r.origin.lon === c.origin.lon &&
        r.destination.lat === c.destination.lat && r.destination.lon === c.destination.lon;
      applyRoute(r, !same);                                // al desviar o cambiar de modo el mapa no salta
    });
    es.addEventListener("gps", (e) => applyGps(JSON.parse(e.data).gps));
    es.addEventListener("map_installed", () => reloadMapSource());
    es.addEventListener("download", (e) => {
      const d = JSON.parse(e.data); const id = Object.keys(d)[0];
      if (id) renderDownload($("download-status"), id, d[id]);
    });
    es.onerror = () => setStatus(_("Reconectando con el servidor…"));
    es.onopen = () => setStatus(_("Listo · conectado al servidor MCP"));
  }

  // ---------------------------------------------------------------- puente postMessage (Maple embebiendo el visor en un iframe)
  function post(type, data) {
    if (window.parent !== window) window.parent.postMessage({ source: "mcp-maps", type, ...data }, "*");
  }
  window.addEventListener("message", (e) => {
    const m = e.data;
    if (!m || typeof m !== "object" || typeof m.type !== "string" || !m.type.startsWith("mcp-maps:")) return;
    if (m.type === "mcp-maps:setView") applyView(m);
    else if (m.type === "mcp-maps:setMarkers") applyMarkers(m.markers || [], m.fit !== false);
    else if (m.type === "mcp-maps:search") doSearch(String(m.query || ""));
  });

  initMap().then(() => { connectEvents(); post("ready", {}); }).catch((e) => {
    console.error(e); setStatus(_("No se pudo contactar con el servidor"));
  });
})();

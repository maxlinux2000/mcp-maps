# MCP Maps – servidor local de mapas para IA (100 % offline)

Servidor MCP (HTTP) + visor de mapas + API REST, empaquetado como plugin de la tienda de KASAII (Linux, macOS, Windows; es/en/fr/it).
Una vez descargado el mapa **no necesita Internet**: teselas, búsqueda y visor salen del disco.

## Plugin de la tienda de KASAII

Este servidor se instala desde la «tienda» de KASAII (ficha `kasaii.json`, icono `assets/icon.svg`; versión = etiqueta git `v1.2.2`).
KASAII lanza el instalador, no el usuario:

| Sistema | Comando que ejecuta KASAII |
|---------|----------------------------|
| Linux y macOS | `install.sh --home <carpeta> --no-service -y` |
| Windows | `powershell -ExecutionPolicy Bypass -File install.ps1 -Home <carpeta> -NoService` (también vale `install.bat`) |

**Sin sudo, sin preguntas, sin navegador, sin pausas.** Solo necesita `python3` ≥ 3.9. El instalador:
copia el programa a la carpeta destino (por defecto `$IA_DIR/MCP/maps`; manda `--home`, luego `KASAII_TARGET`) → quita servicios antiguos →
crea `.venv` (si el Python del sistema no puede, descarga uno propio con micromamba/conda-forge) → instala las librerías de Python (solo `aiohttp` es obligatoria; `shapely`, `pyserial`, `pynmea2` y `pyvalhalla` son opcionales y se instalan una a una **solo como ruedas ya compiladas**: en un Mac con Intel `pyvalhalla` no existe, así que no hay rutas pero todo lo demás funciona) → escribe `mcp-maps.env` y `mcp.json` (puertos libres) → **no arranca nada y no descarga mapas** (instalación ligera).
Es **reinstalable encima**: conserva `data/`, `mcp.json` (incluido `enabled`), `mcp-maps.env` (token), `.venv` y `.tools`.
Termina con código 0 solo si todo fue bien; si falla, el último mensaje dice por qué. Mensajes en `KASAII_LANG` (es, en, fr, it; si no, inglés).
No toca `.kasaii-installed.json`. Opciones propias: `--service` (servicio de usuario, para usarlo sin KASAII), `--uninstall`.

### Configuración inicial (`setup_url`)

Mientras no se haya elegido mapa, el servidor publica en `mcp.json` → `"setup_url": "http://127.0.0.1:<webui>/setup"`. KASAII muestra esa
página al usuario (sirve también dentro de un iframe: `?embed=kasaii&theme=dark|light&lang=xx`). Ahí:
1. continente → país → región (opcional) → provincia/ciudad (solo centran el mapa);
2. **Descargar e instalar** con barra de progreso real en la descarga (reanudable, MD5) y por fases en el indexado;
3. **Crear grafo de rutas** (opcional): avisa antes del espacio (estimación ≈ 1,5 × el PBF, no medida), disco libre, tiempo y RAM; barra de progreso *estimada*;
4. **Terminar configuración**: quita `setup_url` de `mcp.json` (escritura atómica). También se quita si un mapa se pide por el chat (`download_map`)
   o si al arrancar ya hay un mapa instalado.

Hasta entonces el servidor ya arranca y responde (sin mapa, las tools lo dicen). La página solo atiende `Host` locales y, en los POST, `Origin` local.

### Herramientas externas (sin sudo, siempre en la configuración inicial)

El instalador **no descarga nada grande**. Las herramientas se bajan en `/setup`, donde se pueden reintentar si falla la red; todo con versión fija y sha256 (`tools.json`):
- `osmium-tool`: **obligatorio** (sin él no se indexa ningún mapa; el botón de descarga del mapa queda bloqueado hasta tenerlo). Se instala en `.tools/` con un `micromamba` fijado (2.10.0-0, sha256) desde conda-forge (`osmium-tool=1.19.1`).
- `tilemaker`: opcional (dibuja el fondo del mapa). Windows: la release oficial v3.0.0. Linux y macOS: binarios que compila `.github/workflows/build-tilemaker.yml` en una release aparte
  (`tilemaker-3.2.0-r2`); hasta que existan y sus hashes estén en `tools.json`, no se descarga nada (aviso «Instalar» de KASAII o `apt`/`brew`). Sin él todo funciona salvo el fondo; con él instalado aparece «Reprocesar el mapa».
- Orden de publicación: 1) etiqueta `tilemaker-3.2.0-r2` (compila) → 2) hashes en `tools.json` → 3) etiqueta `v1.2.2`.

### Idiomas (es, en, fr, it)

- Servidor: `KASAII_LANG` al arrancar; por llamada MCP/API manda `X-Kasaii-Lang`, luego `Accept-Language` (y `?lang=` en la web). Los textos que ve el usuario
  (errores, avisos, GPS, rutas) salen en ese idioma; las descripciones de las tools para el modelo siguen en inglés.
- `mcp.json`: `display_name` y `description` son tablas `{es,en,fr,it}`; `icon` es un emoji.
- Visor y `/setup`: `?lang=xx` o `postMessage({type:'kasaii:lang', lang})`; sin nada, el idioma del navegador. Tema: `?theme=` o `kasaii:theme`.
- Dentro de KASAII (`?embed=kasaii`) el visor muestra «💬 Añadir al chat» y envía `kasaii:add-to-chat` (`{cite ≤ 300, text ≤ 20000}`) con la ruta.

## Arranque (contrato KASAII)

No hay servicios. KASAII ejecuta `start-mcp-maps.sh` / `start-mcp-maps.bat` en primer plano. El servidor abre los puertos
y **después** escribe `mcp.json` de forma atómica (conserva `enabled` y claves desconocidas). Log por stdout/stderr.
SIGTERM/Ctrl-C cierran limpio (en Windows tolera `taskkill /T /F`). Instancia única: si ya hay una, sale con código 3.
Configuración secreta en `mcp-maps.env` (p. ej. `MCP_MAPS_TOKEN` para exigir bearer token; `/health` queda exento).

## Puertos

Valores por defecto; los reales están en `mcp.json` (`port`, `url`, `webui_port`, `webui_url`).
Si al arrancar están ocupados, el servidor busca otro par libre y actualiza `mcp.json`.

| Servicio           | Puerto (por defecto) | URL                          |
|--------------------|----------------------|------------------------------|
| MCP (JSON-RPC)     | 10008                | http://127.0.0.1:10008/mcp   |
| WebUI + API REST   | 10009                | http://127.0.0.1:10009       |

## Configuración: `mcp.json`

Mismo formato que el resto de servidores MCP (`name`, `transport: "streamable-http"`, `port`, `path`, `url`, `auth`…)
más: `routing_dir`, `index_routing`, `gps_enabled`, `gps_port` ("auto"), `gps_baud` (0=auto), `gps_probe_all_ports`, `webui_port`, `webui_url`, `geofabrik_mirror`, `cors_origins`, `keep_pbf`, `build_tiles`, `max_search_results`.

## Tools MCP

| Tool | Para qué |
|------|----------|
| `search_places(query, limit?, kind?)` | Lugares, POIs y **calles**. Sintaxis: `nombre` · `nombre, localidad` · `nombre localidad`. `kind`: any/place/poi/street |
| `search_address(street, locality, number?)` | Calle en una localidad. El número se devuelve pero **no es buscable** |
| `get_place_details(osm_id)` | Detalles de un resultado (tags, niveles administrativos) |
| `list_installed_maps()` | Mapas instalados y activo |
| `list_geofabrik_regions(parent?)` | Continentes / Estados disponibles (offline con la caché) |
| `download_map(region, province?, city?)` | Descarga e instala un Estado (`region` = id Geofabrik, ej. `spain`) |
| `get_download_status(id?)` | Progreso de descargas |
| `show_on_map(query` o `place_ids, limit?, zoom?)` | Pone marcadores y encuadra el visor **en vivo** |
| `set_map_view(lat, lon, zoom` o `bbox)` | Mueve el visor |
| `add_map_markers(markers, replace?)` / `clear_map_markers()` | Marcadores arbitrarios |
| `get_map_state()` | Vista y marcadores actuales |
| `route(origin, destination, mode?)` | Ruta A→B **offline** (Valhalla). Puntos: nombre, `"lat,lon"`, id de lugar o `"gps"`. `mode`: auto/walk/bike. Dibuja la ruta en el visor |
| `clear_route()` | Quita la ruta del visor |
| `describe_point(lat, lon)` | Describe unas coordenadas (municipio, provincia, CP, calle y lugar más cercanos). Para cuando el usuario pega coordenadas copiadas del mapa |
| `reset_map()` | Limpia marcadores, ruta y punto marcado. `show_on_map` y `route` ya sustituyen lo anterior |
| `gps_status()` / `gps_position()` / `gps_rescan()` | Receptor GPS/GNSS USB: estado, posición con municipio/calle cercana, nueva búsqueda |

## Visor: copiar coordenadas y limpiar

Al pulsar (o clic derecho / pulsación larga) en el mapa sale un menú con **Copiar coordenadas** (el usuario las pega a mano en el chat y la IA
usa `describe_point` o `show_on_map(lat, lon)`). El botón **🧹 Limpiar** (arriba a la izquierda) borra marcadores y ruta; API: `POST /api/reset`.

## Rutas offline

Motor: `pyvalhalla` (wheels Linux/macOS/Windows). El grafo se construye **una vez** desde el PBF con el botón «Crear grafo de rutas» de la página de configuración (o `index_routing: true` y reprocesar: `POST /api/maps/<id>/reprocess`). Es **opcional y está desactivado por defecto**: en países grandes (España) puede tardar horas y ocupar varios GB de disco y RAM. Sin grafo, `route` lo explica.

## GPS / GLONASS / Galileo

Librerías: `pyserial` (enumera puertos y chips USB conocidos) y `pynmea2`. Detección pasiva de NMEA con checksum (no envía nada al dispositivo). Constelaciones por talker (GP=GPS, GL=GLONASS, GA=Galileo, GB/BD=BeiDou, GQ=QZSS). Linux: el usuario debe estar en el grupo `dialout`; ModemManager o gpsd pueden retener el puerto. API: `GET /api/gps`, `POST /api/gps/rescan`; el visor pinta el punto azul.


## Qué devuelve cada resultado

`id, name, category (place|poi|street), type, lat, lon, municipality, province, region, postcode, postcode_source, housenumber`.
Lo que no se sabe vale siempre `"not available"` (también `housenumber`: **los números de portal no están indexados**).

- **municipality / province / region**: se calculan por punto-en-polígono con los límites administrativos del propio PBF
  (niveles OSM 8 / 6 / 4; en otros países el significado de cada nivel puede variar).
- **postcode**: de la etiqueta del propio objeto → si no, del área postal → si no, de las direcciones cercanas
  (< 700 m, **aproximado**; `postcode_source` lo indica).
- Rutas, distancias y posiciones exactas de un número: se delegan en otro programa.

Al conectarse, el servidor envía al modelo unas **instrucciones** (campo `instructions` de `initialize`) con la sintaxis,
qué datos existen y qué no, y la regla de no inventar nada.

## API REST para KASAII (puerto `webui_port`, 10009 por defecto)

El MCP y la WebUI viven en el mismo proceso: lo que hace una tool MCP llega al visor por SSE.

```
GET    /api/config            mapa activo, centro inicial, bounds, tiles_url
GET    /api/state             vista + marcadores actuales
GET    /api/events            SSE: state | view | markers | map_installed | download
POST   /api/view              {lat,lon,zoom} | {bbox:[w,s,e,n]} | {place_id}
POST   /api/markers           {markers:[{lat,lon,name,description}], replace:true, fit:true}
DELETE /api/markers
GET    /api/search?q=&limit=  ·  GET /api/place/{id}  ·  GET /api/labels?bbox=w,s,e,n&zoom=z
GET    /api/maps              POST /api/maps/download {region, province?, city?}
DELETE /api/maps/{id}         POST /api/maps/{id}/activate    POST /api/maps/{id}/reprocess    GET /api/maps/status?id=
GET    /api/geofabrik/tree?parent=     POST /api/geofabrik/refresh
GET    /tiles/{map_id}/{z}/{x}/{y}.pbf
```

### Integrar el visor en KASAII

- **iframe**: `<iframe src="<webui_url>/?embed=kasaii&theme=dark&lang=es">` (`embed=1` sigue valiendo). El visor se suscribe solo a `/api/events`,
  así que cualquier tool MCP que mueva el mapa se refleja sin código extra en KASAII.
- **postMessage** (opcional): `{type:"mcp-maps:setView", lat, lon, zoom}`, `{type:"mcp-maps:setMarkers", markers:[…]}`,
  `{type:"mcp-maps:search", query}`. El visor avisa con `{source:"mcp-maps", type:"ready"|"click"}`.
- **Visor propio**: consume `/api/config` + `/tiles/…` (vector tiles MVT, capas `landuse, water, waterway, coastline,
  transportation, building, boundary`) y suscríbete a `/api/events`.
- **CORS**: añade el origen de KASAII a `cors_origins` en `mcp.json` (admite comodines, p. ej. `http://localhost:3000`).
  El endpoint `/mcp` rechaza orígenes no permitidos (protección DNS-rebinding).

## Ejemplo curl

```bash
curl -s -X POST http://127.0.0.1:10008/mcp -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"show_on_map","arguments":{"query":"mercado central, valencia"}}}'
```

## Servicio (opcional)

Por defecto no se instala ninguno; KASAII gestiona el proceso (`kasaii mcp list/start/stop`). Solo con `--service`.

## Estructura

```
mcp-maps/
├── kasaii.json  assets/icon.svg   (ficha de la tienda)
├── install.sh  install.ps1  install.bat  install.py
├── start-mcp-maps.sh  start-mcp-maps.bat  mcp.json  mcp-maps.env  requirements.txt
├── data/            pbf/  db/places.db  tiles/*.mbtiles  maps_index.json  geofabrik_index.json
├── server/          geofabrik.py  map_manager.py  osm_engine.py  routing.py  gps.py  config.py  i18n.py  setup_routes.py
│                    viewer_state.py  webui_server.py  mcp_server.py  tilemaker/{config.json,process.lua}
└── webui/           index.html  app.js  i18n.js  style.css  setup.html  vendor/maplibre-gl.*   (sin CDN)
```

## Notas

- Índices extra (se crean una vez y se omiten si el PBF no cambió): `streets`, `admin`, `postcodes`. Se pueden desactivar con
  `index_streets`, `index_admin`, `index_postcodes` en `mcp.json`. Necesitan `shapely` (se instala en el venv). En España el
  primer procesado es largo (varios minutos extra por capa y algo de disco temporal).
- Geofabrik publica extractos por Estado y, en algunos países, por región (no por provincia/ciudad). Por eso la
  provincia y la ciudad solo centran la vista.
- Estados grandes (p. ej. España ≈ 1,2 GB, EE. UU. mucho más) tardan en procesarse; la descarga y el procesado se
  hacen una sola vez.
- Las **calles llevan nombre** (capa `road_name` de las teselas + fuentes Noto Sans incluidas en `webui/fonts/`, sin CDN):
  autopistas y carreteras principales desde zoom ~9-10, calles residenciales desde ~13. Las vías de servicio, caminos y
  senderos no se rotulan. Los nombres de poblaciones y barrios se pintan desde la base de datos local.
- Si cambias `server/tilemaker/*`, las teselas se regeneran solas la próxima vez que proceses el mapa (se compara un hash del perfil).
  Sin volver a descargar: `curl -X POST http://127.0.0.1:<webui_port>/api/maps/<id>/reprocess` o repetir el instalador.
- La costa es una línea; no hay relleno de océano porque eso requiere un shapefile de ~700 MB.
- **Modelos locales pequeños**: las tools toleran errores típicos (argumentos inventados se ignoran y se avisa; números como texto se convierten;
  `show_on_map` acepta `query`, `place_ids` o `lat`+`lon`, y si los ids no son válidos usa el texto). Las respuestas de éxito indican
  «ya lo ve en el panel del mapa» y los errores dicen el siguiente paso, para evitar bucles de reintentos.
- **Caminos de tierra y senderos**: el índice de calles incluye también las vías **con nombre** de tipo `track`, `path`, `footway`, `cycleway` y
  `bridleway` (cada resultado trae `road_kind`). Las vías sin nombre no se buscan (sí se dibujan y se usan en rutas). El firme (asfalto/tierra)
  no se guarda. `route(..., mode="pedestrian"|"bicycle", prefer_trails=true)` prefiere caminos y senderos. Los mapas ya instalados se
  reindexan al reprocesarlos (la capa se llama ahora `streets2`).
- **Leyenda de capas**: botón «🗂 Capas» en el visor (desplegable) para activar/desactivar carreteras asfaltadas, vías de servicio, pistas de tierra,
  senderos, carril bici, ferrocarril, nombres de calles y de poblaciones, edificios, zonas verdes, agua y límites. Se hace en el navegador
  (no regenera teselas) y se recuerda la elección. Los carriles bici que en OpenStreetMap van pintados en la propia calzada (`cycleway=lane`)
  no son una vía aparte y no salen en esa capa.
- **Opciones de ruta en el visor** («🧭 Ruta»): selector de modo (coche / a pie / bici) e interruptor «Preferir caminos y senderos» (solo a pie o en bici).
  Al cambiarlos se **recalcula la ruta dibujada** al momento. Si la IA llama a `route` sin `mode` / `prefer_trails`, usa lo que el usuario tiene
  elegido; si los indica ella, el visor se actualiza para mostrarlo. API: `GET/POST /api/route/prefs`. Las capas de la leyenda solo afectan al dibujo, no al cálculo.
- **Planificador A → B en el visor** (tarjeta flotante sobre el mapa, visible también en modo embebido `?embed=1`): la caja **A** (origen) y la caja **B** (destino) buscan localidades, calles o lugares (también acepta coordenadas
  pegadas, p. ej. las copiadas con el menú del mapa, o «gps»). Al elegir un resultado se fija el punto, se cierra la lista y aparece su pin; con A y B
  fijados, **🧭 Calcular ruta** usa el modo y la opción de caminos del panel «🧭 Ruta». Si la IA dibuja una ruta, A y B se rellenan solos.
  La lista de resultados se cierra con ✕ o con Esc.
- **Copiar la ruta**: el botón «📋 Copiar ruta» (junto a los km y minutos) copia un texto con modo, distancia, origen, destino, desvíos y los pasos para
  pegarlo en el chat de la IA. **Desviar la ruta** (sin conexión, Valhalla): clic sobre la línea → «🚫 Evitar esta calle» (solo ese tramo de vía) o
  «📍 Pasar por aquí»; también se puede **arrastrar la línea** y soltarla en otro sitio (= pasar por allí). Los desvíos se ven como pines (✕ rojo, 1·2·3
  morados; clic en un pin lo quita) y «↩ Quitar desvíos» los borra. API: `POST /api/route/adjust {avoid:[{lat,lon}], via:[{lat,lon}]}`.
- **Vista previa en vivo al arrastrar**: mientras se arrastra la línea, la ruta se recalcula (una petición cada vez, `POST /api/route/preview`, no guarda nada) y se
  dibuja punteada en morado; el cursor muestra `↔`, o `✕` rojo si ese punto no tiene salida (al soltar no se aplica y se conserva la ruta anterior).

## Licencia

Código: **GPL-3.0-or-later** (ver `LICENSE`). Los datos de mapa son de © OpenStreetMap contributors (ODbL) y se deben atribuir.
Se redistribuyen MapLibre GL (BSD-3) y las fuentes Noto (OFL); `osmium-tool` (GPL-3) y `tilemaker` (FTWPL) se usan como programas externos.

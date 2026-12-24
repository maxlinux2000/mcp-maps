# Componentes de terceros · Third-party components

Licencia de MCP Maps: **GPL-3.0-or-later** (ver `LICENSE`). Todo lo que sigue es de otros autores, tiene una licencia compatible con la GPL 3.0 y se lista con su origen.
MCP Maps licence: **GPL-3.0-or-later** (see `LICENSE`). Everything below is by other authors, GPL-3.0-compatible, and listed with its source.

## Incluido en el repositorio · Included in the repository

| Componente | Licencia | Origen | Dónde |
| --- | --- | --- | --- |
| MapLibre GL JS | BSD-3-Clause | https://github.com/maplibre/maplibre-gl-js | `webui/vendor/maplibre-gl.js`, `maplibre-gl.css` (licencia: `webui/vendor/maplibre-LICENSE.txt`) |
| Glifos «Noto Sans Regular» (PBF) | SIL OFL 1.1 | https://github.com/protomaps/basemaps-assets (Google Noto, generados con maplibre/font-maker) | `webui/fonts/` (licencia: `webui/fonts/LICENSE.txt`) |
| Icono de la ficha | GPL-3.0-or-later (obra propia) | este repositorio | `assets/icon.svg` |
| Perfil de tilemaker | GPL-3.0-or-later (obra propia) | este repositorio | `server/tilemaker/` |

## Librerías de Python (se instalan con pip en el `.venv`, no se redistribuyen) · Python libraries (installed with pip, not redistributed)

| Librería | Licencia | Obligatoria |
| --- | --- | --- |
| aiohttp | Apache-2.0 | sí |
| shapely | BSD-3-Clause | no (límites administrativos y códigos postales) |
| pyserial | BSD-3-Clause | no (GPS) |
| pynmea2 | MIT | no (GPS) |
| pyvalhalla (Valhalla) | MIT | no (rutas sin conexión) |

## Programas externos (se descargan en la configuración inicial, desde su origen, con versión y sha256 fijos: `tools.json`) · External programs (downloaded during initial setup)

| Programa | Licencia | Origen |
| --- | --- | --- |
| osmium-tool 1.19.1 | GPL-3.0-or-later | paquete de conda-forge (https://conda-forge.org/), instalado con micromamba |
| micromamba 2.10.0-0 | BSD-3-Clause | https://github.com/mamba-org/micromamba-releases |
| tilemaker 3.2.0 (Linux, macOS) | FTWPL | código de https://github.com/systemed/tilemaker, compilado por `.github/workflows/build-tilemaker.yml` y publicado en las releases de este repositorio (binarios estáticos) |
| tilemaker 3.0.0 (Windows) | FTWPL | release oficial https://github.com/systemed/tilemaker/releases/tag/v3.0.0 |

## Datos que se descargan en la configuración inicial · Data downloaded during initial setup

| Datos | Licencia | Origen |
| --- | --- | --- |
| Mapas (extractos `.osm.pbf`) | ODbL 1.0 · © colaboradores de OpenStreetMap | https://www.openstreetmap.org/copyright, extractos de https://download.geofabrik.de/ |


La atribución «© OpenStreetMap contributors» es obligatoria y aparece en el visor y en la página de configuración.
The attribution “© OpenStreetMap contributors” is mandatory and is shown in the viewer and on the setup page.

## Datos de prueba · Test data

`scripts/fixtures/capas/alertas-aemet-real.geojson` contiene avisos reales de AEMET (20-dic-2026), convertidos a GeoJSON, solo para las pruebas. © AEMET; uso y reproducción autorizados citando a AEMET como autora (https://www.aemet.es/es/nota_legal). MCP Maps no se conecta a AEMET.


🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# 🗺️ MCP Maps

Mapas sin conexión para tu IA local: servidor MCP, visor de mapas junto al chat y API REST, para [KASAII](https://github.com/maxlinux2000). Linux, macOS y Windows; español, inglés, francés, italiano y alemán.

## Qué hace

Una vez descargado el mapa de tu región, **no necesita Internet**: la búsqueda, las teselas y el visor salen del disco.

- Busca lugares, calles y puntos de interés (OpenStreetMap), con municipio, provincia y código postal.
- Calcula rutas A→B sin conexión (coche, a pie o en bici) y las dibuja en el visor; se pueden desviar arrastrando la línea.
- Marca A y B con el ratón (clic derecho en el mapa) o escribiendo.
- Lee un receptor GPS/GNSS USB y muestra tu posición.
- Dibuja sobre el mapa las capas de otros servidores del equipo (por ejemplo, los avisos meteorológicos de mcp-meteo) y responde «¿hay avisos en Requena?».
- Dentro de KASAII, «💬 Añadir al chat» envía la ruta al cuadro de mensaje.

Documentación ampliada (API, `mcp.json`, notas técnicas), solo en español: [docs/referencia.md](docs/referencia.md).

## Capturas

Las capturas de pantalla se añadirán en `assets/` (pendiente).

## Instalación desde la tienda de KASAII

Abre la tienda de KASAII, busca **Mapas** y pulsa «Instalar». KASAII ejecuta el instalador por ti, sin terminal, sin contraseña y sin descargar nada grande (tarda unos segundos). Después elige tu región en la configuración inicial (ver más abajo).

## Instalación a mano

Necesitas Python 3.9 o superior. El instalador no usa `sudo`, no hace preguntas y se puede ejecutar de nuevo encima de una instalación existente: conserva los mapas (`data/`), `mcp.json`, el token y la configuración.

**Linux y macOS**

```sh
bash install.sh --home ~/IA/MCP/maps --no-service -y
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Target "$env:USERPROFILE\IA\MCP\maps" -NoService
```

Después abre KASAII (arranca el servidor solo) o ejecútalo tú: `~/IA/MCP/maps/start-mcp-maps.sh` (Linux y macOS) o `start-mcp-maps.bat` (Windows). Para desinstalar: `--uninstall`.

## Configuración inicial

La primera vez, KASAII muestra la pestaña ⚙ de Mapas (también en `http://127.0.0.1:<puerto>/setup`). En ella:

1. Se instala **osmium-tool** (obligatorio para indexar el mapa) con un solo botón.
2. Eliges continente, país y región, y ves el tamaño antes de **descargar**; la descarga se puede reanudar.
3. Opcional: **crear el grafo de rutas** (rutas sin conexión; avisa del espacio y el tiempo que necesita).
4. Opcional: instalar **tilemaker** (dibuja el fondo del mapa; sin él, la búsqueda y las rutas funcionan igual).
5. **Terminar la configuración.**

Los datos del mapa son © colaboradores de OpenStreetMap (ODbL) y se descargan de Geofabrik.

## Herramientas

| Herramienta | Para qué |
| --- | --- |
| `search_places`, `search_address`, `get_place_details` | Buscar lugares, calles y direcciones; ver los detalles de un resultado |
| `describe_point` | Describir unas coordenadas (municipio, provincia, código postal, calle y lugar más cercanos) |
| `warnings_at` | Avisos meteorológicos (amarillo, naranja, rojo) que afectan a un punto o lugar, leídos de la capa de mcp-meteo |
| `show_on_map`, `set_map_view`, `add_map_markers`, `clear_map_markers`, `get_map_state`, `reset_map` | Mover el visor y poner o quitar marcadores en vivo |
| `route`, `clear_route` | Ruta A→B sin conexión (coche, a pie, bici) y quitarla del visor |
| `list_installed_maps` | Ver los mapas instalados (la IA no descarga mapas: se eligen con el botón 🗺 del visor) |
| `gps_status`, `gps_position`, `gps_rescan` | Receptor GPS/GNSS USB |

## Requisitos

- **Sistemas:** Linux, macOS y Windows, en procesadores x64 y ARM64.
- **Python:** 3.9 o superior (KASAII indica el suyo con `KASAII_PYTHON`).
- **Recursos (estimados):** 4 GB de RAM y 1 GB de disco para instalar; unos 8 GB más con un mapa grande como España.
- **Programas externos, sin permisos de administrador:** `osmium-tool` (obligatorio, se descarga en la configuración inicial) y `tilemaker` (opcional). En Windows, tilemaker necesita el «Visual C++ Redistributable» de Microsoft.
- **Rutas sin conexión:** Windows, Linux y macOS 14 o posterior con Apple Silicon. En un Mac con Intel (o macOS anterior al 14) no hay rutas; todo lo demás funciona.
- **Fondo del mapa (tilemaker):** macOS 11 o posterior en Apple Silicon y 10.15 o posterior en Intel.

## Licencia

Código bajo **GPL-3.0-or-later** (ver [LICENSE](LICENSE)). Los componentes de terceros y sus licencias están en [THIRD_PARTY.md](THIRD_PARTY.md). Los datos de mapa son © colaboradores de OpenStreetMap, con licencia ODbL: hay que citar su autoría.

# Capas de otros servidores en el mapa

Un servidor MCP de este equipo (por ejemplo **mcp-meteo**) puede hacer que MCP-Maps dibuje su información sobre el mapa,
sin que el usuario configure nada, sin puertos fijos y sin que el modelo pase datos de un servidor a otro.

## Cómo se conectan

1. El servidor publica un GeoJSON por HTTP en `127.0.0.1` (su propio puerto, el mismo que ya escribe en `mcp.json`).
2. En su `mcp.json` (que ya escribe en cada arranque, con el puerto real) añade la clave opcional `layers`:

```json
"layers": [
  {"id": "meteo-alerts", "kind": "alerts", "url": "http://127.0.0.1:10090/avisos.geojson",
   "title": {"es": "Avisos meteorológicos", "en": "Weather alerts", "fr": "Alertes météo", "it": "Allerte meteo"},
   "refresh_s": 60}
]
```

3. MCP-Maps lee cada minuto los `mcp.json` de las carpetas hermanas (`~/IA/MCP/*/mcp.json`; respeta `IA_DIR`), descarga cada
   capa, la valida y la reparte al visor. **El navegador nunca habla con el otro servidor**: pide la capa a MCP-Maps.
4. Si el otro servidor está apagado, la capa se conserva un rato marcada «datos antiguos» y después desaparece. Nunca se
   inventa nada.

| Campo | Obligatorio | Significado |
| --- | --- | --- |
| `id` | sí | `[a-z0-9._-]`, 1–48 caracteres. La clave final es `carpeta/id`. |
| `url` | sí | Solo `http(s)://127.0.0.1:<puerto>/…` (o `localhost`, `[::1]`). Debe llevar puerto. |
| `kind` | sí | `alerts` (avisos con nivel) o `geojson` (genérico). |
| `title` | no | Texto o tabla por idioma; es el nombre en la leyenda del visor. |
| `refresh_s` | no | Cada cuántos segundos repasar (15–3600; por defecto 60). |

## Formato del GeoJSON

`FeatureCollection` de hasta 5 000 elementos y 5 MB; geometrías `Point`, `LineString`, `Polygon` y sus versiones `Multi*`
(coordenadas `[lon, lat]`, WGS 84). Todo lo demás se descarta.

Campos del nivel superior (todos opcionales salvo los marcados para `alerts`):

| Campo | Para `alerts` | Significado |
| --- | --- | --- |
| `source` | recomendado | Nombre de la agencia o fuente (`AEMET`). |
| `attribution` | **sí si la licencia lo exige** | Texto de atribución; se muestra al pulsar un aviso. |
| `updated` | recomendado | Hora (ISO 8601) del último cambio de la fuente. |
| `checked` | **obligatorio** | Hora (ISO 8601, con desfase) de la última consulta **con éxito** a la fuente. Sin él, los datos se tratan como antiguos. |
| `max_age_min` | no (60) | Minutos tras `checked` pasados los cuales no se puede confirmar «sin avisos». |
| `coverage` | **obligatorio** | Lista de cajas `[oeste, sur, este, norte]` de las zonas que la fuente vigila. Sin ella un punto sin aviso nunca se da por «sin avisos». |

Propiedades de cada elemento de `kind: "alerts"`:

| Propiedad | Obligatoria | Ejemplo |
| --- | --- | --- |
| `level` | sí | `yellow` / `orange` / `red` (también `amarillo`, `naranja`, `rojo`, `1`, `2`, `3`). Otro valor = no es un aviso y se descarta. |
| `onset`, `expires` | recomendadas | ISO 8601 **con desfase** (`2026-12-21T14:00:00+01:00`). Si faltan, el aviso se considera siempre vigente. |
| `title` | recomendada | `Aviso de lluvias de nivel naranja. Litoral sur de Alicante` |
| `phenomenon` / `phenomenon_name` | recomendadas | `PR` / `Lluvias` |
| `areas` (lista) o `zone` | recomendadas | `["Litoral sur de Alicante"]` |
| `measure`, `probability`, `description` | no | `Precipitación acumulada en una hora: 40 mm` |
| `coastal` | no | `true` |
| `source` | no | Fuente de ese aviso concreto (varias agencias en una capa). |

Para `kind: "geojson"` se usan, si existen, `title`, `description`, `color` (`#rrggbb`) y `source`.

Un ejemplo real (avisos de AEMET del 20-dic-2026, con su `coverage` y `checked`) está en
`scripts/fixtures/capas/alertas-aemet-real.geojson`.

## Qué hace MCP-Maps con la capa

- **Visor:** dibuja los polígonos con su color (amarillo, naranja, rojo; el más grave encima), puntos y líneas; la leyenda
  «🗂 Capas» trae una casilla por capa; al pulsar sobre un aviso se abre una ventana con título, horario, descripción y fuente.
  Los cambios llegan por el mismo SSE de siempre, sin recargar.
- **Herramienta `warnings_at`** (punto o nombre de lugar): cruza el punto con los avisos de **todas** las capas `alerts`.

| `status` | Significado | ¿Puede decirse «no hay avisos»? |
| --- | --- | --- |
| `ok` | Una capa cubre el punto y su `checked` es reciente | Sí, si `warnings` está vacío |
| `stale` | La capa que cubre el punto es antigua, o la fuente está apagada | **No** |
| `no_data` | No hay ninguna capa `alerts` activa (mcp-meteo apagado o sin avisos publicados) | **No** |
| `outside_coverage` | El punto no está en ninguna `coverage` | **No** |
| `unknown_coverage` | La capa no declara `coverage` | **No** |

## Seguridad

- Solo direcciones de este equipo, solo `GET`, redirecciones comprobadas, 5 s de espera, máximo 5 MB y 400 000 puntos.
- El GeoJSON se **reconstruye**: solo se conservan propiedades de texto, número, booleano o lista de textos (con longitud
  limitada); el navegador pinta con `textContent`, nunca como HTML.
- Si varios servidores declaran el mismo `id`, cada uno es independiente (la clave incluye la carpeta).

## Texto propuesto para el contrato de KASAII (sección «mcp.json»)

> **`layers` (opcional).** Lista de capas que el servidor ofrece para dibujarse en el mapa de otros servidores (hoy, MCP Maps).
> Cada elemento: `id`, `url` (solo `127.0.0.1`/`localhost`, con el puerto real), `kind` (`alerts` o `geojson`), y opcionalmente
> `title` (texto o tabla por idioma) y `refresh_s`. Se escribe en cada arranque junto con la `url`, y se conserva al
> reescribir el fichero. KASAII puede ignorarla. Formato del GeoJSON: `docs/capas.md` de mcp-maps.

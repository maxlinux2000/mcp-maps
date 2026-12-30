🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# 🗺️ MCP Maps

Offline maps for your local AI: an MCP server, a map viewer next to the chat and a REST API, for [KASAII](https://github.com/maxlinux2000). Linux, macOS and Windows; Spanish, English, French, Italian and German.

## What it does

Once the map of your region is downloaded, it **needs no Internet**: search, map tiles and the viewer all come from disk.

- Searches places, streets and points of interest (OpenStreetMap), with municipality, province and postcode.
- Calculates A→B routes offline (car, on foot or by bike) and draws them in the viewer; you can reshape a route by dragging the line.
- Set A and B with the mouse (right-click on the map) or by typing.
- Reads a USB GPS/GNSS receiver and shows your position.
- Draws on the map the layers other servers on your computer offer (for example, the weather warnings from mcp-meteo) and answers “is there a warning in Requena?”.
- Inside KASAII, “💬 Add to chat” sends the route to the message box.

Extended documentation (API, `mcp.json`, technical notes), in Spanish only: [docs/referencia.md](docs/referencia.md).

## Screenshots

Screenshots will be added to `assets/` (pending).

## Installing from the KASAII store

Open the KASAII store, find **Maps** and press “Install”. KASAII runs the installer for you: no terminal, no password and no large download (it takes a few seconds). Then choose your region in the initial setup (see below).

## Manual installation

You need Python 3.9 or later. The installer does not use `sudo`, asks no questions and can be run again over an existing installation: it keeps your maps (`data/`), `mcp.json`, the token and the settings.

**Linux and macOS**

```sh
bash install.sh --home ~/IA/MCP/maps --no-service -y
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Target "$env:USERPROFILE\IA\MCP\maps" -NoService
```

Then open KASAII (it starts the server by itself) or run it yourself: `~/IA/MCP/maps/start-mcp-maps.sh` (Linux and macOS) or `start-mcp-maps.bat` (Windows). To uninstall: `--uninstall`.

## Initial setup

The first time, KASAII shows the ⚙ tab of Maps (also at `http://127.0.0.1:<port>/setup`). There:

1. **osmium-tool** (required to index the map) is installed with one button.
2. You choose continent, country and region, and see the size before you **download**; the download can be resumed.
3. Optional: **build the routing graph** (offline routes; it warns you about the space and time needed).
4. Optional: install **tilemaker** (draws the map background; without it, search and routes work just the same).
5. **Finish the setup.**

The map data is © OpenStreetMap contributors (ODbL) and is downloaded from Geofabrik.

## Tools

| Tool | What it is for |
| --- | --- |
| `search_places`, `search_address`, `get_place_details` | Search places, streets and addresses; see a result's details |
| `describe_point` | Describe a pair of coordinates (nearest municipality, province, postcode, street and place) |
| `warnings_at` | Weather warnings (yellow, orange, red) that affect a point or place, read from the mcp-meteo layer |
| `show_on_map`, `set_map_view`, `add_map_markers`, `clear_map_markers`, `get_map_state`, `reset_map` | Move the viewer and add or remove markers live |
| `route`, `clear_route` | Offline A→B route (car, on foot, bike) and remove it from the viewer |
| `list_installed_maps` | See the installed maps (the AI does not download maps: you choose them with the 🗺 button of the viewer) |
| `gps_status`, `gps_position`, `gps_rescan` | USB GPS/GNSS receiver |

## Requirements

- **Systems:** Linux, macOS and Windows, on x64 and ARM64 processors.
- **Python:** 3.9 or later (KASAII provides its own through `KASAII_PYTHON`).
- **Resources (estimated):** 4 GB of RAM and 1 GB of disk to install; about 8 GB more with a large map such as Spain.
- **External programs, no administrator rights:** `osmium-tool` (required, downloaded during the initial setup) and `tilemaker` (optional). On Windows, tilemaker needs Microsoft's “Visual C++ Redistributable”.
- **Offline routes:** Windows, Linux and macOS 14 or later on Apple Silicon. On an Intel Mac (or macOS older than 14) there are no routes; everything else works.
- **Map background (tilemaker):** macOS 11 or later on Apple Silicon and 10.15 or later on Intel.

## License

Code under **GPL-3.0-or-later** (see [LICENSE](LICENSE)). Third-party components and their licences are listed in [THIRD_PARTY.md](THIRD_PARTY.md). The map data is © OpenStreetMap contributors, under the ODbL licence: attribution is required.

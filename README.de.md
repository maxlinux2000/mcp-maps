🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# 🗺️ MCP Maps

Offline-Karten für deine lokale KI: ein MCP-Server, ein Kartenfenster neben dem Chat und eine REST-API, für [KASAII](https://github.com/maxlinux2000). Linux, macOS und Windows; Spanisch, Englisch, Französisch, Italienisch und Deutsch.

## Was es kann

Sobald die Karte deiner Region heruntergeladen ist, **braucht es kein Internet mehr**: Suche, Kacheln und Kartenfenster kommen von der Festplatte.

- Sucht Orte, Straßen und interessante Punkte (OpenStreetMap), mit Gemeinde, Provinz und Postleitzahl.
- Berechnet A→B-Routen offline (Auto, zu Fuß oder mit dem Fahrrad) und zeichnet sie im Kartenfenster; durch Ziehen der Linie lassen sie sich umleiten.
- A und B setzt du mit der Maus (Rechtsklick auf die Karte) oder durch Eintippen.
- Liest einen USB-GPS/GNSS-Empfänger und zeigt deine Position an.
- Zeichnet auf der Karte die Ebenen anderer Server auf dem Rechner (zum Beispiel die Wetterwarnungen von mcp-meteo) und beantwortet „Gibt es Warnungen in Requena?“.
- Innerhalb von KASAII sendet „💬 Zum Chat hinzufügen“ die Route in das Nachrichtenfeld.

Ausführlichere Dokumentation (API, `mcp.json`, technische Hinweise), nur auf Spanisch: [docs/referencia.md](docs/referencia.md).

## Screenshots

Die Screenshots werden in `assets/` ergänzt (ausstehend).

## Installation über den KASAII-Store

Öffne den KASAII-Store, suche **Karten** und klicke auf „Installieren“. KASAII führt das Installationsprogramm für dich aus, ohne Terminal, ohne Passwort und ohne große Downloads (es dauert nur wenige Sekunden). Danach wählst du in der Ersteinrichtung deine Region (siehe unten).

## Manuelle Installation

Du brauchst Python 3.9 oder neuer. Das Installationsprogramm verwendet kein `sudo`, stellt keine Fragen und kann erneut über eine bestehende Installation laufen: Es bewahrt die Karten (`data/`), `mcp.json`, das Token und die Konfiguration.

**Linux und macOS**

```sh
bash install.sh --home ~/IA/MCP/maps --no-service -y
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Target "$env:USERPROFILE\IA\MCP\maps" -NoService
```

Öffne danach KASAII (es startet den Server selbst) oder starte ihn von Hand: `~/IA/MCP/maps/start-mcp-maps.sh` (Linux und macOS) oder `start-mcp-maps.bat` (Windows). Zum Deinstallieren: `--uninstall`.

## Ersteinrichtung

Beim ersten Mal zeigt KASAII den Tab ⚙ von Karten (auch unter `http://127.0.0.1:<Port>/setup`). Dort:

1. Wird **osmium-tool** (zum Indizieren der Karte erforderlich) mit einer einzigen Schaltfläche installiert.
2. Wählst du Kontinent, Land und Region und siehst die Größe vor dem **Herunterladen**; der Download kann fortgesetzt werden.
3. Optional: den **Routing-Graphen erstellen** (Offline-Routen; es wird auf den benötigten Speicherplatz und die Dauer hingewiesen).
4. Optional: **tilemaker** installieren (zeichnet den Kartenhintergrund; ohne ihn funktionieren Suche und Routen genauso).
5. **Einrichtung abschließen.**

Die Kartendaten sind © OpenStreetMap-Mitwirkende (ODbL) und werden von Geofabrik heruntergeladen.

## Werkzeuge

| Werkzeug | Wofür |
| --- | --- |
| `search_places`, `search_address`, `get_place_details` | Orte, Straßen und Adressen suchen; Details eines Ergebnisses ansehen |
| `describe_point` | Koordinaten beschreiben (Gemeinde, Provinz, Postleitzahl, nächste Straße und nächster Ort) |
| `warnings_at` | Wetterwarnungen (gelb, orange, rot), die einen Punkt oder Ort betreffen, aus der Ebene von mcp-meteo gelesen |
| `show_on_map`, `set_map_view`, `add_map_markers`, `clear_map_markers`, `get_map_state`, `reset_map` | Kartenfenster live verschieben sowie Markierungen setzen oder entfernen |
| `route`, `clear_route` | A→B-Route offline (Auto, zu Fuß, Fahrrad) und Entfernen aus dem Kartenfenster |
| `list_installed_maps` | Installierte Karten ansehen (die KI lädt keine Karten herunter: Sie werden mit der Schaltfläche 🗺 des Kartenfensters gewählt) |
| `gps_status`, `gps_position`, `gps_rescan` | USB-GPS/GNSS-Empfänger |

## Voraussetzungen

- **Systeme:** Linux, macOS und Windows, auf x64- und ARM64-Prozessoren.
- **Python:** 3.9 oder neuer (KASAII gibt seines über `KASAII_PYTHON` vor).
- **Ressourcen (geschätzt):** 4 GB RAM und 1 GB Speicherplatz zur Installation; etwa 8 GB mehr bei einer großen Karte wie Spanien.
- **Externe Programme, ohne Administratorrechte:** `osmium-tool` (erforderlich, wird in der Ersteinrichtung heruntergeladen) und `tilemaker` (optional). Unter Windows benötigt tilemaker das „Visual C++ Redistributable“ von Microsoft.
- **Offline-Routen:** Windows, Linux und macOS 14 oder neuer mit Apple Silicon. Auf einem Intel-Mac (oder macOS älter als 14) gibt es keine Routen; alles andere funktioniert.
- **Kartenhintergrund (tilemaker):** macOS 11 oder neuer auf Apple Silicon und 10.15 oder neuer auf Intel.

## Lizenz

Code unter **GPL-3.0-or-later** (siehe [LICENSE](LICENSE)). Die Komponenten von Drittanbietern und ihre Lizenzen stehen in [THIRD_PARTY.md](THIRD_PARTY.md). Die Kartendaten sind © OpenStreetMap-Mitwirkende, lizenziert unter der ODbL: Die Urheber müssen genannt werden.

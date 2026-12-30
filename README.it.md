🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# 🗺️ MCP Maps

Mappe offline per la tua IA locale: un server MCP, un visualizzatore di mappe accanto alla chat e un'API REST, per [KASAII](https://github.com/maxlinux2000). Linux, macOS e Windows; spagnolo, inglese, francese, italiano e tedesco.

## Cosa fa

Una volta scaricata la mappa della tua regione, **non serve Internet**: la ricerca, le tessere e il visualizzatore arrivano dal disco.

- Cerca luoghi, strade e punti d'interesse (OpenStreetMap), con comune, provincia e codice postale.
- Calcola percorsi A→B offline (auto, a piedi o in bici) e li disegna nel visualizzatore; si possono modificare trascinando la linea.
- Imposta A e B con il mouse (clic destro sulla mappa) o scrivendo.
- Legge un ricevitore GPS/GNSS USB e mostra la tua posizione.
- Disegna sulla mappa i livelli offerti da altri server del computer (ad esempio le allerte meteo di mcp-meteo) e risponde a «c'è un'allerta a Requena?».
- In KASAII, «💬 Aggiungi alla chat» invia il percorso alla casella del messaggio.

Documentazione estesa (API, `mcp.json`, note tecniche), solo in spagnolo: [docs/referencia.md](docs/referencia.md).

## Schermate

Le schermate saranno aggiunte in `assets/` (in arrivo).

## Installazione dallo store di KASAII

Apri lo store di KASAII, cerca **Mappe** e premi «Installa». KASAII esegue l'installer per te: senza terminale, senza password e senza grandi download (pochi secondi). Poi scegli la tua regione nella configurazione iniziale (vedi sotto).

## Installazione manuale

Serve Python 3.9 o successivo. L'installer non usa `sudo`, non fa domande e si può rieseguire su un'installazione esistente: conserva le mappe (`data/`), `mcp.json`, il token e la configurazione.

**Linux e macOS**

```sh
bash install.sh --home ~/IA/MCP/maps --no-service -y
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Target "$env:USERPROFILE\IA\MCP\maps" -NoService
```

Poi apri KASAII (avvia il server da solo) oppure eseguilo tu: `~/IA/MCP/maps/start-mcp-maps.sh` (Linux e macOS) o `start-mcp-maps.bat` (Windows). Per disinstallare: `--uninstall`.

## Configurazione iniziale

La prima volta KASAII mostra la scheda ⚙ di Mappe (anche su `http://127.0.0.1:<porta>/setup`). Lì:

1. Installi **osmium-tool** (necessario per indicizzare la mappa) con un solo pulsante.
2. Scegli continente, paese e regione e vedi la dimensione prima di **scaricare**; il download si può riprendere.
3. Facoltativo: **crea il grafo dei percorsi** (percorsi offline; segnala lo spazio e il tempo necessari).
4. Facoltativo: installa **tilemaker** (disegna lo sfondo della mappa; senza, ricerca e percorsi funzionano comunque).
5. **Termina la configurazione.**

I dati della mappa sono © i collaboratori di OpenStreetMap (ODbL) e vengono scaricati da Geofabrik.

## Strumenti

| Strumento | A cosa serve |
| --- | --- |
| `search_places`, `search_address`, `get_place_details` | Cercare luoghi, strade e indirizzi; vedere i dettagli di un risultato |
| `describe_point` | Descrivere delle coordinate (comune, provincia, codice postale, strada e luogo più vicini) |
| `warnings_at` | Allerte meteo (gialla, arancione, rossa) che riguardano un punto o un luogo, lette dal livello di mcp-meteo |
| `show_on_map`, `set_map_view`, `add_map_markers`, `clear_map_markers`, `get_map_state`, `reset_map` | Spostare il visualizzatore e aggiungere o togliere segnaposto in diretta |
| `route`, `clear_route` | Percorso A→B offline (auto, a piedi, bici) e rimuoverlo dal visualizzatore |
| `list_installed_maps` | Vedere le mappe installate (l'IA non scarica mappe: si scelgono con il pulsante 🗺 del visualizzatore) |
| `gps_status`, `gps_position`, `gps_rescan` | Ricevitore GPS/GNSS USB |

## Requisiti

- **Sistemi:** Linux, macOS e Windows, su processori x64 e ARM64.
- **Python:** 3.9 o successivo (KASAII fornisce il suo con `KASAII_PYTHON`).
- **Risorse (stimate):** 4 GB di RAM e 1 GB di disco per l'installazione; circa 8 GB in più con una mappa grande come la Spagna.
- **Programmi esterni, senza permessi di amministratore:** `osmium-tool` (obbligatorio, scaricato nella configurazione iniziale) e `tilemaker` (facoltativo). Su Windows, tilemaker richiede il «Visual C++ Redistributable» di Microsoft.
- **Percorsi offline:** Windows, Linux e macOS 14 o successivo con Apple Silicon. Su un Mac Intel (o macOS precedente al 14) non ci sono percorsi; tutto il resto funziona.
- **Sfondo della mappa (tilemaker):** macOS 11 o successivo su Apple Silicon e 10.15 o successivo su Intel.

## Licenza

Codice sotto **GPL-3.0-or-later** (vedi [LICENSE](LICENSE)). I componenti di terze parti e le loro licenze sono elencati in [THIRD_PARTY.md](THIRD_PARTY.md). I dati della mappa sono © i collaboratori di OpenStreetMap, con licenza ODbL: la citazione della fonte è obbligatoria.

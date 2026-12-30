🇪🇸 [Español](README.md) · 🇬🇧 [English](README.en.md) · 🇫🇷 [Français](README.fr.md) · 🇮🇹 [Italiano](README.it.md) · 🇩🇪 [Deutsch](README.de.md)

# 🗺️ MCP Maps

Des cartes hors ligne pour votre IA locale : un serveur MCP, une visionneuse de cartes à côté du chat et une API REST, pour [KASAII](https://github.com/maxlinux2000). Linux, macOS et Windows ; espagnol, anglais, français, italien et allemand.

## Ce que ça fait

Une fois la carte de votre région téléchargée, **plus besoin d'Internet** : la recherche, les tuiles et la visionneuse viennent du disque.

- Recherche des lieux, des rues et des points d'intérêt (OpenStreetMap), avec commune, province et code postal.
- Calcule des itinéraires A→B hors ligne (voiture, à pied ou à vélo) et les trace dans la visionneuse ; on peut les modifier en faisant glisser la ligne.
- Placez A et B à la souris (clic droit sur la carte) ou en saisissant le texte.
- Lit un récepteur GPS/GNSS USB et affiche votre position.
- Affiche sur la carte les couches proposées par d'autres serveurs de l'ordinateur (par exemple les alertes météo de mcp-meteo) et répond à « y a-t-il une alerte à Requena ? ».
- Dans KASAII, « 💬 Ajouter au chat » envoie l'itinéraire dans la zone de message.

Documentation détaillée (API, `mcp.json`, notes techniques), uniquement en espagnol : [docs/referencia.md](docs/referencia.md).

## Captures d'écran

Les captures d'écran seront ajoutées dans `assets/` (à venir).

## Installation depuis la boutique KASAII

Ouvrez la boutique KASAII, cherchez **Cartes** et cliquez sur « Installer ». KASAII lance l'installateur pour vous : sans terminal, sans mot de passe et sans gros téléchargement (quelques secondes). Choisissez ensuite votre région dans la configuration initiale (voir plus bas).

## Installation manuelle

Python 3.9 ou supérieur est nécessaire. L'installateur n'utilise pas `sudo`, ne pose aucune question et peut être relancé sur une installation existante : il conserve vos cartes (`data/`), `mcp.json`, le jeton et la configuration.

**Linux et macOS**

```sh
bash install.sh --home ~/IA/MCP/maps --no-service -y
```

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Target "$env:USERPROFILE\IA\MCP\maps" -NoService
```

Ouvrez ensuite KASAII (il démarre le serveur tout seul) ou lancez-le vous-même : `~/IA/MCP/maps/start-mcp-maps.sh` (Linux et macOS) ou `start-mcp-maps.bat` (Windows). Pour désinstaller : `--uninstall`.

## Configuration initiale

La première fois, KASAII affiche l'onglet ⚙ de Cartes (aussi sur `http://127.0.0.1:<port>/setup`). Vous y :

1. Installez **osmium-tool** (indispensable pour indexer la carte) en un clic.
2. Choisissez le continent, le pays et la région, et voyez la taille avant de **télécharger** ; le téléchargement est reprenable.
3. Facultatif : **créez le graphe de routage** (itinéraires hors ligne ; l'espace et le temps nécessaires sont indiqués).
4. Facultatif : installez **tilemaker** (dessine le fond de carte ; sans lui, la recherche et les itinéraires fonctionnent aussi).
5. **Terminez la configuration.**

Les données cartographiques sont © les contributeurs d'OpenStreetMap (ODbL) et sont téléchargées depuis Geofabrik.

## Outils

| Outil | À quoi il sert |
| --- | --- |
| `search_places`, `search_address`, `get_place_details` | Chercher des lieux, des rues et des adresses ; voir le détail d'un résultat |
| `describe_point` | Décrire des coordonnées (commune, province, code postal, rue et lieu les plus proches) |
| `warnings_at` | Alertes météo (jaune, orange, rouge) concernant un point ou un lieu, lues dans la couche de mcp-meteo |
| `show_on_map`, `set_map_view`, `add_map_markers`, `clear_map_markers`, `get_map_state`, `reset_map` | Déplacer la visionneuse et ajouter ou retirer des repères en direct |
| `route`, `clear_route` | Itinéraire A→B hors ligne (voiture, à pied, vélo) et le retirer de la visionneuse |
| `list_installed_maps` | Voir les cartes installées (l'IA ne télécharge pas de cartes : on les choisit avec le bouton 🗺 de la visionneuse) |
| `gps_status`, `gps_position`, `gps_rescan` | Récepteur GPS/GNSS USB |

## Prérequis

- **Systèmes :** Linux, macOS et Windows, sur processeurs x64 et ARM64.
- **Python :** 3.9 ou supérieur (KASAII fournit le sien via `KASAII_PYTHON`).
- **Ressources (estimées) :** 4 Go de RAM et 1 Go de disque pour l'installation ; environ 8 Go de plus avec une grande carte comme l'Espagne.
- **Programmes externes, sans droits d'administrateur :** `osmium-tool` (obligatoire, téléchargé dans la configuration initiale) et `tilemaker` (facultatif). Sous Windows, tilemaker nécessite le « Visual C++ Redistributable » de Microsoft.
- **Itinéraires hors ligne :** Windows, Linux et macOS 14 ou ultérieur sur Apple Silicon. Sur un Mac Intel (ou macOS antérieur à 14), il n'y a pas d'itinéraires ; tout le reste fonctionne.
- **Fond de carte (tilemaker) :** macOS 11 ou ultérieur sur Apple Silicon et 10.15 ou ultérieur sur Intel.

## Licence

Code sous **GPL-3.0-or-later** (voir [LICENSE](LICENSE)). Les composants tiers et leurs licences sont listés dans [THIRD_PARTY.md](THIRD_PARTY.md). Les données cartographiques sont © les contributeurs d'OpenStreetMap, sous licence ODbL : la mention de la source est obligatoire.

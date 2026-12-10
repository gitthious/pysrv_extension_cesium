# Spec — Globe 3D Cesium et extension géo commune pour pysrvgui

*Version 1 — 06/12/2026 — proposition d'architecture, calquée sur `pysrv_extension_leaflet` v0.2*
*Version 2 — 06/12/2026 — décisions de Thierry : coordonnées (x, y) partout ; extension `pysrv_ext_geo` commune ; GeoPackage plutôt que MBTiles ; dessin limité aux rectangles et polygones mais prioritaire ; préparation des données documentée seulement ; CesiumJS 1.148.1*
*Version 3 — 06/12/2026 — points ouverts tranchés : `pysrvcommons.bbox` supprimé, geographiclib suit `shapes.py`, antiméridien accepté, dépôt `pysrv_extension_geo` ; spec rangée dans `pysrv_extension_geo/doc/`*
*Version 4 — 06/12/2026 — phase 0 réalisée (§ 11) ; précisions issues de la réalisation : DMS strict, surface exacte des emprises, import de geographiclib sous Brython*
*Version 5 — 09/12/2026 — phase 1 réalisée (§ 11.2) : extension `pysrv_extension_cesium` v0.1, globe hors ligne*
*Version 6 — 09/12/2026 — phase 2 réalisée (§ 11.3) : dessin d'emprise sur le globe ; contrat commun vérifié sur les deux cartes*

## 0. Décisions (06/12/2026)

| Sujet | Décision |
|---|---|
| Coordonnées | **(x, y) = (lon, lat) partout** : API publique, formes, champs de saisie, conversions. Ordre des emprises : `(xmin, ymin, xmax, ymax)` = (ouest, sud, est, nord), comme GeoJSON et GDAL. |
| Code commun | Nouvelle extension **`pysrv_ext_geo`** (dépôt `pysrv_extension_geo`, et non pysrvgui) : formes, champs `BoundingBoxInput` / `PolygonInput`, protocole commun des cartes, serveur de tuiles et d'entités. `pysrv_ext_leaflet` et `pysrv_ext_cesium` en dépendent. |
| `pysrvcommons.bbox` | **Supprimé** au profit de `pysrv_ext_geo.shapes` (aucun autre utilisateur). |
| geographiclib | **Suit `shapes.py`** dans `pysrv_ext_geo` (côté serveur et côté Brython). |
| Antiméridien | Accepté : `xmin > xmax` signifie que l'emprise traverse l'antiméridien, comme en GeoJSON. |
| Paquet du globe | `pysrv_ext_cesium` (dépôt `pysrv_extension_cesium`). |
| Données locales | **GeoPackage** (norme OGC) pour les tuiles raster et les entités vectorielles ; MBTiles en complément minimal. |
| Dessin | Rectangles et polygones seulement, mais **phase prioritaire** (juste après le globe minimal). |
| Préparation des données | Documentée (§ 9), pas d'outil fourni. |
| Version de CesiumJS | **1.148.1**, archive de la release GitHub `Cesium-1.148.1.zip` (vérifiée le 09/12/2026). |
| Emplacement de cette spec | `pysrv_extension_geo/doc/spec-extension-cesium.md` (copie de travail aussi dans le projet Claude « pysrvgui »). |

## 1. Objectif

Offrir dans pysrvgui un widget **globe 3D** (CesiumJS, Apache 2.0) avec la même philosophie que `LeafletMap` :

- API Python côté Brython, aucune ligne de JS dans l'appli ;
- construction paresseuse dès que le widget est visible ;
- états réactifs (`shape_state`, `tool_state`, `view_state`) et mêmes méthodes (`subscribe_shape`, `update_shape`, `shape`) : **une appli doit pouvoir remplacer `LeafletMap` par `CesiumGlobe` sans changer son câblage** ;
- **fonctionnement hors ligne par défaut** (exigence E5 de la spec de distribution) : aucun appel à Cesium ion, Bing ou un géocodeur distant tant que l'appli ne le demande pas.

## 2. Découpage en trois extensions

```
pysrvgui  ←  pysrv_ext_geo  ←  pysrv_ext_leaflet
                            ←  pysrv_ext_cesium
```

| Extension | Contenu |
|---|---|
| `pysrv_ext_geo` | `shapes.py` (`BoundingBox`, `Polygon` en (x, y), sans navigateur) ; `dms_dec.py` ; `inputs.py` (`ShapeInput`, `BoundingBoxInput`, `PolygonInput`) ; `protocol.py` (contrat commun des cartes, § 6) ; `server/` (GeoPackage, MBTiles, dossiers statiques, § 5) ; geographiclib pour Brython |
| `pysrv_ext_leaflet` | `LeafletMap` adaptée en (x, y) ; ré-export des champs depuis `pysrv_ext_geo` pour ne rien casser |
| `pysrv_ext_cesium` | `CesiumGlobe`, couches, outils de dessin 3D, assets de Cesium |

Le serveur de tuiles étant dans `pysrv_ext_geo`, **Leaflet en profite aussi** (fonds GeoPackage hors ligne).

### 2.1 Arborescence de `pysrv_extension_geo`

```
pysrv_extension_geo/
├── readme.md
├── pyproject.toml                    ← seul fichier de métadonnées : dépend de pysrvgui (>= 0.24, dépôt voisin via [tool.uv.sources]) et de geographiclib ; entry point pysrv.extensions ; config pytest
├── doc/
│   ├── spec-extension-cesium.md      ← ce document
│   └── preparer-les-donnees.md       ← § 9
├── src/pysrv_ext_geo/
│   ├── __init__.py                   ← lazy_exports
│   ├── extension.py                  ← sert le code GUI et geographiclib sous /ext/py ; routes du serveur
│   ├── shapes.py                     ← BoundingBox, Polygon en (x, y)
│   ├── dms_dec.py
│   ├── inputs.py                     ← ShapeInput, BoundingBoxInput, PolygonInput
│   ├── protocol.py                   ← contrat commun, bind_shape
│   └── server/                       ← geopackage.py, mbtiles.py, static.py
└── tests/
```

**geographiclib** : dépendance pip pour le serveur (`dependencies` de `pyproject.toml`) ; pour Brython, l'extension sert le dossier du paquet installé sous `/ext/py/geographiclib` (même mécanisme que le code GUI de `pysrv_ext_leaflet`), ce qui remplace la copie qui était dans `pysrvgui/Lib/site-packages`.

**Import en tête de `shapes.py`, pas dans la fonction de calcul.** Constaté le 06/12/2026 : sous Brython 3.14, un import fait dans une fonction appelée depuis un événement (clic) ne parcourt pas le pythonpath de la page (`/ext/py`) ; il ne cherche que près du module appelant et dans `Lib/site-packages`, d'où `ModuleNotFoundError: geographiclib`. Coût : quelques requêtes au chargement de `shapes.py`, comme avec l'ancien `pysrvcommons.bbox`.

### 2.2 Passage en (x, y) : constat sur l'existant

`pysrvcommons/bbox.py` mélange aujourd'hui les deux ordres, avec des erreurs latentes :

- `BoundingBox(south, west, north, east)` est en (lat, lon), mais `BoundingBox.polygon` produit des points (lon, lat) ;
- `Polygon.BoundingBox` lit `point[0]` comme une latitude : appliqué au polygone d'une emprise, il rend une emprise inversée ;
- `Polygon.surface_m2` lit les points comme `(lat, lon)` : faux pour un polygone en (lon, lat), comme celui qui sort de `BoundingBox.polygon` ;
- `LeafletMap` crée des `Polygon` en `(lat, lng)`, et la docstring de `Polygon` dit « x, y ».

Décision : `pysrv_ext_geo.shapes` est réécrit en (x, y) de bout en bout, avec des doctests qui fixent l'ordre. `BoundingBox(xmin, ymin, xmax, ymax)`, alias `west/south/east/north` conservés. Saisie et affichage texte dans le même ordre ; en DMS, l'affichage porte les lettres E/W et N/S (l'ouest peut se saisir W ou O). `pysrvcommons/bbox.py` est supprimé.

Précisions apportées pendant la réalisation (06/12/2026) :

- **Lettre d'hémisphère contradictoire refusée** : `"48°30'N, 2°12'E, …"` (ancien ordre lat, lon) donne « longitude attendue en position x, latitude reçue ». C'est le garde-fou de la migration.
- **DMS strict** : une valeur est DMS seulement si elle contient `°`, et doit suivre le motif degrés / minutes / secondes / lettre. Avant, une faute de frappe comme `7.6O45` (lettre O au lieu de zéro) était lue comme une valeur DMS « ouest » et donnait −7,11 sans erreur.
- **Plus d'`eval`** dans `Polygon.parse` : les textes sont découpés sur les virgules.
- **Surface d'une emprise exacte** sur l'ellipsoïde (bords sur les parallèles, formule de la zone authalique) ; celle d'un polygone reste géodésique (geographiclib). Pour une petite emprise, les deux coïncident à 10⁻⁷ près. Exemple : le polygone de 5 points de l'ancien doctest faisait 20 464 km² avec l'ancien code (coordonnées inversées), **13 837 km²** une fois corrigé.
- **Erreurs en `ValueError`** avec message en français (plus d'`assert`), y compris pour les valeurs hors de [-180, 180] / [-90, 90] et `xmin == xmax`.
- `dd2dms` : le signe vient de la valeur et non des degrés entiers (−0,5° donnait `0°30'N`).
- `to_geojson()` sur les deux formes, pour la suite (Cesium, GeoPackage).

Conversions vers les bibliothèques :

- Cesium : `Cartesian3.fromDegrees(x, y, z)` — même ordre, pas d'inversion ;
- Leaflet : `L.latLng(y, x)` — inversion **dans un seul module** de `pysrv_ext_leaflet` (`_coords.py`) ;
- geographiclib (`PolygonArea.AddPoint(lat, lon)`) : inversion dans `shapes.py` uniquement.

## 3. Arborescence de `pysrv_extension_cesium`

```
pysrv_extension_cesium/
├── readme.md
├── pyproject.toml                    ← seul fichier de métadonnées ; dépend de pysrv-ext-geo
├── tools/fetch_cesium.py             ← télécharge Cesium-<version>.zip, extrait et élague Build/Cesium
├── demos/
│   ├── main_globe_offline.py         ← globe + Natural Earth II, sans réseau
│   └── main_globe_emprise.py         ← globe + BoundingBoxInput / PolygonInput synchronisés
├── src/pysrv_ext_cesium/
│   ├── __init__.py                   ← lazy_exports
│   ├── assets.py                     ← CESIUM_VERSION = '1.148.1', URL, listes JS/CSS
│   ├── extension.py                  ← montage versionné, types MIME
│   ├── globe3D.py                    ← widget CesiumGlobe
│   ├── layers.py                     ← descriptions Python des couches (§ 7)
│   ├── drawing.py                    ← outils rectangle / polygone (§ 8)
│   └── cesium/                       ← Build/Cesium élagué (hors git, dans la wheel)
└── tests/
```

## 4. Assets de Cesium : provenance, taille, service

**Provenance.** `tools/fetch_cesium.py` télécharge `https://github.com/CesiumGS/cesium/releases/download/<version>/Cesium-<version>.zip`, n'en garde que `Build/Cesium` (pas `CesiumUnminified`, pas les `.map`) et le copie dans `src/pysrv_ext_cesium/cesium/`. Version épinglée dans `assets.py`.

**Git / wheel.** `cesium/` dans `.gitignore`, mais inclus dans la wheel (`package_data`). La wheel pèse 6,1 Mo (13,2 Mo décompressés, mesuré le 09/12/2026) qui s'ajoutent à l'archive hors ligne de `pysrv-bundle` ; rien ne change pour les applis sans globe.

**Service.**

- URL **versionnée** : `/ext/cesium/1.148.1/`, avec `Cache-Control: public, max-age=31536000, immutable` (Cesium charge des centaines de fichiers : pas de revalidation un par un). Changer de version change l'URL.
- `window.CESIUM_BASE_URL = '/ext/cesium/1.148.1/'` **avant** de charger `Cesium.js`.
- **Types MIME explicites** (table `MIME_TYPES` d'`assets.py`, appliquée par le montage, sans passer par `mimetypes`) : `.js` → `text/javascript`, `.wasm` → `application/wasm`, `.json`, `.glb` → `model/gltf-binary`, `.ktx2` → `image/ktx2`. Sous Windows, `mimetypes` lit le registre, où `.js` peut valoir `text/plain` : les workers refusent alors de démarrer. À tester explicitement sous Windows.

## 5. Données locales : serveur de `pysrv_ext_geo`

L'appli déclare ce qu'elle expose (règle R1 de la spec de distribution : rien d'autre n'est servi), chemins relatifs au dossier de l'appli :

```python
from pysrv_ext_geo.server import register_geopackage, register_mbtiles, serve_directory
register_geopackage('france', 'data/france.gpkg')        # toutes ses tables de tuiles et d'entités
register_mbtiles('osm', 'data/osm.mbtiles')
serve_directory('/data/terrain', 'data/terrain-rgealti')  # quantized-mesh, 3D Tiles…
```

### 5.1 GeoPackage

Bibliothèque standard uniquement (`sqlite3`, `struct`).

| Route | Réponse |
|---|---|
| `/ext/geo/gpkg/<nom>/` | catalogue JSON : tables de tuiles (grille, zooms, emprise) et d'entités (type de géométrie, SRS, emprise), lu dans `gpkg_contents`, `gpkg_tile_matrix_set`, `gpkg_tile_matrix`, `gpkg_geometry_columns` |
| `/ext/geo/gpkg/<nom>/<table>/{z}/{x}/{y}` | tuile (PNG/JPEG/WebP selon les octets stockés) ; absente → 204 |
| `/ext/geo/gpkg/<nom>/<table>/features?bbox=xmin,ymin,xmax,ymax&limit=…` | GeoJSON ; filtre par l'index spatial `rtree_<table>_<geom>` s'il existe |

Règles :

- **Grilles de tuiles acceptées** : *GoogleMapsCompatible* (EPSG:3857, étendue mondiale) ou *InspireCRS84Quad* (EPSG:4326, 2 × 1 tuiles au niveau 0) — les deux grilles que Cesium (`WebMercatorTilingScheme`, `GeographicTilingScheme`) et Leaflet savent lire. Le numéro de zoom XYZ est déduit de `matrix_width` (le `zoom_level` du fichier peut ne pas commencer à 0). Une autre grille est **refusée à l'enregistrement** avec un message explicite (plutôt que des tuiles décalées).
- **Lignes de tuiles** comptées depuis le haut, comme XYZ : pas d'inversion de `y` (contrairement à MBTiles).
- **Géométries** : décodage de l'en-tête GeoPackage (`GP`, drapeaux, enveloppe) puis du WKB → GeoJSON. Types : Point, LineString, Polygon et leurs Multi ; Z ignoré au début. **SRS accepté : EPSG:4326** (et 3857 converti par formule) ; autre SRS → refus à l'enregistrement, la reprojection se fait à la préparation (§ 9).
- **Filtre `bbox` traversant l'antiméridien** (`xmin > xmax`) : découpé en deux requêtes.
- Plusieurs tables par fichier : un fond raster et des couches vectorielles dans un même `.gpkg`.

### 5.2 MBTiles (complément)

`/ext/geo/mbtiles/<nom>/{z}/{x}/{y}` ; inversion de `y` (TMS → XYZ) côté serveur. Utile pour des tuiles OSM déjà prêtes.

### 5.3 Dossiers

`serve_directory` (StaticFiles) pour les dossiers `{z}/{x}/{y}.png`, 3D Tiles, glTF et relief quantized-mesh. Pour le relief, **les `.terrain` sont souvent gzippés** : option `gzip_ext=('.terrain',)` qui ajoute `Content-Encoding: gzip`.

## 6. Protocole commun des cartes (`pysrv_ext_geo.protocol`)

Ce que `LeafletMap` et `CesiumGlobe` offrent toutes deux, documenté et vérifié par un test commun :

| Membre | Rôle |
|---|---|
| `shape`, `shape_state` | `BoundingBox`, `Polygon` ou `None`, en (x, y) |
| `tool`, `tool_state` | `'rectangle'` ou `'polygon'` |
| `subscribe_shape(cb)`, `subscribe_tool(cb)` | abonnements |
| `update_shape(shape, force_update=False)` | dessin par programme et recadrage |
| `fit(bbox)` / `center`, `view_state` | vue (pour Leaflet : centre + zoom ; pour Cesium : + altitude, cap, inclinaison) |
| `refresh()`, `destroy()` | mise en page, libération |

Le câblage carte ↔ champs (`subscribe_shape` dans les deux sens, échos ignorés) est factorisé dans une fonction `bind_shape(carte, champ_bbox, champ_polygone)` de `pysrv_ext_geo`, qui remplace le code répété dans les démos.

## 7. Le widget `CesiumGlobe`

```python
from pysrv_ext_cesium import CesiumGlobe, GeoPackageImagery, GeoPackageFeatures, QuantizedMeshTerrain

globe = CesiumGlobe(
    center=(2.35, 48.85), altitude=2_000_000,          # (x, y)
    imagery=[GeoPackageImagery('france', 'osm')],       # défaut : Natural Earth II
    terrain=QuantizedMeshTerrain('/data/terrain-rgealti'),   # défaut : ellipsoïde lisse
    data=[GeoPackageFeatures('france', 'communes', stroke='#c33')],
    scene_mode='3d',                                    # '3d' | '2d' | 'columbus'
    square_bounding_box=True, polygone_bounding_box=True,
)
globe.subscribe_shape(lambda shape: ...)               # même contrat que LeafletMap
globe.view_state.subscribe(lambda v: ...)              # (x, y, altitude, cap, inclinaison)
globe.fly_to((4.84, 45.76), altitude=50_000)
```

**Couches (`layers.py`).** Classes Python sans dépendance au navigateur (testables côté serveur), chacune avec `to_cesium(Cesium)` appelée au `build()` :

- imagerie : `NaturalEarth()` (défaut), `GeoPackageImagery`, `MBTilesImagery`, `XYZImagery`, `WMSImagery`, `WMTSImagery`, `OSMOnline()` (explicite, réseau requis) ;
- relief : `Ellipsoid()` (défaut), `QuantizedMeshTerrain(url)` ;
- données : `GeoPackageFeatures`, `GeoJSONData`, `KMLData`, `CZMLData`, `Tileset3D`.

Les listes `imagery` / `data` sont aussi des états réactifs (ajout, retrait, visibilité à chaud).

**Construction (`build`)**, dans l'esprit de `LeafletMap._async_build` :

1. `window.CESIUM_BASE_URL = …`, puis `PluginLoader.load_dependencies([Cesium.js], [widgets.css])` ;
2. `Cesium.Ion.defaultAccessToken = ''` ;
3. `Cesium.Viewer.new(id, {baseLayer, terrainProvider, baseLayerPicker: False, geocoder: False, sceneModePicker, timeline: False, animation: False, requestRenderMode: True, maximumRenderTimeChange: Infinity})` ;
4. chargement des données (promesses : `await` dans `aio`, à vérifier sous Brython 3.14, sinon `.then`) ;
5. caméra initiale, `camera.moveEnd` → `view_state` ;
6. outils de dessin (§ 8), puis `update_shape` si une forme existe déjà.

**Choix importants.**

- **`requestRenderMode: True`** : rendu seulement quand quelque chose change (sinon 60 images/s en permanence, globe immobile compris). Contrepartie : `scene.requestRender()` après une modification faite par code.
- **Ion désactivé** par défaut ; `ion_token=` le réactive (Cesium World Terrain, OSM Buildings).
- **Géocodeur** désactivé par défaut ; option `geocoder='nominatim'` (en ligne) ou fonction Python fournie par l'appli (recherche locale via `@callable_by_gui`, par ex. dans un GeoPackage).
- **Libération** : `destroy()` → `viewer.destroy()`. Le navigateur limite le nombre de contextes WebGL (~16). À brancher sur la libération du `ReactiveScope` par le routeur.

## 8. Dessin d'emprise sur le globe (prioritaire)

Rectangles et polygones seulement. Cesium n'a pas d'équivalent de Leaflet.draw ; `drawing.py` l'implémente avec `ScreenSpaceEventHandler`.

| Action | Comportement |
|---|---|
| Rectangle | clic-glisser ; entité `rectangle` dont les coordonnées sont une `CallbackProperty` (suit la souris sans recréer l'entité) |
| Polygone | un clic par sommet, double-clic ou clic sur le premier sommet pour fermer ; la forme suit chaque sommet (comme `on_draw_vertex`) ; `Échap` annule, `Retour arrière` retire le dernier sommet |
| Édition | poignées (entités `point`) aux sommets et aux milieux des côtés ; déplacement de la forme entière |
| Suppression | bouton de la barre d'outils → `shape_state = None` |
| Position au sol | `scene.pickPosition` si relief, sinon `camera.pickEllipsoid` ; clic hors du globe ignoré |
| Navigation | rotation de la caméra désactivée le temps d'un tracé ou d'un déplacement de poignée |
| Barre d'outils | boutons pysrvgui superposés au globe, au thème de l'appli |
| Rendu | lignes et surfaces **drapées au sol** (`clampToGround` / `ClassificationType.TERRAIN`) pour suivre le relief |

Même drapeau `_is_map_interacting` et même test d'écho `_is_drawn` que `LeafletMap`.

**Règles propres au globe :**

- **Antiméridien (décidé)** : un rectangle de 170° E à −170° E est accepté ; `BoundingBox` le représente avec `xmin > xmax` (comme GeoJSON). Conséquences : la validation de `BoundingBox` n'exige plus `xmax > xmin` (seulement `ymax > ymin`), largeur et surface calculées modulo 360°, test d'appartenance d'un point adapté. Côté Leaflet, une telle emprise est dessinée en décalant `xmax` de +360° (Leaflet sait afficher au-delà de 180°).
- **Pôles** : rectangle limité à ±85° en Web Mercator, libre en 3D.
- **Bords des rectangles** : les bords sud et nord suivent des parallèles, pas des géodésiques ; c'est ce que dessine Cesium (`Rectangle`) et ce qu'attend `BoundingBox`. Les côtés des polygones sont des géodésiques en 3D et des segments droits en Leaflet : différence visible sur de très grandes formes, à documenter.
- **Fluidité sous Brython** : si le suivi de souris en Python saccade, faire le suivi dans une petite fonction JS dédiée et ne remonter en Python que les sommets validés.

## 9. Préparation des données (documentation)

Pas d'outil fourni : une page `doc/preparer-les-donnees.md` dans `pysrv_extension_geo`, avec des recettes GDAL / QGIS.

- **Fond raster en GeoPackage** :
  `gdal_translate -of GPKG -co TILING_SCHEME=GoogleMapsCompatible -co TILE_FORMAT=PNG source.tif france.gpkg -co RASTER_TABLE=osm`
  puis `gdaladdo france.gpkg -oo TABLE=osm 2 4 8 16 …` pour les niveaux de zoom moins détaillés. Variante WGS84 : `TILING_SCHEME=InspireCRS84Quad`.
- **Tuiles OSM** : sources possibles (rendu local, extraits déjà tuilés), avec rappel de la politique d'usage de `tile.openstreetmap.org` (pas de téléchargement massif).
- **Vecteurs OSM en GeoPackage** : `ogr2ogr -f GPKG france.gpkg extrait.osm.pbf -t_srs EPSG:4326 -nln routes …` (index spatial créé par défaut).
- **Relief quantized-mesh** depuis un MNT (RGE ALTI de l'IGN, SRTM) : outils de génération de tuiles quantized-mesh (ex. cesium-terrain-builder), sortie gzippée.
- **3D Tiles** depuis des bâtiments OSM ou des données IGN : py3dtiles, pg2b3dm.
- Ordres de grandeur de taille par zone et par niveau de zoom.

## 10. Tests

- **`pysrv_ext_geo`** : doctests de `shapes.py` en (x, y) (aller-retour emprise ↔ polygone, surface identique quel que soit le chemin, DMS, antiméridien) ; serveur GeoPackage sur un petit fichier de test généré par les tests eux-mêmes (`sqlite3`) : catalogue, tuile, 204, grille refusée, décodage WKB de chaque type, filtre `bbox` (y compris à cheval sur l'antiméridien) ; MBTiles (inversion de `y`) ; en-tête gzip ; geographiclib servie à Brython.
- **`pysrv_ext_cesium`** (serveur) : chaque URL de `assets.py` correspond à un fichier ; cache ; **types MIME** `.js`, `.wasm`, `.json` ; idempotence de `setup_server`.
- **Protocole commun** : un même test paramétré sur `LeafletMap` et `CesiumGlobe`.
- **Navigateur** (Playwright) : WebGL logiciel pour Chromium sans GPU (`--use-angle=swiftshader`, `--enable-unsafe-swiftshader`) ; globe construit ; **aucune requête hors localhost** (`page.route`) ; tracé simulé d'un rectangle et d'un polygone → `shape_state` ; `update_shape` → entité visible ; champ ↔ globe synchronisés.

## 11. Plan

| Phase | Contenu |
|---|---|
| 0 — `pysrv_ext_geo` | **Faite le 06/12/2026**, voir § 11.1. |
| 1 — Globe minimal | **Faite le 09/12/2026**, voir § 11.2. Démo vérifiée à la main sous Windows (Firefox) le 09/12/2026. |
| 2 — Dessin | **Faite le 09/12/2026**, voir § 11.3. |
| 3 — Données | Serveur GeoPackage / MBTiles / dossiers dans `pysrv_ext_geo` ; `layers.py` ; `doc/preparer-les-donnees.md`. |
| 4 — Finitions | Géocodeur optionnel, bascule 2D/3D, mesure de la taille de l'archive hors ligne avec Cesium. |

### 11.1 Phase 0 : ce qui a été fait (06/12/2026)

| Dépôt | Changements |
|---|---|
| `pysrv_extension_geo` (nouveau, v0.1) | `shapes.py`, `dms_dec.py`, `inputs.py`, `protocol.py` (`MAP_MEMBERS`, `missing_members`, `bind_shape`), `extension.py` (code GUI et geographiclib sous `/ext/py`), `pyproject.toml` complet (pas de `setup.cfg`), `readme.md`, démo `main_inputs_state.py`, tests. Pas encore de `git init`. |
| `pysrv_extension_leaflet` (v0.3) | `LeafletMap` en (x, y) (`center`, `maxBounds`, formes) ; `_coords.py`, seul module qui inverse l'ordre, avec normalisation des longitudes et dessin à travers l'antiméridien ; `bbox_input.py` réduit à un ré-export ; `BoundingBox` / `Polygon` ré-exportés depuis `pysrv_ext_geo` ; `instance_members` pour le contrat commun ; démos (dont `main_interactive_state.py` réduite grâce à `bind_shape`) ; dépendance `pysrv-ext-geo`. |
| `pysrvgui` | Supprimés : `src/pysrvcommons/bbox.py`, `src/pysrvcommons/dms_dec.py`, `src/pysrvgui/Lib/site-packages/geographiclib/` (suppressions passées dans l'index git par `git rm`) ; dépendance `geographiclib` retirée de `pyproject.toml` et `uv.lock` ; exemple `brython-cli add_package` du readme rendu générique. |

Tests (Python 3.12 pour les tests serveur ; Chromium pour les tests navigateur) :

| Suite | Résultat |
|---|---|
| `pysrv_extension_geo` : doctests + `test_shapes`, `test_protocol`, `test_extension` | 46 réussis |
| `pysrv_extension_geo` navigateur : saisie (x, y), refus de l'ordre (lat, lon) en DMS, DMS, polygone avec surface calculée sous Brython | 1 réussi |
| `pysrv_extension_leaflet` : doctests `_coords` + `test_extension` | 20 réussis |
| `pysrv_extension_leaflet` navigateur (5 scénarios, dont ordre (x, y) du rectangle dessiné et emprise à cheval sur l'antiméridien) | 5 réussis |
| `pysrvgui` unitaires | 154 réussis |
| `pysrvgui` navigateur | 2 échecs **identiques avant et après la phase 0** (`test_verifications_brython`, `test_toutes_les_vues_sans_erreur` : `value.__class__.__format__`, couleurs de thème…), sans lien avec ces changements |

Corrigé au passage : les tests serveur de l'extension Leaflet échouaient tous (400) depuis le contrôle d'hôte S2 de pysrv ; un `tests/conftest.py` autorise l'hôte `testserver`, comme dans pysrvgui (les dossiers `tests/` deviennent des paquets pour que les deux `conftest.py` coexistent).

### 11.2 Phase 1 : ce qui a été fait (09/12/2026)

Dépôt `pysrv_extension_cesium` (v0.1, `pyproject.toml` seul fichier de métadonnées, dépend de `pysrvgui >= 0.24` et `pysrv-ext-geo >= 0.1`, dépôts voisins via `[tool.uv.sources]`) :

| Fichier | Rôle |
|---|---|
| `tools/fetch_cesium.py` | Télécharge `Cesium-<version>.zip` (130 Mo, dans un dossier temporaire ; `--zip` pour une archive déjà là, `--keep-zip` pour la garder), vérifie la version dans l'en-tête de `Cesium.js`, n'installe que `Build/Cesium` sans `index.js` / `index.cjs` (versions module ES / CommonJS, inutiles ici) ni `.map` : **343 fichiers, 13,1 Mo**, plus `cesium/VERSION`. Remplacement atomique (`cesium.tmp` → `cesium`). Bibliothèque standard. |
| `assets.py` | `CESIUM_VERSION`, `BASE_URL` (`/ext/cesium/1.148.1/`), URL JS/CSS, table `MIME_TYPES`, `installed_version()`. |
| `extension.py` | `CesiumStaticFiles` : `Cache-Control: public, max-age=31536000, immutable` et **types MIME imposés par la table** (pas par le module `mimetypes`, donc indépendants du registre Windows). Si Cesium manque ou n'est pas à la bonne version : rien n'est monté et une erreur dit de lancer `tools/fetch_cesium.py`. Code GUI sous `/ext/py`. |
| `view.py` | `View(x, y, altitude, heading, pitch)` (namedtuple, cap ramené dans [0, 360[), sans navigateur. |
| `globe3D.py` | `CesiumGlobe` (§ 7) : construction dès qu'il est visible, `window.CESIUM_BASE_URL` posé avant `Cesium.js`, Natural Earth II, ellipsoïde lisse, ion / Bing / géocodeur désactivés, `requestRenderMode`, `view_state` (sur `camera.moveEnd`), `fly_to`, `fit` (marge de 15 %, antiméridien), `refresh`, `destroy`, contrat commun des cartes. Une forme donnée par programme ou par un champ lié est **affichée** (rectangle ou polygone, pas encore éditable) et la vue cadrée dessus. Logo Cesium ion masqué quand ion n'est pas utilisé (le crédit « Natural Earth II » reste). Viewer accessible par `globe.viewer` et, côté JS, par la propriété `cesiumViewer` de l'élément. |
| `demos/main_globe_offline.py` | Globe + `BoundingBoxInput` relié par `bind_shape`, vue courante, boutons « Aller à Lyon » et « Détruire le globe ». |

Wheel : 6,1 Mo (13,2 Mo décompressés), Cesium compris.

Tests :

| Suite | Résultat |
|---|---|
| Serveur et doctests : URL versionnée, fichiers présents, élagage, **types MIME** (`.js` dont les workers, `.wasm`, `.css`, `.json`, `.xml`) et cache long, 404, code GUI servi, pythonpath, Cesium absent signalé | 17 réussis |
| Navigateur (Chromium, WebGL logiciel SwiftShader, **toute requête hors 127.0.0.1 bloquée et relevée**) : globe construit et tuiles chargées sans aucune requête extérieure ; vue initiale en (x, y) ; rendu à la demande ; logo ion masqué, crédit Natural Earth présent ; `fly_to` → `view_state` ; champ → forme affichée (dont une emprise à cheval sur l'antiméridien) et vue recadrée ; `destroy()` | 4 réussis (deux passes) |

Constats :

- Cesium range les crédits dans une fenêtre « Data attribution » quand la place manque.
- Un `fit` qui en interrompt un autre (saisie rapide) : c'est bien le dernier qui gagne, mais `view_state` n'est mis à jour qu'à la fin du vol (≈ 1 s, plus en rendu logiciel).
- `Splitter(orientation='horizontal')` empile les panneaux (poignée horizontale) ; pour un panneau à gauche du globe : `orientation='vertical'`. La démo Leaflet `main_interactive_state.py` utilise `'horizontal'` : à vérifier si c'est voulu.

### 11.3 Phase 2 : ce qui a été fait (09/12/2026)

`pysrv_extension_cesium` :

| Fichier | Rôle |
|---|---|
| `drawing.py` | `GlobeDrawing` : `ScreenSpaceEventHandler` (appui, relâchement, déplacement, clic, double-clic) et clavier. Trois entités permanentes (surface de rectangle, surface de polygone, contour) dont la géométrie est une `CallbackProperty` recalculée **seulement quand l'état Python change** : la même paire sert au tracé, à l'édition et à l'affichage, sans clignotement. Contour d'une emprise en lignes de rhumb (bords sur les parallèles), d'un polygone en géodésiques. Point au sol par `globe.pick` (relief compris), sinon `pickEllipsoid`. |
| `_geometry.py` | Sans navigateur, avec doctests : `bbox_from_corners` (plus de 180° de large = à cheval sur l'antiméridien ; simple clic = rien), `delta_lon`, `rectangle_ring` (bords découpés tous les 45°). |
| `globe3D.py` | Barre d'outils pysrvgui en haut à gauche (▭ rectangle, ⬠ polygone, ✎ édition, ✕ effacer), au thème de l'appli, bouton actif signalé. Paramètres `square_bounding_box` (défaut vrai) et `polygone_bounding_box` (défaut faux), comme `LeafletMap`. Forme tracée → `shape_state` **sans recadrer** ; forme reçue (`update_shape`) → affichée et **cadrée**. `_is_map_interacting` : les échos des champs sont ignorés pendant un tracé ou un glissement. `tool_state` suit l'outil armé. |
| `demos/main_globe_emprise.py` | Globe + `BoundingBoxInput` + `PolygonInput` reliés par `bind_shape` : exactement le câblage de la démo Leaflet. |

Gestes (§ 8) : rectangle par clic-glisser (navigation suspendue tant que l'outil est armé) ; polygone sommet par sommet (la forme partielle est publiée à chaque sommet, comme Leaflet), fermeture par double-clic ou clic à moins de 12 px du premier sommet, Échap annule (la forme précédente revient), Retour arrière retire le dernier sommet ; édition : coins de l'emprise (coin opposé fixe), sommets et milieux des côtés du polygone (un milieu tiré crée un sommet), glissement de l'intérieur pour déplacer la forme (refusé s'il sortirait de ±90°) ; effacer → `shape_state = None`.

Tests :

| Suite | Résultat |
|---|---|
| Serveur et doctests (dont `_geometry.py`) | 22 réussis |
| Navigateur, dessin (`test_drawing.py`) : **contrat commun** vérifié sous Brython sur `CesiumGlobe` ; rectangle en (x, y) sans recadrage et navigation rétablie ; simple clic sans effet ; polygone sommet par sommet et fermeture sur le premier sommet ; double-clic sans sommet en double ; Retour arrière et Échap ; édition d'un coin puis déplacement (largeur conservée) ; ajout d'un sommet par un milieu ; suppression ; champ → globe cadré puis édition à la souris | 10 réussis |
| Navigateur, démo hors ligne (`test_demos.py`) | 4 réussis |
| `pysrv_extension_leaflet` navigateur, dont le **contrat commun** vérifié sous Brython sur `LeafletMap` (nouveau test) | 6 réussis |
| `pysrv_extension_geo` | 46 réussis |

Aucune requête hors de la machine dans tous ces scénarios.

Particularités de Brython rencontrées :

- `==` entre deux objets JavaScript (ici des entités Cesium) lève une erreur (`JSObj.__eq__`) : comparer leurs identifiants (`entity.id`).
- `Cesium.Color.WHITE` est vu comme une fonction : construire la couleur (`Color.fromCssColorString`).
- `__BRYTHON__.runPythonSource(source)` exécute du Python dans la page : c'est ainsi que les tests vérifient le contrat sur les vraies classes.

Recadrage non fait sur la capture Windows du 09/12 (Firefox) : non reproduit sous Chromium, y compris en tapant `8, 12, 9, 13` caractère par caractère ; à revoir si ça se reproduit sans déplacement du globe.

## 12. Points ouverts

- Tests navigateur automatiques sous Windows (exécutés seulement sous Linux ; sous Windows, démo du globe vérifiée à la main le 09/12/2026, types MIME compris).
- Démo du dessin (`main_globe_emprise.py`) à essayer sous Windows / Firefox.

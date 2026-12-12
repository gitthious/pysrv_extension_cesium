# pysrv_extension_cesium

Extension de pysrvgui : globe 3D [CesiumJS](https://cesium.com/platform/cesiumjs/)
(Apache 2.0), **hors ligne par défaut**.

Spécification : [doc/spec-extension-cesium.md](doc/spec-extension-cesium.md).

## Installation

```
python tools/fetch_cesium.py      # télécharge Cesium 1.148.1 (une fois, ~130 Mo) et n'en garde que 14 Mo
uv pip install -e ".[test,browser]"       # pysrvgui et pysrv-ext-geo pris dans les dépôts voisins
```

CesiumJS n'est pas dans git : `tools/fetch_cesium.py` installe `Build/Cesium` (sans
`index.js` / `index.cjs` ni `.map`) dans `src/pysrv_ext_cesium/cesium/`, et la wheel
l'inclut. Sans lui, le serveur le signale au démarrage (« Lancer : python
tools/fetch_cesium.py »). Archive déjà téléchargée : `--zip Cesium-1.148.1.zip`.

L'extension est découverte automatiquement (entry point `pysrv.extensions`). Elle sert :

- Cesium sous `/ext/cesium/1.148.1/`, avec un **cache long** (l'URL porte la version)
  et des **types MIME imposés** (`.js`, `.wasm`, `.json`…), indépendants du registre
  de Windows ;
- son code GUI sous `/ext/py`, ajouté au pythonpath de Brython.

## Utilisation (côté GUI)

```python
from pysrv_ext_cesium import CesiumGlobe
from pysrv_ext_geo import BoundingBoxInput, PolygonInput, bind_shape

globe = CesiumGlobe(center=(2.35, 48.85), altitude=8_000_000,     # (x, y) = (lon, lat)
                    polygone_bounding_box=True)
globe.subscribe_view(lambda view: print(view))   # View(x, y, altitude, heading, pitch)
globe.fly_to((4.84, 45.76), altitude=200_000)
bind_shape(globe, BoundingBoxInput("Emprise"), PolygonInput("Polygone"))   # même contrat que LeafletMap
```

- Le globe se construit de lui-même dès qu'il est visible.
- Hors ligne : Cesium ion, Bing et le géocodeur sont désactivés ; fond Natural Earth II
  (basse résolution, livré avec Cesium), ellipsoïde lisse. `ion_token=` réactive ion.
- Rendu à la demande (`requestRenderMode`) : pas de rendu continu globe immobile.
- `destroy()` libère le contexte WebGL (le navigateur en limite le nombre).
- **Dessin d'emprise** (barre d'outils en haut à gauche ; outils choisis par
  `square_bounding_box` et `polygone_bounding_box`, comme `LeafletMap`) :
  - rectangle : clic-glisser ;
  - polygone : un clic par sommet ; double-clic ou clic sur le premier sommet pour
    fermer ; Échap annule, Retour arrière retire le dernier sommet ;
  - ✎ édition : glisser une poignée (sommet ; milieu d'un côté pour ajouter un sommet),
    ou l'intérieur de la forme pour la déplacer ;
  - ✕ effacer.

  Une forme tracée à la souris est publiée dans `shape_state` sans recadrer la vue ;
  une forme reçue d'un champ (`update_shape`) est affichée et cadrée.
- **Couches de données** (`layers=[...]`, `add_layer`, `remove_layer`, `globe.layers`) :
  tuiles, objets et relief de `pysrv_ext_geo.layers`, réglables avec
  `LayerPanel(globe)` ; démo `demos/main_donnees_globe.py`. Le fond Natural Earth II
  est la première couche (`globe.base`, interrupteur et opacité dans le panneau) ;
  `base=None` : pas de fond, `base=<couche d'images>` : un autre fond.

## Démo et tests

`main_donnees_globe.py` lit `../pysrv_extension_geo/demos/data/ile-de-france.gpkg`
(extrait Geofabrik, voir `pysrv_extension_geo/doc/preparer-les-donnees.md`) ou le fichier
désigné par `PYSRV_GEO_DEMO_GPKG`. Première ouverture : indexation (≈ 1 min pour
l'Île-de-France), état affiché dans le panneau.

```
cd demos && python main_globe_offline.py     # globe hors ligne, vue, emprise saisie
cd demos && python main_globe_emprise.py     # dessin d'emprise (rectangle, polygone)
cd demos && python main_donnees_globe.py     # couches d'un extrait Geofabrik (voir ci-dessus)
cd demos && python main_tuiles_globe.py      # le même extrait en tuiles vectorielles (niveaux de détail)
python -m pytest                             # tests serveur et doctests
python -m playwright install chromium        # une fois, avant les tests navigateur
python -m pytest -m browser                  # tests dans Chromium (WebGL logiciel, réseau extérieur bloqué)
python -m pytest -m "browser or not browser" # Pour tout lancer d'un coup
```

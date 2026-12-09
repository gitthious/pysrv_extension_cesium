# pysrv_extension_cesium

Extension de pysrvgui : globe 3D [CesiumJS](https://cesium.com/platform/cesiumjs/)
(Apache 2.0), **hors ligne par défaut**.

Spécification : [doc/spec-extension-cesium.md](doc/spec-extension-cesium.md).

## Installation

```
python tools/fetch_cesium.py      # télécharge Cesium 1.148.1 (une fois, ~130 Mo) et n'en garde que 14 Mo
uv pip install -e ".[test]"       # pysrvgui et pysrv-ext-geo pris dans les dépôts voisins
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
from pysrv_ext_geo import BoundingBoxInput, bind_shape

globe = CesiumGlobe(center=(2.35, 48.85), altitude=8_000_000)    # (x, y) = (lon, lat)
globe.subscribe_view(lambda view: print(view))   # View(x, y, altitude, heading, pitch)
globe.fly_to((4.84, 45.76), altitude=200_000)
bind_shape(globe, BoundingBoxInput("Emprise"))   # même contrat que LeafletMap
```

- Le globe se construit de lui-même dès qu'il est visible.
- Hors ligne : Cesium ion, Bing et le géocodeur sont désactivés ; fond Natural Earth II
  (basse résolution, livré avec Cesium), ellipsoïde lisse. `ion_token=` réactive ion.
- Rendu à la demande (`requestRenderMode`) : pas de rendu continu globe immobile.
- `destroy()` libère le contexte WebGL (le navigateur en limite le nombre).
- Phase 1 : une forme donnée par programme ou par un champ lié est **affichée** ; le
  dessin à la souris arrive en phase 2.

## Démo et tests

```
cd demos && python main_globe_offline.py
python -m pytest                       # tests serveur et doctests
python -m pytest -m browser            # tests dans Chromium (WebGL logiciel, réseau extérieur bloqué)
```

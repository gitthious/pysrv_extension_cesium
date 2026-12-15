"""
Démo « tuiles vectorielles » : l'extrait Geofabrik complet (toutes routes,
bâtiments, occupation du sol, eau…), généralisé par niveau selon les règles
Geofabrik livrées, dessiné dans le navigateur selon le style Geofabrik.

Fichier : variable PYSRV_GEO_DEMO_GPKG, sinon
pysrv_extension_geo/demos/data/ile-de-france.gpkg. Première ouverture : index
de sélection (quelques minutes pour l'Île-de-France), puis chaque tuile est
calculée une fois et gardée en cache.

Atelier : règles et style modifiables à chaud (PYSRV_GEO_DEMO_RULES,
PYSRV_GEO_DEMO_STYLE : chemins de copies des fichiers livrés) ; le panneau
« Statistiques des tuiles » mesure les tuiles affichées.
"""
from pysrv import Page
from pysrvcommons import is_brython_environment

if not is_brython_environment():
    from pysrv_ext_geo.geofabrik import register_demo_tiles
    register_demo_tiles()

@Page(title="Tuiles vectorielles")
def build():
    from browser import html, document
    from pysrvgui.layouts import Splitter, Col
    from pysrv_ext_cesium import CesiumGlobe
    from pysrv_ext_geo import LayerPanel, TileStatsPanel, ZoomLevel, BoundingBoxInput, VectorTiles, bind_shape
    from pysrv_ext_geo.geofabrik import TILES
    from pysrvgui.theme import ThemeManager
    ThemeManager().apply()

    globe = CesiumGlobe(center=(2.35, 48.85), altitude=60_000)
    globe.add_layer(VectorTiles(TILES, title="Île-de-France (tuiles)"))
    emprise = BoundingBoxInput("Emprise")
    bind_shape(globe, emprise)

    document <= Splitter(
        Col(ZoomLevel(globe), emprise, LayerPanel(globe), TileStatsPanel(globe), halign='stretch', style={'height': '100%', 'overflow-y': 'auto'}),
        globe, orientation='vertical', initial_size='320px')

if __name__ == '__main__':
    from pysrv import run
    run(port=8000)

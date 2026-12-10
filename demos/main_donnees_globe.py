"""
Démo « données » : couches d'un extrait Geofabrik (GeoPackage) selon la vue,
panneau de réglage (visibilité, seuil de vue, limite, filtre) et emprise.

Fichier : variable PYSRV_GEO_DEMO_GPKG, sinon
pysrv_extension_geo/demos/data/ile-de-france.gpkg (voir
pysrv_extension_geo/doc/preparer-les-donnees.md).
"""
from pysrv import Page
from pysrvcommons import is_brython_environment

if not is_brython_environment():
    from pysrv_ext_geo.geofabrik import register_demo
    register_demo()

@Page(title="Données GeoPackage sur le globe")
def build():
    from browser import html, document, aio
    from pysrvgui.layouts import Splitter, Col
    from pysrv_ext_cesium import CesiumGlobe
    from pysrv_ext_geo import LayerPanel, BoundingBoxInput, bind_shape
    from pysrvgui.theme import ThemeManager
    from pysrv_ext_geo.geofabrik import add_catalog_layers
    ThemeManager().apply()

    globe = CesiumGlobe(center=(2.35, 48.85), altitude=60_000)
    emprise = BoundingBoxInput("Emprise")
    bind_shape(globe, emprise)
    notice = html.DIV(Class='layer-hint')
    vue = html.PRE("", Class='globe-view')
    globe.subscribe_view(lambda view: setattr(vue, 'text', str(view).replace(', ', '\n')))

    document <= Splitter(
        Col(emprise, LayerPanel(globe), notice, vue, halign='stretch', style={'height': '100%', 'overflow-y': 'auto'}),
        globe, orientation='vertical', initial_size='360px')
    aio.run(add_catalog_layers(globe, notice=notice))

if __name__ == '__main__':
    from pysrv import run
    run()

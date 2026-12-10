from pysrv import Page

@Page(title="Globe Cesium : saisie d'emprise")
def build():
    from browser import html, document
    from pysrvgui.layouts import Splitter, Col
    from pysrv_ext_cesium import CesiumGlobe
    from pysrv_ext_geo import BoundingBoxInput, PolygonInput, bind_shape
    from pysrvgui.i18n import _
    from pysrvgui.theme import ThemeManager
    ThemeManager().apply()

    # Même câblage qu'avec LeafletMap : seule la carte change.
    globe = CesiumGlobe(center=(2.35, 48.85), altitude=8_000_000, polygone_bounding_box=True)
    emprise = BoundingBoxInput(_("Emprise"))
    polygone = PolygonInput(_("Géométrie (Polygone)"), rows=3)
    bind_shape(globe, emprise, polygone)

    vue = html.PRE("", Class='globe-view')
    globe.subscribe_view(lambda view: setattr(vue, 'text', str(view).replace(', ', '\n')))

    document <= Splitter(
        Col(emprise, polygone, vue, halign='stretch', style={'height': '100%'}),
        globe,
        orientation='vertical', initial_size='340px'
    )

if __name__ == '__main__':
    from pysrv import run
    run()

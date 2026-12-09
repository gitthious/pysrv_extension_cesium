from pysrv import Page

@Page(title="Globe Cesium hors ligne")
def build():
    from browser import html, document
    from pysrvgui.layouts import Splitter, Col
    from pysrvgui.inputs import Button
    from pysrv_ext_cesium import CesiumGlobe
    from pysrv_ext_geo import BoundingBoxInput, bind_shape
    from pysrvgui.i18n import _
    from pysrvgui.theme import ThemeManager
    ThemeManager().apply()

    # Coordonnées en (x, y) = (longitude, latitude)
    globe = CesiumGlobe(center=(2.35, 48.85), altitude=8_000_000)
    emprise = BoundingBoxInput(_("Emprise"))
    bind_shape(globe, emprise)          # le champ affiche sa forme sur le globe (dessin : phase 2)

    vue = html.PRE("", Class='globe-view')
    globe.subscribe_view(lambda view: setattr(vue, 'text', str(view).replace(', ', '\n')))

    aller = Button(_("Aller à Lyon")).bind(
        'click', lambda evt: globe.fly_to((4.84, 45.76), altitude=200_000))
    detruire = Button(_("Détruire le globe")).bind('click', lambda evt: globe.destroy())

    document <= Splitter(
        Col(emprise, aller, detruire, vue, halign='stretch', style={'height': '100%'}),
        globe,
        orientation='vertical', initial_size='340px'
    )

if __name__ == '__main__':
    from pysrv import run
    run()

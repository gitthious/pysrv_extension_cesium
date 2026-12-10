"""
Dessin d'emprise sur le globe (démo main_globe_emprise) : gestes simulés à la
souris dans Chromium (WebGL logiciel, réseau extérieur bloqué).
"""
import pytest

pytestmark = pytest.mark.browser

VIEWER = "document.querySelector('.cesium-globe').cesiumViewer"


@pytest.fixture
def page(open_demo):
    page = open_demo('main_globe_emprise')
    page.wait_for_selector('.globe-draw-rectangle', timeout=60000)
    page.wait_for_function(f"() => {VIEWER} && {VIEWER}.scene.globe.tilesLoaded", timeout=60000)
    yield page
    assert page.external == []
    assert page.errors == []


def center(page):
    box = page.locator('.cesium-widget canvas').bounding_box()
    return box['x'] + box['width'] / 2, box['y'] + box['height'] / 2


def screen(page, x, y):
    """Position dans la page d'un point (x, y) du globe."""
    box = page.locator('.cesium-widget canvas').bounding_box()
    p = page.evaluate(f"""() => {{
        const v = {VIEWER};
        const s = Cesium.SceneTransforms.worldToWindowCoordinates(v.scene, Cesium.Cartesian3.fromDegrees({x}, {y}));
        return [s.x, s.y];
    }}""")
    return box['x'] + p[0], box['y'] + p[1]


def drag(page, start, end):
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=8)
    page.mouse.up()
    page.wait_for_timeout(300)


def bbox_field(page):
    return page.locator('input[type=text]').first


def bbox_values(page):
    return [float(v) for v in bbox_field(page).input_value().split(',')]


def polygon_text(page):
    return page.locator('textarea').input_value()


def active_tools(page):
    return page.evaluate("() => [...document.querySelectorAll('.globe-tool.active')].map(b => b.dataset.tool)")


def draw_rectangle(page):
    cx, cy = center(page)
    page.click('.globe-draw-rectangle')
    assert active_tools(page) == ['rectangle']
    drag(page, (cx - 60, cy - 40), (cx + 60, cy + 40))


def test_contrat_commun_des_cartes(page):
    """missing_members (pysrv_ext_geo.protocol) exécuté sous Brython sur la vraie classe."""
    source = ("from browser import window\n"
              "from pysrv_ext_geo.protocol import missing_members\n"
              "from pysrv_ext_cesium.globe3D import CesiumGlobe\n"
              "window.contractResult = str(missing_members(CesiumGlobe))\n")
    page.evaluate("source => __BRYTHON__.runPythonSource(source)", source)
    assert page.evaluate("() => window.contractResult") == '[]'


def test_rectangle_en_x_y_sans_recadrage(page):
    altitude = page.evaluate(f"() => {VIEWER}.camera.positionCartographic.height")
    draw_rectangle(page)
    xmin, ymin, xmax, ymax = bbox_values(page)
    # Vue centrée sur Paris (lon ≈ 2, lat ≈ 49) : ordre (x, y) respecté
    assert -20 < xmin < 2.35 < xmax < 25 and 38 < ymin < 48.85 < ymax < 60
    assert active_tools(page) == []                    # outil désarmé après le tracé
    # La vue n'est pas recadrée sur une forme tracée à la souris
    page.wait_for_timeout(500)
    assert page.evaluate(f"() => {VIEWER}.camera.positionCartographic.height") == pytest.approx(altitude)
    # Navigation rétablie
    assert page.evaluate(f"() => {VIEWER}.scene.screenSpaceCameraController.enableInputs") is True


def test_simple_clic_ne_cree_rien(page):
    cx, cy = center(page)
    page.click('.globe-draw-rectangle')
    page.mouse.click(cx, cy)
    page.wait_for_timeout(300)
    assert bbox_field(page).input_value() == ''


def test_polygone_sommet_par_sommet_et_fermeture(page):
    cx, cy = center(page)
    page.click('.globe-draw-polygon')
    points = [(cx - 80, cy - 50), (cx + 80, cy - 50), (cx + 90, cy + 60)]
    for i, point in enumerate(points, 1):
        page.mouse.click(*point)
        page.wait_for_timeout(250)
        assert polygon_text(page).count('(') == i          # suit chaque sommet
    page.mouse.click(*points[0])                           # clic sur le premier sommet : fermeture
    page.wait_for_timeout(300)
    assert polygon_text(page).count('(') == 3
    assert active_tools(page) == []
    assert page.evaluate(f"() => {VIEWER}.entities.values.filter(e => e.polygon && e.show).length") == 1


def test_polygone_double_clic(page):
    cx, cy = center(page)
    page.click('.globe-draw-polygon')
    for point in ((cx - 70, cy - 40), (cx + 70, cy - 40), (cx + 70, cy + 40)):
        page.mouse.click(*point)
        page.wait_for_timeout(250)
    page.mouse.dblclick(cx - 70, cy + 40)
    page.wait_for_timeout(300)
    assert polygon_text(page).count('(') == 4              # pas de sommet en double
    assert active_tools(page) == []


def test_echap_et_retour_arriere(page):
    cx, cy = center(page)
    page.click('.globe-draw-polygon')
    for point in ((cx - 70, cy - 40), (cx + 70, cy - 40), (cx + 70, cy + 40)):
        page.mouse.click(*point)
        page.wait_for_timeout(200)
    page.keyboard.press('Backspace')
    page.wait_for_timeout(200)
    assert polygon_text(page).count('(') == 2
    page.keyboard.press('Escape')
    page.wait_for_timeout(300)
    assert polygon_text(page) == ''                        # rien n'avait été tracé avant
    assert active_tools(page) == []


def test_edition_coin_et_deplacement(page):
    draw_rectangle(page)
    xmin, ymin, xmax, ymax = bbox_values(page)
    page.click('.globe-draw-edit')
    assert active_tools(page) == ['edit']
    # Coin nord-est tiré vers la droite : l'est augmente, l'ouest ne bouge pas
    ne = screen(page, xmax, ymax)
    drag(page, ne, (ne[0] + 50, ne[1]))
    x2min, y2min, x2max, y2max = bbox_values(page)
    assert x2min == pytest.approx(xmin, abs=1e-4) and x2max > xmax + 1
    # Intérieur glissé : toute l'emprise se déplace, largeur conservée
    inside = screen(page, (x2min + x2max) / 2, (y2min + y2max) / 2)
    drag(page, inside, (inside[0] - 60, inside[1]))
    x3min, _, x3max, _ = bbox_values(page)
    assert x3min < x2min - 1 and (x3max - x3min) == pytest.approx(x2max - x2min, abs=0.05)
    assert page.evaluate(f"() => {VIEWER}.scene.screenSpaceCameraController.enableInputs") is True


def test_edition_polygone_ajout_de_sommet_par_le_milieu(page):
    cx, cy = center(page)
    page.click('.globe-draw-polygon')
    for point in ((cx - 80, cy - 50), (cx + 80, cy - 50), (cx, cy + 60)):
        page.mouse.click(*point)
        page.wait_for_timeout(200)
    page.mouse.click(cx - 80, cy - 50)
    page.wait_for_timeout(300)
    page.click('.globe-draw-edit')
    page.wait_for_timeout(300)
    handles = page.evaluate(f"() => {VIEWER}.entities.values.filter(e => e.point).length")
    assert handles == 6                                    # 3 sommets + 3 milieux
    # Milieu du premier côté (en haut) tiré vers le haut : un sommet de plus
    drag(page, (cx, cy - 50), (cx, cy - 100))
    assert polygon_text(page).count('(') == 4


def test_suppression(page):
    draw_rectangle(page)
    assert bbox_field(page).input_value() != ''
    page.click('.globe-draw-delete')
    page.wait_for_timeout(300)
    assert bbox_field(page).input_value() == ''
    assert page.evaluate(f"() => {VIEWER}.entities.values.filter(e => e.show).length") == 0


def test_champ_vers_globe_puis_edition(page):
    """Forme saisie : affichée et cadrée ; éditée ensuite à la souris, le champ suit."""
    field = bbox_field(page)
    field.fill('8, 12, 9, 13')
    field.dispatch_event('input')
    page.wait_for_function(f"() => Math.abs(Cesium.Math.toDegrees({VIEWER}.camera.positionCartographic.longitude) - 8.5) < 0.2",
                           timeout=20000)
    page.click('.globe-draw-edit')
    page.wait_for_timeout(300)
    ne = screen(page, 9, 13)
    drag(page, ne, (ne[0] + 40, ne[1] - 40))
    xmin, ymin, xmax, ymax = bbox_values(page)
    assert (xmin, ymin) == pytest.approx((8, 12), abs=1e-4) and xmax > 9 and ymax > 13
